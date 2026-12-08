from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field, field_validator

SignalType = Literal["WIFI", "BLE", "CELL", "DRONE", "CAMERA"]


# ---- Ingest (Android -> backend) -------------------------------------------
# Reject NaN/Infinity and out-of-range junk everywhere; string fields bounded to the
# schema widths so a malformed/hostile broadcast can't 500 the insert or ratchet state.
class DroneIn(BaseModel):
    model_config = {"extra": "ignore"}

    drone_serial: str = Field(max_length=128)
    drone_lat: float = Field(ge=-90, le=90, allow_inf_nan=False)
    drone_lng: float = Field(ge=-180, le=180, allow_inf_nan=False)
    altitude_m: Optional[float] = Field(default=None, allow_inf_nan=False)
    pilot_lat: Optional[float] = Field(default=None, ge=-90, le=90, allow_inf_nan=False)
    pilot_lng: Optional[float] = Field(default=None, ge=-180, le=180, allow_inf_nan=False)
    speed_mps: Optional[float] = Field(default=None, allow_inf_nan=False)
    heading_deg: Optional[float] = Field(default=None, ge=0, le=360, allow_inf_nan=False)
    ua_type: Optional[str] = Field(default=None, max_length=48)

    @field_validator("heading_deg", mode="before")
    @classmethod
    def _heading_unknown_sentinel(cls, v):
        # ASTM F3411 Remote ID broadcasts 361 as the "direction unknown" sentinel;
        # store any out-of-range heading as unknown instead of rejecting the batch.
        if v is None:
            return None
        try:
            f = float(v)
        except (TypeError, ValueError):
            return None
        return f if 0 <= f <= 360 else None
    # Drone-broadcast height (above ground / above takeoff), distinct from MSL altitude.
    height_m: Optional[float] = Field(default=None, allow_inf_nan=False)
    height_agl: Optional[bool] = None


class SignalIn(BaseModel):
    model_config = {"extra": "ignore"}

    captured_at: datetime
    phone_lat: float = Field(ge=-90, le=90, allow_inf_nan=False)
    phone_lng: float = Field(ge=-180, le=180, allow_inf_nan=False)
    location_accuracy_m: Optional[float] = Field(default=None, allow_inf_nan=False)
    signal_type: SignalType
    hardware_mac: Optional[str] = Field(default=None, max_length=64)
    entity_name: Optional[str] = Field(default=None, max_length=128)
    rssi: Optional[int] = Field(default=None, ge=-200, le=100)
    frequency_mhz: Optional[int] = Field(default=None, ge=0, le=1_000_000)
    raw_payload: Optional[Dict[str, Any]] = None
    drone: Optional[DroneIn] = None


class SensorIn(BaseModel):
    model_config = {"extra": "ignore"}

    sensor_id: str = Field(min_length=1, max_length=64)
    device_model: Optional[str] = Field(default=None, max_length=128)
    label: Optional[str] = Field(default=None, max_length=128)


class IngestBatch(BaseModel):
    sensor: SensorIn
    # Cap batch size so one request can't insert unbounded rows (the app pages at 200).
    signals: List[SignalIn] = Field(default_factory=list, max_length=1000)


class IngestResult(BaseModel):
    accepted: int
    drone_detections: int


# ---- Users (dashboard-managed accounts) ------------------------------------
class UserCreate(BaseModel):
    username: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_.\-]+$")
    password: str = Field(min_length=8, max_length=256)
    is_admin: bool = False


class UserPassword(BaseModel):
    password: str = Field(min_length=8, max_length=256)


class PasswordChange(BaseModel):
    """Self-service: a signed-in user changing their own password."""
    current_password: str
    new_password: str = Field(min_length=8, max_length=256)


class UserOut(BaseModel):
    username: str
    is_admin: bool
    created_at: Optional[datetime] = None


# ---- Sensors ---------------------------------------------------------------
class Sensor(BaseModel):
    sensor_id: str
    device_model: Optional[str] = None
    label: Optional[str] = None
    last_seen: Optional[datetime] = None


# ---- Spatial-temporal query (LLM bridge) -----------------------------------
class QuerySummary(BaseModel):
    total_records_found: int
    unique_drones_detected: int
    sensor_coverage_count: int


class SpatialTemporalResult(BaseModel):
    summary: QuerySummary
    data: List[Dict[str, Any]]


# ---- Entity aggregation (distinct devices, not raw detections) -------------
class EntitiesSummary(BaseModel):
    total_entities: int
    total_detections: int
    sensor_coverage_count: int


class EntitiesResult(BaseModel):
    summary: EntitiesSummary
    entities: List[Dict[str, Any]]
