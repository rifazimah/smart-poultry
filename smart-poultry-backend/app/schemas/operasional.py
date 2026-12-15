import uuid
from datetime import date
from typing import Optional
from pydantic import ConfigDict, BaseModel, Field
from app.models.enums import StatusSiklus, JenisPerubahan
from app.schemas.tipe import Catatan, Masukan


# --- SIKLUS KANDANG ---
class SiklusKandangCreate(Masukan):
    jenis_ayam_id: uuid.UUID
    fase_id: uuid.UUID
    jumlah_ayam: int = Field(gt=0)
    tanggal_mulai: date


class SiklusKandangUpdateFase(Masukan):
    fase_id: uuid.UUID


class SiklusKandangUpdate(Masukan):
    """Koreksi data siklus yang salah input (Pemilik)."""
    jumlah_ayam: Optional[int] = Field(default=None, ge=0)
    tanggal_mulai: Optional[date] = None


class SiklusKandangPublic(BaseModel):
    id: uuid.UUID
    kandang_id: uuid.UUID
    jenis_ayam_id: uuid.UUID
    fase_id: uuid.UUID
    jumlah_ayam: int
    tanggal_mulai: date
    status: StatusSiklus

    model_config = ConfigDict(from_attributes=True)


# --- PERUBAHAN POPULASI ---
class PerubahanPopulasiCreate(Masukan):
    jenis: JenisPerubahan
    jumlah: int = Field(gt=0)
    tanggal: date
    catatan: Optional[Catatan] = None


class PerubahanPopulasiPublic(BaseModel):
    id: uuid.UUID
    siklus_id: uuid.UUID
    jenis: JenisPerubahan
    jumlah: int
    tanggal: date
    catatan: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)
