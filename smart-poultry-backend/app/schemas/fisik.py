import uuid
from typing import List, Optional
from pydantic import ConfigDict, BaseModel, Field
from datetime import datetime

from app.models.enums import StatusKandang, StatusAlat
from app.schemas.tipe import Lokasi, Masukan, Nama


class KandangCreate(Masukan):
    nama: Nama
    lokasi: Optional[Lokasi] = None


class KandangUpdate(Masukan):
    nama: Optional[Nama] = None
    lokasi: Optional[Lokasi] = None
    status: Optional[StatusKandang] = None


class KandangPublic(BaseModel):
    id: uuid.UUID
    pemilik_id: uuid.UUID
    nama: str
    lokasi: Optional[str] = None
    status: StatusKandang

    model_config = ConfigDict(from_attributes=True)


class KandangDetailPublic(KandangPublic):
    status_alat: Optional[StatusAlat] = None
    siklus_aktif_id: Optional[uuid.UUID] = None
    siklus_aktif_status: Optional[str] = None


class AlatPublic(BaseModel):
    id: uuid.UUID
    kandang_id: uuid.UUID
    status: StatusAlat
    versi_jadwal_aktif: Optional[int] = None
    waktu_terakhir_sinkron: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class WadahDetailPublic(BaseModel):
    id: uuid.UUID
    nomor_wadah: int
    bahan_pakan_id: Optional[uuid.UUID] = None
    nama_bahan: Optional[str] = None
    jumlah_stok: float = 0
    ambang_menipis: Optional[float] = None


class AlatDetailPublic(AlatPublic):
    """Alat + wadah + bahan + stok untuk layar kandang. Tidak memuat device_token."""
    wadah: List[WadahDetailPublic] = []


class AlatWithToken(AlatPublic):
    device_token: str


class TokenRotasiResponse(BaseModel):
    device_token: str


class WadahCreate(Masukan):
    nomor_wadah: int = Field(ge=1, le=1000)
    bahan_pakan_id: Optional[uuid.UUID] = None


class WadahUpdate(Masukan):
    bahan_pakan_id: Optional[uuid.UUID] = None


class WadahPublic(BaseModel):
    id: uuid.UUID
    alat_id: uuid.UUID
    nomor_wadah: int
    bahan_pakan_id: Optional[uuid.UUID] = None

    model_config = ConfigDict(from_attributes=True)
