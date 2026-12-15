import uuid
from datetime import date, datetime

from pydantic import ConfigDict, BaseModel, EmailStr

from app.schemas.tipe import KataSandiBaru, Masukan, Nama

from app.models.enums import PeranUser, StatusUser, StatusPenugasan


class UserPublic(BaseModel):
    """Schema untuk mengembalikan data User tanpa kata_sandi_hash."""
    id: uuid.UUID
    nama: str
    email: str
    role: PeranUser
    status: StatusUser
    dibuat_pada: datetime

    model_config = ConfigDict(from_attributes=True)


class UserCreate(Masukan):
    """Schema untuk membuat user baru."""
    nama: Nama
    email: EmailStr
    kata_sandi: KataSandiBaru
    role: PeranUser


class UserStatusUpdate(Masukan):
    """Schema untuk update status user."""
    status: StatusUser


class PenugasanKandangCreate(Masukan):
    """Schema untuk membuat penugasan."""
    kandang_id: uuid.UUID
    tanggal_mulai: date


class PenugasanKandangPublic(BaseModel):
    """Schema untuk mengembalikan data penugasan."""
    id: uuid.UUID
    user_id: uuid.UUID
    kandang_id: uuid.UUID
    tanggal_mulai: date
    status: StatusPenugasan

    model_config = ConfigDict(from_attributes=True)


class PenugasanDetailPublic(PenugasanKandangPublic):
    """Penugasan + nama pekerja dan kandang agar daftar dapat ditampilkan tanpa request tambahan."""
    nama_pekerja: str
    email_pekerja: str
    nama_kandang: str
