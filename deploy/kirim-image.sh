#!/usr/bin/env bash
# Build image backend + web di komputer ini, lalu (opsional) kirim dan muat ke server lewat SSH.
# Dipakai bila server ber-RAM kecil sehingga build frontend (Vite) di sana berisiko gagal.
# Panduan: docs/panduan/deploy-podman.md
#
#   deploy/kirim-image.sh <VITE_API_BASE_URL> [user@server] [folder-di-server]
#
# Contoh:
#   deploy/kirim-image.sh https://smartpoultry.contoh.id                       # hanya build + simpan berkas .tar.gz
#   deploy/kirim-image.sh https://smartpoultry.contoh.id rifa@203.0.113.10     # build, kirim, dan `podman load` di server
#
# Variabel: IMAGE_TAG (default prod, harus sama dengan IMAGE_TAG di .env.prod server), DOCKER (default docker).
set -euo pipefail

if [ $# -lt 1 ]; then
    sed -n '2,13p' "$0"
    exit 2
fi

API_URL="${1%/}"
TARGET="${2:-}"
REMOTE_DIR="${3:-smart-poultry}"
TAG="${IMAGE_TAG:-prod}"
DOCKER="${DOCKER:-docker}"

case "$API_URL" in
    https://*) ;;
    http://*) echo "Peringatan: VITE_API_BASE_URL tanpa HTTPS; login akan terkirim tanpa enkripsi." >&2 ;;
    *) echo "VITE_API_BASE_URL harus berupa origin, mis. https://smartpoultry.contoh.id" >&2; exit 2 ;;
esac
case "$API_URL" in
    */api/v1*) echo "VITE_API_BASE_URL cukup origin saja, tanpa /api/v1" >&2; exit 2 ;;
esac

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
BACKEND_IMG="localhost/smart-poultry-backend:$TAG"
WEB_IMG="localhost/smart-poultry-web:$TAG"
OUT="$ROOT/deploy/smart-poultry-images-$TAG.tar.gz"

echo "==> build $BACKEND_IMG"
"$DOCKER" build --platform linux/amd64 -t "$BACKEND_IMG" "$ROOT/smart-poultry-backend"
echo "==> build $WEB_IMG (VITE_API_BASE_URL=$API_URL)"
"$DOCKER" build --platform linux/amd64 --build-arg "VITE_API_BASE_URL=$API_URL" -t "$WEB_IMG" "$ROOT/frontend"

echo "==> simpan ke $OUT"
"$DOCKER" save "$BACKEND_IMG" "$WEB_IMG" | gzip -1 > "$OUT"
ls -lh "$OUT"

if [ -z "$TARGET" ]; then
    echo "Selesai. Kirim manual: scp \"$OUT\" <user@server>:$REMOTE_DIR/ lalu di server: podman load -i $REMOTE_DIR/$(basename "$OUT")"
    exit 0
fi

echo "==> kirim ke $TARGET:$REMOTE_DIR/"
# shellcheck disable=SC2029  # sengaja diekspansi di sisi lokal
ssh "$TARGET" "mkdir -p '$REMOTE_DIR'"
scp "$OUT" "$TARGET:$REMOTE_DIR/"
echo "==> podman load di server"
# shellcheck disable=SC2029
ssh "$TARGET" "podman load -i '$REMOTE_DIR/$(basename "$OUT")'"
echo "Selesai. Di server jalankan: cd $REMOTE_DIR && docker-compose -f docker-compose.prod.yml --env-file .env.prod up -d --no-build"
