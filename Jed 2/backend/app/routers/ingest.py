from __future__ import annotations

import json

from fastapi import APIRouter, Depends

from ..auth import current_user
from ..db import pool
from ..models import IngestBatch, IngestResult

router = APIRouter(prefix="/api/v1", tags=["ingest"])


def _clean(v):
    """Strip NUL (0x00) bytes — Postgres text/jsonb can't store them, and junk
    BLE device names often contain them. Recurses into raw_payload dicts/lists."""
    if isinstance(v, str):
        return v.replace("\x00", "")
    if isinstance(v, dict):
        return {k: _clean(val) for k, val in v.items()}
    if isinstance(v, list):
        return [_clean(x) for x in v]
    return v


@router.post("/ingest", response_model=IngestResult)
async def ingest(batch: IngestBatch, user: dict = Depends(current_user)):
    # Stamp every detection with the authenticated account that captured it, so the
    # dashboard can label each drone with which user saw it. Data stays global.
    uploaded_by = user["username"]
    drone_count = 0
    async with pool().acquire() as conn:
        async with conn.transaction():
            # Upsert sensor + bump last_seen to the newest capture in this batch.
            last_seen = max((s.captured_at for s in batch.signals), default=None)
            await conn.execute(
                """
                INSERT INTO sensors (sensor_id, device_model, label, last_seen)
                VALUES ($1, $2, $3, $4)
                ON CONFLICT (sensor_id) DO UPDATE SET
                    device_model = COALESCE(EXCLUDED.device_model, sensors.device_model),
                    label        = COALESCE(EXCLUDED.label, sensors.label),
                    last_seen    = GREATEST(sensors.last_seen, EXCLUDED.last_seen)
                """,
                batch.sensor.sensor_id,
                _clean(batch.sensor.device_model),
                _clean(batch.sensor.label),
                last_seen,
            )

            for sig in batch.signals:
                log_id = await conn.fetchval(
                    """
                    INSERT INTO signal_logs
                        (sensor_id, captured_at, phone_location, location_accuracy_m,
                         signal_type, hardware_mac, entity_name, rssi, frequency_mhz,
                         raw_payload, uploaded_by)
                    VALUES
                        ($1, $2, ST_SetSRID(ST_MakePoint($3, $4), 4326), $5,
                         $6, $7, $8, $9, $10, $11::jsonb, $12)
                    RETURNING log_id
                    """,
                    batch.sensor.sensor_id,
                    sig.captured_at,
                    sig.phone_lng,       # ST_MakePoint(x=lng, y=lat)
                    sig.phone_lat,
                    sig.location_accuracy_m,
                    sig.signal_type,
                    _clean(sig.hardware_mac),
                    _clean(sig.entity_name),
                    sig.rssi,
                    sig.frequency_mhz,
                    json.dumps(_clean(sig.raw_payload)) if sig.raw_payload is not None else None,
                    uploaded_by,
                )

                if sig.signal_type == "DRONE" and sig.drone is not None:
                    d = sig.drone
                    pilot_geom = None
                    await conn.execute(
                        """
                        INSERT INTO drone_telemetry
                            (log_id, drone_serial, drone_location, altitude_m,
                             pilot_location, speed_mps, heading_deg, ua_type,
                             height_m, height_agl)
                        VALUES
                            ($1, $2, ST_SetSRID(ST_MakePoint($3, $4), 4326), $5,
                             CASE WHEN $6::float8 IS NULL OR $7::float8 IS NULL THEN NULL
                                  ELSE ST_SetSRID(ST_MakePoint($6, $7), 4326) END,
                             $8, $9, $10, $11, $12)
                        """,
                        log_id,
                        _clean(d.drone_serial),
                        d.drone_lng,
                        d.drone_lat,
                        d.altitude_m,
                        d.pilot_lng,
                        d.pilot_lat,
                        d.speed_mps,
                        d.heading_deg,
                        _clean(d.ua_type),
                        d.height_m,
                        d.height_agl,
                    )
                    drone_count += 1

    return IngestResult(accepted=len(batch.signals), drone_detections=drone_count)
