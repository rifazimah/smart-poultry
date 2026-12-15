import uuid
from datetime import datetime
from typing import Optional, List
from pydantic import ConfigDict, BaseModel, Field
from app.models.enums import ModeFormulasi, StatusFormulasi, StatusNutrisi
from app.schemas.tipe import Masukan


class FormulasiItemInput(Masukan):
    bahan_pakan_id: uuid.UUID
    proporsi: float = Field(ge=0, le=1)


class FormulasiManualRequest(Masukan):
    item: List[FormulasiItemInput] = Field(max_length=100)


class FormulasiItemOutput(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)

    bahan_pakan_id: uuid.UUID
    nama_bahan: str
    proporsi: float
    berat_per_sesi: float


class NutrisiHasilOutput(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)

    nutrisi_id: uuid.UUID
    nama_nutrisi: str
    nilai_hasil: float
    batas_min: Optional[float] = None
    batas_max: Optional[float] = None
    status: StatusNutrisi
    # Hanya pada preview TIDAK_SEMPURNA hasil diagnosis (S-1): penjelasan nutrisi yang bermasalah.
    keterangan: Optional[str] = None


class FormulasiPreview(BaseModel):
    """
    Tidak disimpan ke DB langsung, ini adalah respon dari proses formulasi (baik OTOMATIS maupun MANUAL).
    Jika disimpan, struktur ini akan diubah jadi entitas Formulasi, FormulasiItem, FormulasiNutrisiHasil.
    Juga body POST /formulasi: NaN/Infinity ditolak (NaN lolos pemeriksaan "total proporsi = 1").
    """
    model_config = ConfigDict(allow_inf_nan=False)

    siklus_id: uuid.UUID
    mode: ModeFormulasi
    status: StatusFormulasi
    total_biaya_per_kg: Optional[float] = None
    item: List[FormulasiItemOutput] = Field(max_length=100)
    nutrisi_hasil: List[NutrisiHasilOutput]
    pesan: Optional[str] = None


class FormulasiPublic(BaseModel):
    id: uuid.UUID
    siklus_id: uuid.UUID
    dibuat_oleh_id: uuid.UUID
    mode: ModeFormulasi
    total_biaya_per_kg: Optional[float] = None
    status: StatusFormulasi
    aktif: bool
    dibuat_pada: datetime

    model_config = ConfigDict(from_attributes=True)


class FormulasiItemPublic(BaseModel):
    id: uuid.UUID
    bahan_pakan_id: uuid.UUID
    nama_bahan: Optional[str] = None
    proporsi: float
    berat_per_sesi: float

    model_config = ConfigDict(from_attributes=True)


class FormulasiNutrisiHasilPublic(BaseModel):
    id: uuid.UUID
    nutrisi_id: uuid.UUID
    nama_nutrisi: Optional[str] = None
    satuan: Optional[str] = None
    nilai_hasil: float
    status: StatusNutrisi

    model_config = ConfigDict(from_attributes=True)


class FormulasiLengkapPublic(FormulasiPublic):
    item: List[FormulasiItemPublic]
    nutrisi_hasil: List[FormulasiNutrisiHasilPublic]
