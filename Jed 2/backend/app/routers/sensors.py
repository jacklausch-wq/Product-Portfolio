from __future__ import annotations

from typing import List

from fastapi import APIRouter, Depends

from ..auth import current_user
from ..db import pool
from ..models import Sensor

router = APIRouter(prefix="/api/v1", tags=["sensors"], dependencies=[Depends(current_user)])


@router.get("/sensors", response_model=List[Sensor])
async def list_sensors():
    rows = await pool().fetch(
        "SELECT sensor_id, device_model, label, last_seen FROM sensors ORDER BY last_seen DESC NULLS LAST"
    )
    return [dict(r) for r in rows]
