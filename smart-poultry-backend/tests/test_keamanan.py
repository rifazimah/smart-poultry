"""Audit keamanan pra-production: tenant siklus, kata sandi, token, pembatas login, validasi angka/teks, mode production."""
import json
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from sqlmodel import Session, select

from app.config import settings
from app.database import engine
from app.models.akses import User
from app.models.enums import PeranUser, StatusUser
from app.services import auth as layanan_auth
from tests.conftest import BACKEND_DIR, buat_user, login
from tests.helpers import API, buat_kandang, buat_master, formulasi_manual_valid, get, post

# Dibuat dengan passlib 1.7.4 + bcrypt 4.0.1 (pustaka lama) untuk memastikan akun lama tetap bisa login.
HASH_PASSLIB_RAHASIA123 = "$2b$12$rWUMqVyNmXkqPQRUgt9J5..chM2Y5BGD5BG2bcYnrO3tjBB9MYC5W"
HASH_PASSLIB_80_A = "$2b$12$6r4Z/UzYTMIe2DgRvnwuneTzyKG99p53NFDZtt5XZn725uzs7piaC"  # 'a' * 80 (dipotong ke 72 byte)


@pytest.fixture
def setup(client, pemilik):
    d = buat_master(client, pemilik)
    k = buat_kandang(client, pemilik, d)
    return d, k


# ---------- tenant: siklus tidak boleh memakai master data Pemilik lain ----------

def test_siklus_menolak_jenis_ayam_milik_pemilik_lain(client, pemilik, pemilik_lain):
    d_lain = buat_master(client, pemilik_lain)
    kandang = post(client, pemilik, "/kandang", {"nama": "Kandang Saya"})["id"]
    r = client.post(f"{API}/kandang/{kandang}/siklus", headers=pemilik, json={
        "jenis_ayam_id": d_lain.jenis_ayam, "fase_id": d_lain.fase_starter,
        "jumlah_ayam": 10, "tanggal_mulai": "2026-11-01",
    })
    assert r.status_code == 404, r.text
    assert get(client, pemilik, f"/kandang/{kandang}")["siklus_aktif_id"] is None


# ---------- kebijakan kata sandi ----------

@pytest.mark.parametrize("sandi", ["", "pendek7", "a" * 73, "é" * 37])  # 'é'*37 = 74 byte
def test_kata_sandi_pekerja_baru_harus_8_sampai_72_byte(client, pemilik, sandi):
    r = client.post(f"{API}/users", headers=pemilik,
                    json={"nama": "Budi", "email": "budi@example.com", "kata_sandi": sandi, "role": "PEKERJA"})
    assert r.status_code == 422, r.text


def test_kata_sandi_baru_terlalu_pendek_ditolak(client, pemilik):
    r = client.post(f"{API}/auth/ganti-kata-sandi", headers=pemilik,
                    json={"kata_sandi_lama": "rahasia123", "kata_sandi_baru": "123"})
    assert r.status_code == 422


# ---------- token: batal setelah ganti kata sandi, klaim wajib ----------

def test_ganti_kata_sandi_membatalkan_token_lama(client, pemilik):
    r = client.post(f"{API}/auth/ganti-kata-sandi", headers=pemilik,
                    json={"kata_sandi_lama": "rahasia123", "kata_sandi_baru": "sandiBaru123"})
    assert r.status_code == 204
    assert client.get(f"{API}/auth/me", headers=pemilik).status_code == 401
    baru = login(client, "pemilik@example.com", "sandiBaru123")
    assert client.get(f"{API}/auth/me", headers=baru).status_code == 200


def _token(payload: dict, secret: str | None = None, alg: str = "HS256") -> dict:
    return {"Authorization": f"Bearer {jwt.encode(payload, secret or settings.jwt_secret, algorithm=alg)}"}


def test_token_tanpa_sidik_sandi_ditolak(client, pemilik):
    exp = datetime.now(timezone.utc) + timedelta(hours=1)
    assert client.get(f"{API}/auth/me", headers=_token({"sub": "pemilik@example.com", "exp": exp})).status_code == 401


def test_token_tanpa_exp_ditolak(client, pemilik):
    with Session(engine) as s:
        user = s.exec(select(User).where(User.email == "pemilik@example.com")).one()
        pv = layanan_auth.sidik_sandi(user)
    assert client.get(f"{API}/auth/me", headers=_token({"sub": "pemilik@example.com", "pv": pv})).status_code == 401


def test_token_dengan_secret_lain_atau_alg_none_ditolak(client, pemilik):
    exp = datetime.now(timezone.utc) + timedelta(hours=1)
    body = {"sub": "pemilik@example.com", "pv": "x", "exp": exp}
    assert client.get(f"{API}/auth/me", headers=_token(body, secret="secret-lain-" + "x" * 32)).status_code == 401
    tanpa_tanda = jwt.encode(body, None, algorithm="none")
    assert client.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {tanpa_tanda}"}).status_code == 401


# ---------- hash kata sandi: kompatibel dengan hash lama passlib ----------

def test_hash_lama_passlib_tetap_bisa_login(client):
    with Session(engine) as s:
        s.add(User(nama="Lama", email="lama@example.com", kata_sandi_hash=HASH_PASSLIB_RAHASIA123,
                   role=PeranUser.PEMILIK, status=StatusUser.AKTIF))
        s.commit()
    assert client.get(f"{API}/auth/me", headers=login(client, "lama@example.com")).status_code == 200


def test_verifikasi_sandi_panjang_sama_dengan_passlib():
    assert layanan_auth.verify_password("a" * 80, HASH_PASSLIB_80_A)
    assert layanan_auth.verify_password("a" * 72, HASH_PASSLIB_80_A)  # bcrypt hanya memakai 72 byte
    assert not layanan_auth.verify_password("a" * 71, HASH_PASSLIB_80_A)
    assert not layanan_auth.verify_password("apa saja", "bukan-hash-bcrypt")


# ---------- login: waktu respons & pembatas per alamat klien ----------

def test_email_tak_terdaftar_tetap_menjalankan_bcrypt(client, monkeypatch):
    dipanggil = []
    asli = layanan_auth.verify_password
    monkeypatch.setattr(layanan_auth, "verify_password", lambda p, h: dipanggil.append(h) or asli(p, h))
    r = client.post(f"{API}/auth/login", json={"email": "hantu@example.com", "kata_sandi": "salah"})
    assert r.status_code == 401
    assert dipanggil == [layanan_auth._HASH_PALSU]


def test_pembatas_per_ip_menghentikan_password_spraying(client, pemilik):
    assert settings.login_max_gagal_per_ip == 20
    for i in range(20):  # 20 email berbeda: masing-masing di bawah batas per email
        r = client.post(f"{API}/auth/login", json={"email": f"korban{i}@example.com", "kata_sandi": "salah"})
        assert r.status_code == 401, (i, r.text)
    r = client.post(f"{API}/auth/login", json={"email": "pemilik@example.com", "kata_sandi": "rahasia123"})
    assert r.status_code == 429 and "Retry-After" in r.headers


def test_login_sukses_tidak_mereset_hitungan_ip(client, pemilik):
    for i in range(19):
        client.post(f"{API}/auth/login", json={"email": f"korban{i}@example.com", "kata_sandi": "salah"})
    login(client, "pemilik@example.com")
    client.post(f"{API}/auth/login", json={"email": "lagi@example.com", "kata_sandi": "salah"})
    r = client.post(f"{API}/auth/login", json={"email": "lagi2@example.com", "kata_sandi": "salah"})
    assert r.status_code == 429


# ---------- validasi angka dan teks ----------

def _json_mentah(client, h, path, teks):
    """POST body JSON apa adanya (boleh berisi NaN/Infinity, yang ditolak encoder httpx) dengan Content-Type JSON."""
    return client.post(API + path, headers={**h, "Content-Type": "application/json"}, content=teks)


def _tolak_tak_hingga(r, field):
    """422 karena angka tak hingga (bukan galat lain), dan respons tetap JSON valid (inf/NaN tidak bocor ke body)."""
    assert r.status_code == 422, r.text
    detail = json.loads(r.text, parse_constant=lambda c: pytest.fail(f"body memuat {c}"))["detail"]
    assert any(e["type"] == "finite_number" and e["loc"][-1] == field for e in detail), detail


def test_isi_ulang_infinity_dan_nan_ditolak(client, pemilik, setup):
    _, k = setup
    for nilai in ("Infinity", "NaN", "-Infinity"):
        r = _json_mentah(client, pemilik, f"/wadah/{k.wadah['jagung']}/stok/isi-ulang", f'{{"jumlah": {nilai}}}')
        _tolak_tak_hingga(r, "jumlah")


def test_koreksi_stok_infinity_ditolak(client, pemilik, setup):
    _, k = setup
    r = _json_mentah(client, pemilik, f"/wadah/{k.wadah['jagung']}/stok/koreksi", '{"jumlah_baru": Infinity, "alasan": "uji"}')
    _tolak_tak_hingga(r, "jumlah_baru")


def test_simpan_formulasi_dengan_proporsi_nan_ditolak(client, pemilik, setup):
    _, k = setup
    preview = post(client, pemilik, f"/siklus/{k.siklus_id}/formulasi/otomatis")
    preview["item"][0]["proporsi"] = float("nan")
    # json.dumps bawaan Python menulis NaN apa adanya (httpx menolaknya), sama seperti klien yang nakal.
    r = _json_mentah(client, pemilik, "/formulasi", json.dumps(preview))
    _tolak_tak_hingga(r, "proporsi")


def test_proporsi_manual_di_luar_0_1_ditolak(client, pemilik, setup):
    d, k = setup
    body = formulasi_manual_valid(d)
    body["item"][0]["proporsi"] = 1.5
    r = client.post(f"{API}/siklus/{k.siklus_id}/formulasi/manual", headers=pemilik, json=body)
    assert r.status_code == 422


def test_frekuensi_makan_nol_ditolak_bukan_500(client, pemilik):
    d = buat_master(client, pemilik)
    r = client.put(f"{API}/fase/{d.fase_starter}/standar-konsumsi", headers=pemilik,
                   json={"gram_per_ekor_per_hari": 50, "frekuensi_makan": 0, "durasi_aduk": 30, "volume_air": 200})
    assert r.status_code == 422


def test_berat_aktual_negatif_dari_alat_ditolak(client, pemilik, setup):
    _, k = setup
    r = client.post(f"{API}/device/perintah/00000000-0000-0000-0000-000000000000/log",
                    headers={"X-Device-Token": k.device_token},
                    json={"id_eksekusi_unik": "00000000-0000-0000-0000-000000000001", "berat_aktual": -5, "status": "SUKSES"})
    assert r.status_code == 422


@pytest.mark.parametrize("path,body", [
    ("/kandang", {"nama": "x" * 101}),
    ("/kandang", {"nama": ""}),
    ("/kandang", {"nama": "Kandang", "lokasi": "x" * 256}),
    ("/jenis-ayam", {"nama": "x" * 101}),
    ("/nutrisi", {"nama": "Protein", "satuan": "x" * 31, "tipe_batas": "MINIMUM"}),
    ("/bahan-pakan", {"nama": "Jagung", "harga": -1}),
    ("/bahan-pakan", {"nama": "Jagung", "batas_maksimum": 1.5}),
])
def test_teks_dan_angka_di_luar_batas_ditolak(client, pemilik, path, body):
    r = client.post(API + path, headers=pemilik, json=body)
    assert r.status_code == 422, r.text


def test_alasan_koreksi_terlalu_panjang_ditolak(client, pemilik, setup):
    _, k = setup
    r = client.post(f"{API}/wadah/{k.wadah['jagung']}/stok/koreksi", headers=pemilik,
                    json={"jumlah_baru": 10, "alasan": "x" * 501})
    assert r.status_code == 422


# ---------- mode production ----------

def test_swagger_login_mati_di_production(client, pemilik, monkeypatch):
    monkeypatch.setattr(settings, "environment", "production")
    r = client.post(f"{API}/auth/swagger-login", data={"username": "pemilik@example.com", "password": "rahasia123"})
    assert r.status_code == 404


def test_docs_dan_openapi_mati_di_production():
    env = {**os.environ, "ENVIRONMENT": "production", "JWT_SECRET": "k" * 20 + "R4nd0m-Secret-9876543210"}
    kode = ("from fastapi.testclient import TestClient; from app.main import app; c = TestClient(app); "
            "print([c.get(p).status_code for p in ('/docs', '/redoc', '/openapi.json', '/health')])")
    hasil = subprocess.run([sys.executable, "-c", kode], cwd=BACKEND_DIR, env=env, capture_output=True, text=True, timeout=60)
    assert hasil.returncode == 0, hasil.stderr
    assert hasil.stdout.strip() == "[404, 404, 404, 200]"


def test_docs_tetap_ada_di_development(client):
    assert client.get("/docs").status_code == 200
    assert client.get("/openapi.json").status_code == 200


def test_user_nonaktif_tetap_ditolak_dengan_token_lama(client, pemilik):
    uid = buat_user("budi@example.com", role=PeranUser.PEKERJA, sandi="budi12345")
    h = login(client, "budi@example.com", "budi12345")
    with Session(engine) as s:
        u = s.get(User, uid)
        u.status = StatusUser.NONAKTIF
        s.add(u)
        s.commit()
    assert client.get(f"{API}/auth/me", headers=h).status_code == 403
