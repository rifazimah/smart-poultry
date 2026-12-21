# Panduan Operasional: Container, CI, dan Production

Melengkapi [setup-backend](setup-backend.md) (lingkungan lokal). Dokumen ini untuk menjalankan backend di Docker, membaca hasil CI,
dan menyiapkan deployment. Staging online belum ada (keputusan D-10: tiap anggota memakai database lokal); isi dokumen ini siap dipakai ketika staging dibutuhkan.

## 1. Variabel lingkungan

Backend membaca environment (atau `.env` di folder `smart-poultry-backend` saat dijalankan di komputer).

| Variabel | Bawaan | Production | Keterangan |
|---|---|---|---|
| `ENVIRONMENT` | `development` | **`production`** | Pada `production` aplikasi **menolak start** bila `JWT_SECRET` lemah/bawaan, mematikan SQL echo, serta mematikan `/docs`, `/redoc`, `/openapi.json`, dan `/auth/swagger-login` (404) |
| `DATABASE_URL` | postgres lokal | wajib | `postgresql+psycopg://USER:PASSWORD@HOST:PORT/DB`. Dalam compose host-nya `db`; dari container ke database di host gunakan `host.docker.internal` |
| `JWT_SECRET` | `ganti-ini-di-.env` | **wajib, ≥ 32 karakter acak** | Tidak boleh mengandung kata `ganti`/placeholder. Buat: `python -c "import secrets; print(secrets.token_urlsafe(48))"` |
| `JWT_EXPIRE_MINUTES` | 1440 | sesuaikan | Masa berlaku token login |
| `CORS_ORIGINS` | `localhost:5173`, `:3000` | domain frontend | JSON array, mis. `["https://app.contoh.id"]` |
| `LOGIN_MAX_GAGAL` / `LOGIN_JENDELA_DETIK` | 5 / 300 | sesuaikan | Percobaan login gagal per email+alamat klien sebelum 429 |
| `LOGIN_MAX_GAGAL_PER_IP` | 20 | sesuaikan | Percobaan login gagal per alamat klien (semua email) sebelum 429; mencegah *password spraying* |
| `ADMIN_EMAIL` / `ADMIN_PASSWORD` | `admin@smartpoultry.com` / kosong | isi `ADMIN_PASSWORD` atau biarkan acak | Hanya untuk `seed_admin.py` |
| `DEVICE_HEARTBEAT_INTERVAL_SECONDS` | 10 | 10 | Interval heartbeat alat |
| `PERINTAH_TIMEOUT_PENDING_SECONDS` / `_BERJALAN_SECONDS` | 60 / 300 | sesuaikan | Batas waktu perintah |
| `ALAT_OFFLINE_AFTER_SECONDS` | 0 (=3× heartbeat) | — | Batas alat dianggap offline |
| `SQL_ECHO` | `false` | diabaikan | Dipaksa `false` pada production |

Khusus container: `PORT` (default 8000), `MIGRATE_ON_START` (default `true`), `UVICORN_ARGS` (argumen tambahan uvicorn).
Khusus compose: `POSTGRES_PORT` (default 5432), `BACKEND_PORT` (default 8000).

## 2. Menjalankan backend di Docker

> `docker-compose.yml` **hanya untuk komputer lokal**: password database tertulis di repo, port database terbuka, dan backend berjalan sebagai `development`.
> Untuk server gunakan `docker-compose.prod.yml` (bagian [Compose production](#compose-production)).

### Dengan docker compose (lokal/uji)
`docker compose up -d` tetap hanya menyalakan database. Backend ada di profil `app`:

```bash
docker compose --profile app up -d --build      # build image + jalankan db dan backend
docker compose ps                                # backend harus "healthy"
docker compose --profile app logs -f backend   # frontend statis ada di profil `web`, lihat docs/panduan/frontend.md
docker compose --profile app down                # hentikan (data DB tetap); tambahkan -v untuk menghapus data
```
Backend tersedia di `http://localhost:8000` (ubah dengan `BACKEND_PORT`). Mulai-ulang tidak perlu migrasi manual: lihat bagian 3.
Di Docker-di-WSL, jaga sesi WSL tetap hidup ([setup-backend](setup-backend.md#khusus-jalur-b-docker-di-wsl-ubuntu)).

### Compose production
`docker-compose.prod.yml` menjalankan database, backend, dan frontend Nginx untuk server:

```bash
cp .env.prod.example .env.prod      # isi POSTGRES_PASSWORD, JWT_SECRET, CORS_ORIGINS, VITE_API_BASE_URL (jangan di-commit)
docker compose -f docker-compose.prod.yml --env-file .env.prod up -d --build
docker compose -f docker-compose.prod.yml --env-file .env.prod exec backend python seed_admin.py
```

- Compose **menolak jalan** bila salah satu rahasia kosong; `ENVIRONMENT=production` sudah ditetapkan.
- Database **tidak** membuka port. Backend (`127.0.0.1:8000`) dan web (`127.0.0.1:8080`) hanya terjangkau dari host: pasang reverse proxy
  (Caddy/Nginx) dengan TLS di depannya, mis. `app.contoh.id` → 8080 dan `api.contoh.id` → 8000.
- Karena port backend hanya di loopback, `UVICORN_ARGS` bawaan `--proxy-headers --forwarded-allow-ips=*` aman dan membuat pembatas login melihat IP klien asli.
  Jangan memakai nilai ini bila port backend dibuka ke publik.
- Server dengan Podman (tanpa Docker) dan Caddy yang sudah berjalan di container: ikuti [deploy-podman](deploy-podman.md)
  (`BIND_IP`, `RESTART_POLICY=always`, image dibangun di laptop dengan `deploy/kirim-image.sh` lalu `up -d --no-build`).
- Nama proyek `smart-poultry-prod` (volume terpisah dari compose lokal). Gunakan password aman-URL (`secrets.token_urlsafe`) karena ikut disusun ke `DATABASE_URL`.

### Image mandiri
```bash
docker build -t smart-poultry-backend ./smart-poultry-backend
docker run -d --name backend -p 8000:8000 \
  -e ENVIRONMENT=production \
  -e DATABASE_URL='postgresql+psycopg://USER:PASSWORD@HOST:5432/smart_poultry' \
  -e JWT_SECRET='<string acak >= 32 karakter>' \
  -e CORS_ORIGINS='["https://app.contoh.id"]' \
  smart-poultry-backend
```
Sifat image: `python:3.12-slim`, ±630 MB, berjalan sebagai user non-root (uid 10001), `HEALTHCHECK` ke `/health`. Hanya berisi `app/`, `alembic/`, `alembic.ini`, `seed_admin.py`
(tanpa test dan `seed_demo.py`).

## 3. Migrasi database

Entrypoint menjalankan `alembic upgrade head` setiap container start (keputusan: otomatis, paling sederhana untuk satu instance). Konsekuensi:
- Migrasi baru ikut terpasang saat image baru dijalankan; **cadangkan database sebelum deploy** yang membawa migrasi.
- Dengan beberapa instance sekaligus, jalankan migrasi dari satu tempat saja: set `MIGRATE_ON_START=false` pada instance biasa dan jalankan sekali
  `docker run --rm -e DATABASE_URL=... smart-poultry-backend alembic upgrade head`.
- Migrasi `c5f8b2a41d7e` (hash token alat) mengubah token lama menjadi hash di tempat; alat yang sudah terdaftar tetap valid dengan token lamanya.
  Downgrade tidak dapat memulihkan token mentah (semua alat perlu dirotasi tokennya).

## 4. Akun admin pertama

```bash
docker compose --profile app exec backend python seed_admin.py                       # development: admin123 (hanya lokal!)
docker compose --profile app exec -e ADMIN_PASSWORD='<kata sandi kuat>' backend python seed_admin.py
```
Pada `ENVIRONMENT=production` tanpa `ADMIN_PASSWORD`, password **acak** dicetak sekali di akhir output; simpan segera lalu ganti lewat `POST /auth/ganti-kata-sandi`.
`seed_demo.py` sengaja menolak berjalan di production dan tidak ada di image.

## 5. Health check

| Endpoint | Menyentuh DB | Pakai untuk |
|---|---|---|
| `GET /health` | tidak | *Liveness*: proses hidup (dipakai `HEALTHCHECK` image) |
| `GET /health/db` | ya (`SELECT 1`) | *Readiness*/monitoring: 200 `{"status":"ok","database":"ok"}`, 503 bila database tidak terjangkau (tanpa detail internal) |

Koneksi database memakai `connect_timeout` 5 detik dan `pool_pre_ping`, sehingga database mati menghasilkan galat cepat, bukan permintaan yang menggantung.

## 6. Lint dan CI

Lokal (dari `smart-poultry-backend`, venv aktif):
```bash
ruff check .            # lint (aturan konservatif E4/E7/E9/F, konfigurasi di pyproject.toml)
pytest -q
alembic upgrade head && alembic check     # pada database kosong: pastikan model dan migrasi tidak berbeda
```
**Versi dependency dipatok** (`==`) di `requirements.txt` dan `requirements-dev.txt`, sehingga `.venv`, CI, dan image Docker memakai pustaka yang sama.
Tanpa patokan, image dan CI memasang versi terbaru yang belum pernah diuji. Pernah terjadi: FastAPI baru membuat respons 422 untuk body berisi `Infinity` menjadi 500.
Memperbarui: `pip install -U --upgrade-strategy eager -r requirements-dev.txt`, jalankan seluruh test dan `alembic check`, salin versi baru dari `pip list`,
regenerasi `frontend/openapi.json` (`python scripts/export_openapi.py`), lalu buat PR tersendiri.

`ruff format` belum diwajibkan (akan mengubah hampir semua berkas); kode baru sebaiknya mengikuti gaya sekitarnya.

**GitHub Actions** (`.github/workflows/ci.yml`) berjalan pada setiap push dan Pull Request ke `main`: pasang dependency → `ruff check` → `alembic upgrade head`
dari database kosong + satu `head` + `alembic check` → `pytest -q`, dengan service PostgreSQL 16. Melihat hasil: tab **Actions** di GitHub, atau bagian
*Checks* pada halaman Pull Request. Disarankan mengaktifkan *branch protection* pada `main` (Settings → Branches → "Require status checks to pass": job `backend`).
Bila CI merah, jalankan tiga perintah di atas secara lokal dan bandingkan.

> Workflow ini sudah divalidasi sintaksnya dan setiap langkahnya dijalankan lokal, tetapi **belum pernah berjalan di GitHub**: periksa run pertama dan laporkan bila ada penyimpangan.

## 7. Fitur keamanan

- **Secret production**: `ENVIRONMENT=production` + `JWT_SECRET` lemah → aplikasi gagal start dengan pesan jelas (`ValidationError ... JWT_SECRET`).
- **Login**: user `NONAKTIF` ditolak (403, setelah kata sandi benar); 5 percobaan gagal per (email, alamat klien) atau 20 percobaan gagal per alamat klien
  dalam 300 detik → 429 dengan header `Retry-After`; login sukses hanya mereset hitungan per email (hitungan per alamat klien tidak), `/auth/login` dan
  `/auth/swagger-login` berbagi pembatas. Email tak terdaftar tetap menjalankan bcrypt (terhadap hash palsu) agar waktu respons tidak membocorkan email mana yang terdaftar.
  *Batas*: pembatas disimpan di memori per proses (hilang saat restart; bila ada beberapa worker/instance, batas berlaku per proses).
  Di balik reverse proxy, alamat klien adalah alamat proxy kecuali uvicorn dijalankan dengan `UVICORN_ARGS="--proxy-headers --forwarded-allow-ips=<IP proxy>"`
  (jangan memakai `*` bila backend dapat diakses langsung).
- **Token alat**: disimpan sebagai SHA-256; token mentah hanya ditampilkan sekali saat `POST /kandang/{id}/alat` atau `POST /alat/{id}/rotasi-token`. Token yang hilang tidak dapat dipulihkan, hanya dirotasi.
- **Kata sandi**: bcrypt dipakai langsung (tanpa passlib; hash lama tetap cocok). Kata sandi baru 8-72 karakter (maks. 72 byte, batas bcrypt).
- **Token login (JWT, PyJWT, HS256)**: memuat `exp`, `iat`, dan `pv` (HMAC dari hash kata sandi). Mengganti kata sandi membuat **semua token lama tidak berlaku**.
- **Validasi masukan**: semua body request menolak `NaN`/`Infinity`, teks dibatasi panjangnya (nama 100, lokasi 255, catatan/alasan 500, lainnya 1000),
  dan angka diberi rentang (proporsi 0-1, harga/stok/berat ≥ 0, frekuensi makan ≥ 1).
- **Isolasi Pemilik**: siklus hanya dapat memakai jenis ayam milik Pemilik kandangnya.
- **Konkurensi**: pembuatan perintah dan perubahan stok mengunci baris (`SELECT ... FOR UPDATE`) sehingga klik ganda tidak membuat dua perintah aktif
  dan perubahan stok bersamaan tidak saling menimpa.
- **Frontend (Nginx)**: Content-Security-Policy, `X-Frame-Options: DENY`, `X-Content-Type-Options`, `Referrer-Policy`, HSTS ([frontend](frontend.md)).

## 8. Daftar centang production

- [ ] Server memakai `docker-compose.prod.yml` (atau platform setara), **bukan** `docker-compose.yml`.
- [ ] `ENVIRONMENT=production`, `JWT_SECRET` acak ≥ 32 karakter (jangan di-commit; simpan di pengelola rahasia platform).
- [ ] `/docs` dan `/openapi.json` membalas 404 di alamat publik.
- [ ] `DATABASE_URL` ke database terkelola dengan password kuat (bukan `admin` / `popuri123` dari compose lokal); koneksi publik hanya lewat TLS (`?sslmode=require` bila disediakan penyedia).
- [ ] `CORS_ORIGINS` berisi domain frontend sebenarnya saja.
- [ ] Akun admin: `ADMIN_PASSWORD` kuat atau simpan password acak, lalu ganti.
- [ ] HTTPS ditangani platform/reverse proxy; atur `UVICORN_ARGS` bila perlu `--proxy-headers`. Header CSP frontend memuat origin API yang benar (`API_ORIGIN`).
- [ ] Cadangan terjadwal ([bagian 9](#9-cadangan-dan-pemulihan)) dan uji pemulihan sekali.
- [ ] Pantau `GET /health/db`; log dibaca dari `docker logs` / log platform.
- [ ] `branch protection` + CI hijau sebelum merge ke `main`.

## 9. Cadangan dan pemulihan

```bash
# cadangan (jalankan di mesin yang dapat menjangkau database)
pg_dump "postgresql://USER:PASSWORD@HOST:5432/smart_poultry" --no-owner --clean --if-exists > backup.sql
# pemulihan (menimpa isi database tujuan!)
psql "postgresql://USER:PASSWORD@HOST:5432/smart_poultry" -q < backup.sql
```
Untuk database di compose lokal: `docker compose exec -T db pg_dump -U admin -d smart_poultry --no-owner --clean --if-exists > backups/data.sql`
(lihat [setup-backend](setup-backend.md#12-berbagi-data-tanpa-database-bersama)). Jangan commit berkas cadangan.

## 10. Batas yang diketahui

- Pembatas login per proses (lihat bagian 7); belum ada penyimpanan bersama.
- Diuji pada Python 3.12; Python 3.13 belum diuji.
- `WAJIB_GANTI_SANDI` ada di enum tetapi tidak ada alur yang memakainya, sehingga belum ditegakkan.
- JWT memakai `sub=email`; mengubah email Pengguna menginvalidasi tokennya (belum ada endpoint ubah email).
- Belum ada log terstruktur / `request_id`, pemantauan, dan staging online (D-10).
- Image ±630 MB karena scipy/numpy; cukup untuk MVP.
