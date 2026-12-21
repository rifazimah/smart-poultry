# Deploy ke Server Podman dengan Caddy yang Sudah Ada

Panduan untuk server yang **tidak memakai Docker** tetapi Podman (mis. Rocky Linux / RHEL 9), dan port 80/443-nya sudah dipegang
**Caddy yang berjalan di container**. Smart Poultry dijalankan sebagai user biasa (Podman *rootless*), terpisah dari container lain,
dan Caddy yang ada cukup ditambahi satu blok situs. Dasar konfigurasinya tetap [`docker-compose.prod.yml`](../../docker-compose.prod.yml);
variabel dan daftar centang production ada di [operasional](operasional.md).

```
Internet ──443──> Caddy (container, milik server) ──> BIND_IP:8080  web (Nginx, frontend)
                                                   └─> BIND_IP:8000  backend (FastAPI) ──> db (Postgres, tanpa port)
```

Contoh di bawah memakai placeholder: `<IP_SERVER>` (IP publik), `<USER>` (akun SSH-mu), `<DOMAIN>` (mis. `smartpoultry.contoh.id`).

## 0. Syarat dan pengecekan awal (di server)

```bash
podman --version                                        # 4.x/5.x
sudo podman ps --format '{{.Names}}  {{.Ports}}'        # cari container Caddy yang memegang 0.0.0.0:80/443
CADDY=<nama-container-caddy>
sudo podman inspect "$CADDY" --format '{{range $n,$v := .NetworkSettings.Networks}}{{$n}} ip={{$v.IPAddress}} gw={{$v.Gateway}}{{"\n"}}{{end}}'
sudo podman inspect "$CADDY" --format '{{range .Mounts}}{{.Source}} -> {{.Destination}}{{"\n"}}{{end}}'
sudo ss -tlnp | grep -E ':(8000|8080)\b'                # harus kosong; bila terpakai, ganti BACKEND_PORT/WEB_PORT
```

- **`gw=`** adalah IP host yang terlihat dari dalam container Caddy (mis. `10.89.0.1`). Nilai ini menjadi **`BIND_IP`**.
  Port backend/web dibuka **hanya** di IP itu: terjangkau oleh Caddy, tidak oleh internet. Jangan pernah mengisi `BIND_IP` dengan IP publik,
  IP privat utama server (pada cloud sering dipetakan langsung ke IP publik), atau `0.0.0.0`.
- **`gw=` kosong?** Hal ini bisa terjadi walaupun jaringannya normal. Baca gateway dari jaringannya langsung (nama jaringan adalah teks sebelum `gw=`):
  ```bash
  sudo podman network inspect <nama-jaringan> --format '{{.NetworkInterface}} {{range .Subnets}}{{.Subnet}} gw={{.Gateway}}{{end}} internal={{.Internal}}'
  ```
  Hasil yang dapat dipakai: mis. `podman1 10.89.0.0/24 gw=10.89.0.1 internal=false`.
- **Mounts** menunjukkan letak Caddyfile di host (mis. `/srv/.../Caddyfile -> /etc/caddy/Caddyfile`). Berkas ini bisa milik root walaupun berada di
  folder home-mu (lihat langkah 5).

**Caddy harus sedang berjalan.** Interface jaringan (mis. `podman1`) beserta IP gateway-nya hanya ada selama minimal satu container di jaringan itu hidup.
Bila Caddy mati, IP itu hilang dari server dan smart-poultry tidak terjangkau. Cek `sudo podman ps -a`; bila Caddy berstatus `Exited`, nyalakan dengan
`sudo podman start "$CADDY"` (lihat log-nya dulu: `sudo podman logs --tail 30 "$CADDY"`).

**Uji jalur Caddy → host** sebelum memasang apa pun. Di satu terminal:
```bash
python3 -m http.server 8000 --bind <BIND_IP>
```
Di terminal lain:
```bash
sudo podman exec "$CADDY" wget -qO- http://<BIND_IP>:8000 | head -3     # harus tampil potongan HTML
```
Terminal pertama mencatat permintaan dari IP container Caddy (mis. `10.89.0.2 - - "GET / HTTP/1.1" 200`). Hentikan dengan Ctrl+C.
`Cannot assign requested address` berarti IP itu tidak ada di server (Caddy mati atau IP salah); *timeout* berarti firewall menghalangi.

**Domain**: arahkan record A domainmu ke `<IP_SERVER>`. Tanpa domain, pakai `smartpoultry.<IP-dengan-tanda-hubung>.sslip.io`
(mis. `smartpoultry.203-0-113-10.sslip.io`), yang otomatis menunjuk ke IP tersebut. Caddy mengambil sertifikat Let's Encrypt untuk keduanya.

## 1. Siapkan Podman rootless (sekali, di server)

```bash
sudo loginctl enable-linger "$USER"                     # container tetap hidup setelah logout SSH
systemctl --user enable --now podman.socket             # API kompatibel Docker untuk docker-compose
systemctl --user enable --now podman-restart.service    # nyalakan container ber-restart `always` setelah reboot

mkdir -p ~/.local/bin
curl -fL -o ~/.local/bin/docker-compose \
  https://github.com/docker/compose/releases/latest/download/docker-compose-linux-x86_64
chmod +x ~/.local/bin/docker-compose
grep -q DOCKER_HOST ~/.bashrc || echo 'export DOCKER_HOST=unix://$XDG_RUNTIME_DIR/podman/podman.sock' >> ~/.bashrc
source ~/.bashrc
echo $DOCKER_HOST                                       # mis. unix:///run/user/1002/podman/podman.sock, TIDAK boleh kosong
docker-compose version && docker-compose ls             # harus jalan tanpa galat koneksi
```
`docker-compose` hanya membaca berkas compose; container tetap dijalankan Podman lewat socket di `DOCKER_HOST`. Bila variabel itu kosong,
`docker-compose` mencari daemon Docker di `/var/run/docker.sock` dan gagal.

Karena smart-poultry bergantung pada Caddy yang sudah ada, pastikan juga keduanya tahan reboot:
```bash
sudo podman update --restart=always "$CADDY"            # Caddy menyala lagi setelah reboot
sudo systemctl enable --now podman-restart.service      # layanan root yang menyalakan container ber-restart `always`
echo 'net.ipv4.ip_nonlocal_bind=1' | sudo tee /etc/sysctl.d/90-nonlocal-bind.conf
sudo sysctl --system | grep nonlocal                    # = 1
```
`ip_nonlocal_bind` mengizinkan container smart-poultry membuka port di `BIND_IP` walaupun interface Caddy belum ada (mis. Caddy menyala
belakangan setelah reboot). Begitu Caddy hidup, jalurnya langsung tersambung tanpa perlu menjalankan ulang smart-poultry.

## 2. Berkas di server

Server hanya butuh dua berkas: compose dan `.env.prod`. Kode sumber tidak perlu, karena image dibangun di laptop (langkah 3).

Dari laptop (folder repo):
```bash
ssh <USER>@<IP_SERVER> 'mkdir -p ~/smart-poultry'
scp docker-compose.prod.yml <USER>@<IP_SERVER>:smart-poultry/
```

Di server, buat `~/smart-poultry/.env.prod`:
```bash
cd ~/smart-poultry
cat > .env.prod <<EOF
POSTGRES_PASSWORD=$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')
JWT_SECRET=$(python3 -c 'import secrets; print(secrets.token_urlsafe(48))')
CORS_ORIGINS=["https://<DOMAIN>"]
VITE_API_BASE_URL=https://<DOMAIN>
BIND_IP=<gw dari langkah 0>
RESTART_POLICY=always
EOF
chmod 600 .env.prod
```
Satu domain melayani frontend dan API (Caddy membagi menurut path), jadi `CORS_ORIGINS` dan `VITE_API_BASE_URL` berisi origin yang sama.
Simpan salinan `.env.prod` di tempat aman: `POSTGRES_PASSWORD` dibutuhkan untuk memulihkan data.

## 3. Build image di laptop lalu kirim

Server dengan RAM tersisa sedikit berisiko gagal saat build frontend, jadi build dilakukan di laptop (Docker, mis. di WSL Ubuntu):
```bash
deploy/kirim-image.sh https://<DOMAIN> <USER>@<IP_SERVER>
```
Skrip membangun `localhost/smart-poultry-backend:prod` dan `localhost/smart-poultry-web:prod`, menyimpannya ke `deploy/*.tar.gz` (tidak di-commit),
mengirimnya lewat `scp`, lalu menjalankan `podman load` di server. Tanpa argumen kedua, skrip hanya membangun dan menyimpan arsip.
`VITE_API_BASE_URL` ditanam saat build: **ganti domain = jalankan skrip ini lagi**.

Build backend memasang scipy/numpy dan bisa lama (puluhan menit) bila unduhan dari PyPI sedang lambat; bila macet, Ctrl+C lalu ulangi.
Bila kode belum berubah sejak build terakhir untuk domain yang sama, build tidak perlu diulang: kirim arsip yang sudah ada.
```bash
scp deploy/smart-poultry-images-prod.tar.gz <USER>@<IP_SERVER>:smart-poultry/
ssh <USER>@<IP_SERVER> 'podman load -i smart-poultry/smart-poultry-images-prod.tar.gz'
```

## 4. Jalankan (di server)

```bash
cd ~/smart-poultry
docker-compose -f docker-compose.prod.yml --env-file .env.prod up -d --no-build
docker-compose -f docker-compose.prod.yml --env-file .env.prod ps      # db, backend, web: running/healthy
curl -s http://<BIND_IP>:8000/health/db                                 # {"status":"ok","database":"ok"}
curl -sI http://<BIND_IP>:8080 | head -1                                 # HTTP/1.1 200 OK
```
Agar perintah lebih pendek: `alias spc='docker-compose -f ~/smart-poultry/docker-compose.prod.yml --env-file ~/smart-poultry/.env.prod'`.

## 5. Tambahkan situs ke Caddy

Pastikan Caddy dapat menjangkau kedua port:
```bash
sudo podman exec "$CADDY" wget -qO- http://<BIND_IP>:8000/health        # {"status":"ok"}
sudo podman exec "$CADDY" wget -qO- http://<BIND_IP>:8080 | head -3      # <!doctype html>...
```
Cadangkan Caddyfile, lalu tambahkan isi [`deploy/Caddyfile.contoh`](../../deploy/Caddyfile.contoh) (sesuaikan domain, IP, port) di akhirnya.
Caddyfile sering milik root walaupun berada di folder home-mu. `sudo cat >> berkas` **tidak** menolong (pengalihan `>>` dijalankan shell-mu
sebelum `sudo`), jadi pakai `sudo tee -a`. Cara ini juga menulis ke berkas yang sama sehingga container langsung melihat perubahannya:
```bash
CADDYFILE=<path Caddyfile di host, dari langkah 0>
sudo cp -p "$CADDYFILE" "$CADDYFILE.bak"
sudo tee -a "$CADDYFILE" > /dev/null <<'EOF'

<DOMAIN> {
    encode gzip
    @backend path /api/* /health /health/*
    handle @backend {
        reverse_proxy <BIND_IP>:8000
    }
    handle {
        reverse_proxy <BIND_IP>:8080
    }
}
EOF
sudo tail -14 "$CADDYFILE"
```
Validasi dulu, dan reload hanya bila hasilnya `Valid configuration` (bila galat: `sudo cp -p "$CADDYFILE.bak" "$CADDYFILE"`):
```bash
sudo podman exec "$CADDY" caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile
sudo podman exec "$CADDY" caddy reload   --config /etc/caddy/Caddyfile --adapter caddyfile
sudo podman logs --since 2m "$CADDY" | grep -i -E 'certificate|error'
```
Sertifikat HTTPS biasanya terbit dalam 10-60 detik (log: `certificate obtained successfully`). Situs lain di Caddy yang sama ikut terdampak
bila berkasnya rusak; `caddy reload` yang gagal tidak mengganti konfigurasi yang sedang berjalan. Bila Caddyfile di-*bind mount* sebagai satu berkas dan editor menulis berkas baru (inode berganti), container masih melihat versi lama:
gunakan `sudo podman restart "$CADDY"`.

## 6. Akun admin dan pemeriksaan akhir

```bash
docker-compose -f docker-compose.prod.yml --env-file .env.prod exec -e ADMIN_PASSWORD='<kata sandi kuat>' backend python seed_admin.py
```
Lalu dari laptop:
- `https://<DOMAIN>` menampilkan halaman login dan login berhasil;
- Swagger dan skema API tidak terbuka. Dari luar, `https://<DOMAIN>/docs` dan `/openapi.json` membalas **200 berisi `index.html` frontend**
  (browser kembali ke beranda): Caddy hanya meneruskan `/api/*` dan `/health*` ke backend, path lain dijawab Nginx dengan aturan SPA.
  Yang penting isinya HTML aplikasi, bukan halaman Swagger atau JSON skema. Backend sendiri harus menolaknya; cek di server:
  `curl -s -o /dev/null -w "%{http_code}\n" http://<BIND_IP>:8000/docs` dan `.../openapi.json` → `404`;
- `curl https://<DOMAIN>/health/db` membalas `ok`;
- simulator dapat memakai alamat publik: `python simulator/run.py --base-url https://<DOMAIN> --device-token <TOKEN>`.

## 7. Memperbarui aplikasi

```bash
# laptop (setelah merge ke main)
deploy/kirim-image.sh https://<DOMAIN> <USER>@<IP_SERVER>
# server
docker-compose -f docker-compose.prod.yml --env-file .env.prod up -d --no-build   # container diganti, migrasi jalan otomatis
podman image prune -f                                                              # buang image lama
```
Bila rilis membawa migrasi database, cadangkan dulu (langkah 8). Kembali ke versi lama: simpan arsip `.tar.gz` sebelumnya, `podman load -i` arsip itu, lalu `up -d --no-build`.

## 8. Cadangan otomatis

```bash
mkdir -p ~/backups
crontab -e
# setiap hari 02.00, simpan 14 hari terakhir
0 2 * * * podman exec smart-poultry-prod-db-1 pg_dump -U smart_poultry -d smart_poultry --no-owner --clean --if-exists | gzip > ~/backups/sp-$(date +\%F).sql.gz && find ~/backups -name 'sp-*.sql.gz' -mtime +14 -delete
```
Salin cadangan ke luar server secara berkala (mis. `scp` ke laptop): server yang rusak ikut membawa cadangannya.
Pemulihan: `gunzip -c sp-YYYY-MM-DD.sql.gz | podman exec -i smart-poultry-prod-db-1 psql -U smart_poultry -d smart_poultry -q`.

## 9. Masalah yang mungkin muncul

| Gejala | Penyebab dan solusi |
|---|---|
| `docker-compose`: *failed to connect to the docker API at unix:///var/run/docker.sock* | `DOCKER_HOST` kosong di sesi ini (`echo $DOCKER_HOST`): tambahkan ke `~/.bashrc` lalu `source ~/.bashrc`. Bila `XDG_RUNTIME_DIR` juga kosong, kamu masuk lewat `su`/`sudo -i`: SSH langsung sebagai user-nya. Cek juga `systemctl --user is-active podman.socket` (langkah 1) |
| *cannot assign requested address* saat menyalakan container atau `http.server` | `BIND_IP` tidak ada di server: Caddy mati (interface jaringannya ikut hilang) atau IP salah. Nyalakan Caddy (langkah 0). Agar container tetap bisa menyala sebelum Caddy hidup: `ip_nonlocal_bind` (langkah 1) |
| `podman exec`: *can only create exec sessions on running containers* | Container Caddy tidak berjalan: `sudo podman ps -a`, `sudo podman logs --tail 30 "$CADDY"`, lalu `sudo podman start "$CADDY"` |
| Menambah ke Caddyfile: *Permission denied* | Berkas milik root: gunakan `sudo tee -a` (langkah 5), bukan `cat >>` atau `sudo cat >>` |
| Setelah reboot container tidak menyala, tanpa galat | smart-poultry: `RESTART_POLICY` bukan `always`, linger belum aktif, atau `podman-restart.service` (user) belum di-enable. Caddy: restart policy-nya bukan `always` atau `podman-restart.service` (root) belum di-enable (langkah 1) |
| Caddy 502 Bad Gateway | Caddy tidak menjangkau `BIND_IP:port`: cek langkah 5 (`wget` dari container Caddy) dan `ps` di langkah 4 |
| Sertifikat gagal terbit | Domain belum mengarah ke `<IP_SERVER>`, atau port 80/443 tertutup di firewall/security group penyedia cloud |
| Login gagal karena CORS, atau CSP memblokir panggilan API | `CORS_ORIGINS` dan origin yang ditanam di image web (`VITE_API_BASE_URL`) harus sama persis dengan alamat di browser, termasuk `https://` |
| Container `backend` terus *restart* | `docker-compose ... logs backend`; biasanya `JWT_SECRET` lemah atau database belum siap |
