import uuid
from datetime import datetime
from typing import Optional
from pydantic import ConfigDict, BaseModel, Field

from app.schemas.tipe import Masukan
from app.models.enums import TipePerintah, StatusPerintah, StatusEksekusi, StatusAlat


class PerintahBeriMakanRequest(Masukan):
    formulasi_id: uuid.UUID


class LogEksekusiPublic(BaseModel):
    id: uuid.UUID
    perintah_id: uuid.UUID
    id_eksekusi_unik: uuid.UUID
    berat_aktual: Optional[float] = None
    status: StatusEksekusi
    dilaporkan_pada: datetime

    model_config = ConfigDict(from_attributes=True)


class PerintahPublic(BaseModel):
    id: uuid.UUID
    alat_id: uuid.UUID
    dibuat_oleh_id: uuid.UUID
    formulasi_id: Optional[uuid.UUID] = None
    tipe: TipePerintah
    command_id: uuid.UUID
    status: StatusPerintah
    dibuat_pada: datetime

    model_config = ConfigDict(from_attributes=True)


class PerintahDetailPublic(PerintahPublic):
    log_eksekusi: Optional[LogEksekusiPublic] = None


# --- DEVICE INTERFACE SCHEMAS ---

class DeviceHeartbeatRequest(Masukan):
    status: StatusAlat


class DeviceConfig(BaseModel):
    heartbeat_interval_seconds: int


class DeviceHeartbeatResponse(BaseModel):
    perintah_pending: Optional[PerintahPublic]
    config: DeviceConfig


class DeviceLogRequest(Masukan):
    id_eksekusi_unik: uuid.UUID
    berat_aktual: Optional[float] = Field(default=None, ge=0)
    status: StatusEksekusi
