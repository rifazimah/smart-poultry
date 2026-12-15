import uuid
from typing import Optional
from pydantic import ConfigDict, BaseModel, Field
from app.models.enums import TipeBatas, StatusBahan
from app.schemas.tipe import Masukan, Nama, Satuan


# --- JENIS AYAM ---
class JenisAyamCreate(Masukan):
    nama: Nama


class JenisAyamUpdate(Masukan):
    nama: Optional[Nama] = None


class JenisAyamPublic(BaseModel):
    id: uuid.UUID
    pemilik_id: uuid.UUID
    nama: str

    model_config = ConfigDict(from_attributes=True)


# --- FASE ---
class FaseCreate(Masukan):
    nama: Nama
    umur_min_hari: int = Field(ge=0)
    umur_max_hari: int = Field(ge=0)


class FaseUpdate(Masukan):
    nama: Optional[Nama] = None
    umur_min_hari: Optional[int] = Field(default=None, ge=0)
    umur_max_hari: Optional[int] = Field(default=None, ge=0)


class FasePublic(BaseModel):
    id: uuid.UUID
    jenis_ayam_id: uuid.UUID
    nama: str
    umur_min_hari: int
    umur_max_hari: int

    model_config = ConfigDict(from_attributes=True)


# --- NUTRISI ---
class NutrisiCreate(Masukan):
    nama: Nama
    satuan: Satuan
    tipe_batas: TipeBatas


class NutrisiUpdate(Masukan):
    nama: Optional[Nama] = None
    satuan: Optional[Satuan] = None
    tipe_batas: Optional[TipeBatas] = None


class NutrisiPublic(BaseModel):
    id: uuid.UUID
    pemilik_id: uuid.UUID
    nama: str
    satuan: str
    tipe_batas: TipeBatas

    model_config = ConfigDict(from_attributes=True)


# --- BAHAN PAKAN ---
class BahanPakanCreate(Masukan):
    nama: Nama
    harga: Optional[float] = Field(default=None, ge=0)
    batas_maksimum: Optional[float] = Field(default=None, ge=0, le=1)


class BahanPakanUpdate(Masukan):
    nama: Optional[Nama] = None
    harga: Optional[float] = Field(default=None, ge=0)
    batas_maksimum: Optional[float] = Field(default=None, ge=0, le=1)
    status_sistem: Optional[StatusBahan] = None


class BahanPakanPublic(BaseModel):
    id: uuid.UUID
    pemilik_id: uuid.UUID
    nama: str
    harga: Optional[float] = None
    status_sistem: StatusBahan
    batas_maksimum: Optional[float] = None

    model_config = ConfigDict(from_attributes=True)


# --- STANDAR KONSUMSI ---
class StandarKonsumsiCreateUpdate(Masukan):
    gram_per_ekor_per_hari: float = Field(gt=0)
    frekuensi_makan: int = Field(gt=0, le=48)  # pembagi berat per sesi: 0 -> ZeroDivisionError
    durasi_aduk: int = Field(ge=0)
    volume_air: float = Field(ge=0)


class StandarKonsumsiPublic(BaseModel):
    id: uuid.UUID
    fase_id: uuid.UUID
    gram_per_ekor_per_hari: float
    frekuensi_makan: int
    durasi_aduk: int
    volume_air: float

    model_config = ConfigDict(from_attributes=True)


# --- KANDUNGAN NUTRISI BAHAN ---
class KandunganNutrisiBahanInput(Masukan):
    nutrisi_id: uuid.UUID
    nilai_per_kg: float = Field(ge=0)


class KandunganNutrisiBahanPublic(BaseModel):
    id: uuid.UUID
    bahan_pakan_id: uuid.UUID
    nutrisi_id: uuid.UUID
    nilai_per_kg: float

    model_config = ConfigDict(from_attributes=True)


# --- KEBUTUHAN NUTRISI FASE ---
class KebutuhanNutrisiFaseInput(Masukan):
    nutrisi_id: uuid.UUID
    batas_min: Optional[float] = None
    batas_max: Optional[float] = None


class KebutuhanNutrisiFasePublic(BaseModel):
    id: uuid.UUID
    fase_id: uuid.UUID
    nutrisi_id: uuid.UUID
    batas_min: Optional[float] = None
    batas_max: Optional[float] = None

    model_config = ConfigDict(from_attributes=True)


class KebutuhanNutrisiFaseDetail(KebutuhanNutrisiFasePublic):
    """Kebutuhan nutrisi fase + nama dan satuan nutrisi (untuk layar edit)."""
    nama_nutrisi: str
    satuan: str


class KandunganNutrisiBahanDetail(KandunganNutrisiBahanPublic):
    """Kandungan nutrisi bahan + nama dan satuan nutrisi (untuk layar edit)."""
    nama_nutrisi: str
    satuan: str
