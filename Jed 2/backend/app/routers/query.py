from __future__ import annotations

from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from ..auth import current_user
from ..db import pool
from ..decode import cell_carrier, decode_ble_adv, wifi_vendor
from ..models import (
    EntitiesResult,
    EntitiesSummary,
    QuerySummary,
    SpatialTemporalResult,
)

router = APIRouter(prefix="/api/v1/query", tags=["query"], dependencies=[Depends(current_user)])


def _parse_bbox(bbox: str) -> tuple[float, float, float, float]:
    try:
        parts = [float(x) for x in bbox.split(",")]
        if len(parts) != 4:
            raise ValueError
        min_lat, min_lng, max_lat, max_lng = parts
        return min_lat, min_lng, max_lat, max_lng
    except ValueError:
        raise HTTPException(
            status_code=422,
            detail="bounding_box must be 'min_lat,min_lng,max_lat,max_lng'",
        )


@router.get("/spatial-temporal", response_model=SpatialTemporalResult)
async def spatial_temporal(
    start_time: datetime = Query(..., description="ISO 8601 inclusive lower bound"),
    end_time: datetime = Query(..., description="ISO 8601 inclusive upper bound"),
    bounding_box: Optional[str] = Query(
        None, description="min_lat,min_lng,max_lat,max_lng"
    ),
    filter_type: Optional[str] = Query(None, pattern="^(DRONE|WIFI|BLE|CELL|CAMERA)$"),
    identifier: Optional[str] = Query(
        None, description="Drill down to one device: its MAC/BSSID/cell-id or drone serial"
    ),
    limit: int = Query(500, le=5000, ge=1),
):
    """Read-only, LLM-facing query. Returns self-describing JSON with no internal DB ids."""
    where = ["sl.captured_at BETWEEN $1 AND $2"]
    params: list = [start_time, end_time]

    if bounding_box:
        min_lat, min_lng, max_lat, max_lng = _parse_bbox(bounding_box)
        params.extend([min_lng, min_lat, max_lng, max_lat])
        i = len(params)
        where.append(
            f"ST_Intersects(sl.phone_location, "
            f"ST_MakeEnvelope(${i-3}, ${i-2}, ${i-1}, ${i}, 4326))"
        )

    if filter_type:
        params.append(filter_type)
        where.append(f"sl.signal_type = ${len(params)}")

    if identifier:
        params.append(identifier)
        where.append(f"COALESCE(dt.drone_serial, sl.hardware_mac) = ${len(params)}")

    params.append(limit)
    limit_ph = f"${len(params)}"

    sql = f"""
        SELECT
            sl.captured_at,
            COALESCE(s.label, s.sensor_id)      AS sensor_source,
            ST_Y(sl.phone_location)             AS phone_lat,
            ST_X(sl.phone_location)             AS phone_lng,
            sl.signal_type,
            sl.hardware_mac,
            sl.entity_name,
            sl.rssi,
            sl.uploaded_by,
            dt.drone_serial,
            ST_Y(dt.drone_location)             AS drone_lat,
            ST_X(dt.drone_location)             AS drone_lng,
            dt.altitude_m,
            ST_Y(dt.pilot_location)             AS pilot_lat,
            ST_X(dt.pilot_location)             AS pilot_lng,
            dt.speed_mps,
            dt.heading_deg,
            dt.ua_type,
            dt.height_m,
            dt.height_agl
        FROM signal_logs sl
        JOIN sensors s ON s.sensor_id = sl.sensor_id
        LEFT JOIN drone_telemetry dt ON dt.log_id = sl.log_id
        WHERE {' AND '.join(where)}
        ORDER BY sl.captured_at DESC
        LIMIT {limit_ph}
    """

    rows = await pool().fetch(sql, *params)

    data = []
    drone_serials: set[str] = set()
    sensors_seen: set[str] = set()

    for r in rows:
        sensors_seen.add(r["sensor_source"])
        record = {
            "timestamp": r["captured_at"].isoformat(),
            "sensor_source": r["sensor_source"],
            "sensor_coordinates": {"lat": r["phone_lat"], "lng": r["phone_lng"]},
            "signal_class": r["signal_type"],
            "identifier": r["drone_serial"] or r["hardware_mac"],
            "entity_name": r["entity_name"],
            "signal_strength_rssi": r["rssi"],
            "seen_by": r["uploaded_by"],
        }
        if r["signal_type"] == "DRONE" and r["drone_serial"]:
            drone_serials.add(r["drone_serial"])
            record["payload_details"] = {
                "drone_lat": r["drone_lat"],
                "drone_lng": r["drone_lng"],
                "drone_altitude_m": _num(r["altitude_m"]),
                "pilot_lat": r["pilot_lat"],
                "pilot_lng": r["pilot_lng"],
                "speed_mps": _num(r["speed_mps"]),
                "heading_deg": _num(r["heading_deg"]),
                "ua_type": r["ua_type"],
                "drone_height_m": _num(r["height_m"]),
                "drone_height_agl": r["height_agl"],
                "signal_strength_rssi": r["rssi"],
            }
        data.append(record)

    return SpatialTemporalResult(
        summary=QuerySummary(
            total_records_found=len(data),
            unique_drones_detected=len(drone_serials),
            sensor_coverage_count=len(sensors_seen),
        ),
        data=data,
    )


def _num(v):
    """asyncpg returns NUMERIC as Decimal; coerce to float for clean JSON."""
    return float(v) if v is not None else None


def _estimate_location(r, span_m: float, time_buckets: int):
    """RSSI-weighted best-guess of where a device actually is, with an honest
    uncertainty radius and a mobile flag.

    - Point estimate: power-weighted centroid of the observer (phone) positions —
      the estimate is pulled toward where the signal was strongest (closest passes).
    - closest_approach_m: rough range at the strongest RSSI via a log-distance
      path-loss model (TxRef ~ -59 dBm @ 1 m, path-loss exponent n ~ 2.5).
    - radius_m: closest-approach range + a movement allowance from the spatial span.
    - mobile: wide spatial span across several time windows => likely on the move,
      so the single-point estimate is less meaningful (widen the radius).
    """
    est_lat, est_lng = r["est_lat"], r["est_lng"]
    if est_lat is None or est_lng is None:
        return None
    rssi_max = r["rssi_max"]
    closest_m = 10 ** ((-59 - rssi_max) / (10 * 2.5)) if rssi_max is not None else 30.0
    closest_m = max(3.0, min(closest_m, 300.0))
    mobile = span_m > 150 and time_buckets >= 3
    strong_pass = rssi_max is not None and rssi_max > -60
    if strong_pass:
        # A close pass localizes well even if the device was also heard faintly far away.
        radius = closest_m + 15.0
    else:
        radius = closest_m + span_m * (0.5 if mobile else 0.25)
    radius = max(8.0, min(radius, 1000.0))
    out = {
        "lat": float(est_lat),
        "lng": float(est_lng),
        "radius_m": round(radius, 1),
        "closest_approach_m": round(closest_m, 1),
        "method": "rssi_weighted_centroid",
        "mobile": mobile,
    }
    if r["strong_lat"] is not None:
        out["closest_approach"] = {"lat": float(r["strong_lat"]), "lng": float(r["strong_lng"])}
    return out


@router.get("/entities", response_model=EntitiesResult)
async def entities(
    start_time: datetime = Query(...),
    end_time: datetime = Query(...),
    bounding_box: Optional[str] = Query(None, description="min_lat,min_lng,max_lat,max_lng"),
    filter_type: Optional[str] = Query(None, pattern="^(DRONE|WIFI|BLE|CELL|CAMERA)$"),
    limit: int = Query(2000, le=10000, ge=1),
):
    """Collapse raw detections into DISTINCT DEVICES (entities).

    One row per (signal_type, identifier) with a real detection_count, first/last seen,
    RSSI range, where it was seen (centroid + last location), and persistence signals
    (distinct 5-min time buckets + distinct locations + spatial span) used to flag a
    device that keeps reappearing as the operator moves — a potential follower.
    """
    where = ["sl.captured_at BETWEEN $1 AND $2"]
    params: list = [start_time, end_time]

    if bounding_box:
        min_lat, min_lng, max_lat, max_lng = _parse_bbox(bounding_box)
        params.extend([min_lng, min_lat, max_lng, max_lat])
        i = len(params)
        where.append(
            f"ST_Intersects(sl.phone_location, ST_MakeEnvelope(${i-3}, ${i-2}, ${i-1}, ${i}, 4326))"
        )
    if filter_type:
        params.append(filter_type)
        where.append(f"sl.signal_type = ${len(params)}")

    where_sql = " AND ".join(where)

    # Accurate totals (unaffected by the per-entity LIMIT).
    summary_row = await pool().fetchrow(
        f"""
        SELECT count(DISTINCT identifier) AS entities,
               count(*) AS detections,
               count(DISTINCT sensor_id) AS sensors
        FROM (
            SELECT COALESCE(dt.drone_serial, sl.hardware_mac) AS identifier, sl.sensor_id
            FROM signal_logs sl
            LEFT JOIN drone_telemetry dt ON dt.log_id = sl.log_id
            WHERE {where_sql}
            ORDER BY sl.captured_at DESC
            LIMIT 60000
        ) q
        """,
        *params,
    )

    list_params = params + [limit]
    limit_ph = f"${len(list_params)}"
    rows = await pool().fetch(
        f"""
        WITH base AS (
            -- Project geometry to plain lat/lng ONCE per row (avoids millions of
            -- repeated ST_X/ST_Y calls across the aggregates). RSSI pre-sanitized.
            SELECT
                sl.signal_type,
                COALESCE(dt.drone_serial, sl.hardware_mac) AS identifier,
                sl.captured_at,
                CASE WHEN sl.rssi BETWEEN -128 AND 0 THEN sl.rssi END AS rssi,
                sl.entity_name,
                sl.uploaded_by,
                ST_Y(sl.phone_location) AS plat,
                ST_X(sl.phone_location) AS plng,
                sl.raw_payload,
                dt.ua_type,
                dt.altitude_m,
                dt.height_m,
                dt.height_agl,
                ST_Y(dt.drone_location) AS drone_lat,
                ST_X(dt.drone_location) AS drone_lng,
                ST_Y(dt.pilot_location) AS pilot_lat,
                ST_X(dt.pilot_location) AS pilot_lng
            FROM signal_logs sl
            LEFT JOIN drone_telemetry dt ON dt.log_id = sl.log_id
            WHERE {where_sql}
            -- Bound the work: aggregate only the most-recent detections in the window.
            -- Keeps every row in the DB; just caps how many one query chews through.
            ORDER BY sl.captured_at DESC
            LIMIT 60000
        )
        SELECT
            signal_type AS signal_class,
            identifier,
            count(*) AS detection_count,
            min(captured_at) AS first_seen,
            max(captured_at) AS last_seen,
            min(rssi) AS rssi_min,
            max(rssi) AS rssi_max,
            (array_agg(rssi ORDER BY captured_at DESC) FILTER (WHERE rssi IS NOT NULL))[1] AS rssi_last,
            (array_agg(entity_name ORDER BY captured_at DESC)
                FILTER (WHERE entity_name IS NOT NULL))[1] AS entity_name,
            count(DISTINCT floor(extract(epoch FROM captured_at) / 300)) AS time_buckets,
            count(DISTINCT (round(plat::numeric, 4)::text || ',' || round(plng::numeric, 4)::text)) AS distinct_locations,
            avg(plat) AS centroid_lat,
            avg(plng) AS centroid_lng,
            (array_agg(plat ORDER BY captured_at DESC))[1] AS last_lat,
            (array_agg(plng ORDER BY captured_at DESC))[1] AS last_lng,
            -- RSSI-power-weighted position estimate (rssi already clamped to a real range).
            sum(power(10.0, COALESCE(rssi, -100) / 10.0) * plat)
                / NULLIF(sum(power(10.0, COALESCE(rssi, -100) / 10.0)), 0) AS est_lat,
            sum(power(10.0, COALESCE(rssi, -100) / 10.0) * plng)
                / NULLIF(sum(power(10.0, COALESCE(rssi, -100) / 10.0)), 0) AS est_lng,
            (array_agg(plat ORDER BY rssi DESC NULLS LAST))[1] AS strong_lat,
            (array_agg(plng ORDER BY rssi DESC NULLS LAST))[1] AS strong_lng,
            ST_Distance(
                ST_SetSRID(ST_MakePoint(min(plng), min(plat)), 4326)::geography,
                ST_SetSRID(ST_MakePoint(max(plng), max(plat)), 4326)::geography
            ) AS span_m,
            (array_agg(ua_type ORDER BY captured_at DESC) FILTER (WHERE ua_type IS NOT NULL))[1] AS ua_type,
            (array_agg(altitude_m ORDER BY captured_at DESC) FILTER (WHERE altitude_m IS NOT NULL))[1] AS alt_m,
            (array_agg(height_m ORDER BY captured_at DESC) FILTER (WHERE height_m IS NOT NULL))[1] AS height_m,
            (array_agg(height_agl ORDER BY captured_at DESC) FILTER (WHERE height_agl IS NOT NULL))[1] AS height_agl,
            (array_agg(drone_lat ORDER BY captured_at DESC) FILTER (WHERE drone_lat IS NOT NULL))[1] AS drone_lat,
            (array_agg(drone_lng ORDER BY captured_at DESC) FILTER (WHERE drone_lng IS NOT NULL))[1] AS drone_lng,
            (array_agg(pilot_lat ORDER BY captured_at DESC) FILTER (WHERE pilot_lat IS NOT NULL))[1] AS pilot_lat,
            (array_agg(pilot_lng ORDER BY captured_at DESC) FILTER (WHERE pilot_lng IS NOT NULL))[1] AS pilot_lng,
            (array_agg(raw_payload->>'adv_hex' ORDER BY captured_at DESC)
                FILTER (WHERE raw_payload->>'adv_hex' IS NOT NULL))[1] AS adv_hex,
            (array_agg((raw_payload->>'tx_power') ORDER BY captured_at DESC))[1] AS tx_power,
            (array_agg(raw_payload->>'mcc' ORDER BY captured_at DESC)
                FILTER (WHERE raw_payload->>'mcc' IS NOT NULL))[1] AS mcc,
            (array_agg(raw_payload->>'mnc' ORDER BY captured_at DESC)
                FILTER (WHERE raw_payload->>'mnc' IS NOT NULL))[1] AS mnc,
            (array_agg(raw_payload->>'capabilities' ORDER BY captured_at DESC)
                FILTER (WHERE raw_payload->>'capabilities' IS NOT NULL))[1] AS capabilities,
            array_agg(DISTINCT uploaded_by) FILTER (WHERE uploaded_by IS NOT NULL) AS seen_by
        FROM base
        GROUP BY signal_type, identifier
        ORDER BY detection_count DESC
        LIMIT {limit_ph}
        """,
        *list_params,
    )

    entities_out = []
    for r in rows:
        time_buckets = r["time_buckets"] or 0
        distinct_locations = r["distinct_locations"] or 0
        span_m = _num(r["span_m"]) or 0.0
        ent = {
            "identifier": r["identifier"],
            "signal_class": r["signal_class"],
            "entity_name": r["entity_name"],
            "detection_count": r["detection_count"],
            "first_seen": r["first_seen"].isoformat(),
            "last_seen": r["last_seen"].isoformat(),
            "rssi_min": r["rssi_min"],
            "rssi_max": r["rssi_max"],
            "rssi_last": r["rssi_last"],
            "time_buckets": time_buckets,
            "distinct_locations": distinct_locations,
            "span_m": round(span_m, 1),
            "centroid": {"lat": r["centroid_lat"], "lng": r["centroid_lng"]},
            "last_location": {"lat": r["last_lat"], "lng": r["last_lng"]},
            # Follower heuristic: keeps reappearing across time AND across space.
            "persistent": time_buckets >= 3 and distinct_locations >= 3 and span_m >= 40,
            # Which user account(s) captured this device (NULL-uploader legacy rows excluded).
            "seen_by": list(r["seen_by"]) if r["seen_by"] else [],
        }
        ent["estimated_location"] = _estimate_location(r, span_m, time_buckets)

        # Granular device identity — decoded locally from the stored raw payload.
        signal_class = r["signal_class"]
        vendor = category = model = None
        details: dict = {}
        if signal_class == "BLE":
            dec = decode_ble_adv(r["adv_hex"], r["tx_power"])
            vendor, category, model, details = (
                dec["vendor"], dec["category"], dec["model"], dec["details"],
            )
        elif signal_class == "WIFI":
            category = "wifi"
            vendor = wifi_vendor(r["identifier"])
            if r["capabilities"]:
                details["capabilities"] = r["capabilities"]
        elif signal_class == "CELL":
            category = "cell"
            vendor = cell_carrier(r["mcc"], r["mnc"])
            if r["mcc"]:
                details["mcc"] = r["mcc"]
            if r["mnc"]:
                details["mnc"] = r["mnc"]
        elif signal_class == "CAMERA":
            # Hidden-camera finder hit; the phone put a human label in entity_name.
            category = "camera"
        elif signal_class == "DRONE":
            category = "drone"
            model = r["ua_type"]

        ent["vendor"] = vendor
        ent["category"] = category
        ent["model"] = model
        ent["details"] = details

        if signal_class == "DRONE":
            ent["ua_type"] = r["ua_type"]
            ent["altitude_m"] = _num(r["alt_m"])
            ent["height_m"] = _num(r["height_m"])
            ent["height_agl"] = r["height_agl"]
            ent["drone_location"] = {"lat": r["drone_lat"], "lng": r["drone_lng"]}
            # Operator / pilot ground-station location, when the drone broadcasts it.
            if r["pilot_lat"] is not None and r["pilot_lng"] is not None:
                ent["pilot_location"] = {"lat": r["pilot_lat"], "lng": r["pilot_lng"]}
            if r["drone_lat"] is not None:
                ent["estimated_location"] = {
                    "lat": r["drone_lat"],
                    "lng": r["drone_lng"],
                    "radius_m": 0.0,
                    "closest_approach_m": 0.0,
                    "method": "broadcast_remote_id",
                    "mobile": True,
                }
        entities_out.append(ent)

    return EntitiesResult(
        summary=EntitiesSummary(
            total_entities=summary_row["entities"] or 0,
            total_detections=summary_row["detections"] or 0,
            sensor_coverage_count=summary_row["sensors"] or 0,
        ),
        entities=entities_out,
    )
