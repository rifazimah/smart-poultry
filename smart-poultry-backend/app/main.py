import logging
import math

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from .config import settings
from .database import engine

logger = logging.getLogger("smart_poultry")

app = FastAPI(
    title="Smart Poultry API",
    version="0.1.0-mvp",
    description="Lihat docs/spesifikasi/API_CONTRACT.md untuk daftar lengkap endpoint yang direncanakan.",
    # Production: dokumentasi interaktif & skema OpenAPI tidak dipublikasikan (peta seluruh API).
    docs_url=None if settings.environment == "production" else "/docs",
    redoc_url=None if settings.environment == "production" else "/redoc",
    openapi_url=None if settings.environment == "production" else "/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Total-Count"],  # total data untuk paginasi di frontend
)


def _tanpa_tak_hingga(nilai):
    """Ganti float NaN/Infinity (tak bisa ditulis sebagai JSON) dengan teksnya, di seluruh struktur."""
    if isinstance(nilai, float) and not math.isfinite(nilai):
        return str(nilai)
    if isinstance(nilai, dict):
        return {k: _tanpa_tak_hingga(v) for k, v in nilai.items()}
    if isinstance(nilai, (list, tuple)):
        return [_tanpa_tak_hingga(v) for v in nilai]
    return nilai


@app.exception_handler(RequestValidationError)
async def galat_validasi(request: Request, exc: RequestValidationError) -> JSONResponse:
    """
    Sama dengan handler 422 bawaan FastAPI, tetapi aman untuk body berisi NaN/Infinity: galat validasi memuat
    `input` asli, dan JSONResponse menolak menulis float tak hingga sehingga handler bawaan berakhir 500.
    """
    return JSONResponse(status_code=422, content={"detail": _tanpa_tak_hingga(jsonable_encoder(exc.errors()))})


@app.get("/health")
def health():
    """Cek cepat: server jalan & bisa dipanggil. Belum menyentuh database."""
    return {"status": "ok"}


@app.get("/health/db")
def health_db():
    """Cek kesiapan: server dapat menjalankan query ke database. 503 bila database tidak terjangkau."""
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception:
        logger.exception("Health check database gagal")
        return JSONResponse(status_code=503, content={"status": "error", "database": "tidak terjangkau"})
    return {"status": "ok", "database": "ok"}


from .routers import auth, users, kandang, masterdata, siklus, formulasi, perintah, device, stok, notifikasi, template  # noqa: E402

app.include_router(auth.router, prefix="/api/v1")
app.include_router(users.router, prefix="/api/v1")
app.include_router(kandang.router, prefix="/api/v1")
app.include_router(masterdata.router, prefix="/api/v1")
app.include_router(siklus.router, prefix="/api/v1")
app.include_router(formulasi.router, prefix="/api/v1")
app.include_router(perintah.router, prefix="/api/v1")
app.include_router(device.router, prefix="/api/v1")
app.include_router(stok.router, prefix="/api/v1")
app.include_router(notifikasi.router, prefix="/api/v1")
app.include_router(template.router, prefix="/api/v1")
