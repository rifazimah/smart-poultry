import uuid
from datetime import datetime
from typing import Optional
from pydantic import ConfigDict, BaseModel, Field

from app.schemas.tipe import Catatan, Masukan
from app.models.enums import JenisTransaksi


class IsiUlangStokRequest(Masukan):
    jumlah: float = Field(gt=0)


class KoreksiStokRequest(Masukan):
    jumlah_baru: float = Field(ge=0)
    alasan: Catatan


class StokPublic(BaseModel):
    id: uuid.UUID
    wadah_id: uuid.UUID
    jumlah_estimasi: float
    ambang_menipis: Optional[float] = None
    nama_bahan: Optional[str] = None # Akan diisi secara manual saat query

    model_config = ConfigDict(from_attributes=True)


class TransaksiStokPublic(BaseModel):
    id: uuid.UUID
    wadah_id: uuid.UUID
    dilakukan_oleh_id: uuid.UUID
    jenis: JenisTransaksi
    jumlah: float
    alasan: Optional[str] = None
    dibuat_pada: datetime

    model_config = ConfigDict(from_attributes=True)
