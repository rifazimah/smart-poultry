"""
Dasar dan tipe bersama untuk skema MASUKAN (body request).

- `Masukan` menolak NaN/Infinity pada semua angka (JSON Python menerima `Infinity`, yang lalu tersimpan
  sebagai stok/proporsi tak hingga) dan membatasi panjang setiap teks sebagai pengaman umum.
- Tipe teks di bawah memberi batas yang lebih ketat untuk kolom yang tampil di UI.
"""
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

BATAS_TEKS_UMUM = 1000
BCRYPT_MAKS_BYTE = 72


class Masukan(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False, str_max_length=BATAS_TEKS_UMUM)


Nama = Annotated[str, Field(min_length=1, max_length=100)]
Lokasi = Annotated[str, Field(max_length=255)]
Catatan = Annotated[str, Field(max_length=500)]
Satuan = Annotated[str, Field(min_length=1, max_length=30)]


def _maks_72_byte(v: str) -> str:
    # bcrypt hanya memakai 72 byte pertama; tolak daripada memotong diam-diam (karakter non-ASCII > 1 byte).
    if len(v.encode("utf-8")) > BCRYPT_MAKS_BYTE:
        raise ValueError(f"Kata sandi maksimal {BCRYPT_MAKS_BYTE} byte")
    return v


KataSandiBaru = Annotated[
    str,
    Field(min_length=8, max_length=BCRYPT_MAKS_BYTE, description="8-72 karakter"),
    AfterValidator(_maks_72_byte),
]
