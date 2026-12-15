import hashlib
import hmac
from datetime import datetime, timedelta, timezone
from typing import Annotated, Optional

import bcrypt
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlmodel import Session, select

from app.config import settings
from app.database import get_session
from app.models.akses import User
from app.models.enums import StatusUser, PeranUser
from app.services.ratelimit import pembatas_login, pembatas_login_ip

ALGORITMA_JWT = "HS256"

# tokenUrl is used exclusively by Swagger UI's 'Authorize' button. 
# We point it to a special swagger-only endpoint so our main /login stays pure JSON.
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/swagger-login")


def _byte_sandi(password: str) -> bytes:
    # bcrypt hanya memakai 72 byte pertama. Dipotong eksplisit agar sama dengan perilaku passlib/bcrypt 4.0
    # (hash lama tetap cocok) dan tidak error pada bcrypt >= 5. Kata sandi baru dibatasi 72 byte di skema.
    return password.encode("utf-8")[:72]


def verify_password(plain_password: str, hashed_password: str) -> bool:
    try:
        return bcrypt.checkpw(_byte_sandi(plain_password), hashed_password.encode("utf-8"))
    except ValueError:  # hash rusak/format tidak dikenal
        return False


def get_password_hash(password: str) -> str:
    return bcrypt.hashpw(_byte_sandi(password), bcrypt.gensalt()).decode("utf-8")


# Dipakai saat email tidak terdaftar agar waktu respons login sama dengan email terdaftar
# (tanpa ini, email tak terdaftar dijawab jauh lebih cepat sehingga daftar email bisa ditebak).
_HASH_PALSU = get_password_hash("hash-palsu-penyama-waktu-login")


def hash_device_token(token: str) -> str:
    """
    SHA-256 (hex) dari token alat. Token alat adalah 256-bit acak (secrets.token_hex(32)), sehingga hash tanpa salt
    cukup; yang disimpan di database hanya hash ini, token mentah hanya ditampilkan sekali saat dibuat/dirotasi.
    """
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def sidik_sandi(user: User) -> str:
    """
    Sidik (HMAC) hash kata sandi user, ditanam di JWT sebagai klaim `pv`. Saat kata sandi diganti, sidik berubah
    sehingga semua token lama otomatis tidak berlaku. HMAC dengan JWT_SECRET agar isi token tidak membocorkan hash.
    """
    return hmac.new(
        settings.jwt_secret.encode("utf-8"), user.kata_sandi_hash.encode("utf-8"), hashlib.sha256
    ).hexdigest()[:32]


def autentikasi_pengguna(session: Session, email: str, kata_sandi: str, klien: str) -> User:
    """
    Verifikasi email+kata sandi untuk login. Percobaan gagal dibatasi per (email, alamat klien) dan per alamat
    klien: 429 + Retry-After bila melewati batas. User NONAKTIF ditolak dengan 403 (setelah kata sandi benar,
    agar status akun tidak bocor ke penebak kata sandi).
    """
    kunci = f"{email.strip().lower()}|{klien}"
    pembatas_login_ip.periksa(klien)  # batas per alamat klien: mencegah mencoba banyak email (password spraying)
    pembatas_login.periksa(kunci)

    user = session.exec(select(User).where(User.email == email)).first()
    sandi_cocok = verify_password(kata_sandi, user.kata_sandi_hash if user else _HASH_PALSU)
    if not user or not sandi_cocok:
        pembatas_login.catat_gagal(kunci)
        pembatas_login_ip.catat_gagal(klien)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Email atau kata sandi salah",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if user.status == StatusUser.NONAKTIF:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User nonaktif")

    pembatas_login.reset(kunci)  # hitungan per IP sengaja tidak direset: login ke akun sendiri tak membuka spraying
    return user

def create_access_token(user: User, expires_delta: Optional[timedelta] = None) -> str:
    sekarang = datetime.now(timezone.utc)
    payload = {
        "sub": user.email,
        "pv": sidik_sandi(user),
        "iat": sekarang,
        "exp": sekarang + (expires_delta or timedelta(minutes=settings.jwt_expire_minutes)),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=ALGORITMA_JWT)


def get_current_user(
    token: Annotated[str, Depends(oauth2_scheme)],
    session: Annotated[Session, Depends(get_session)]
) -> User:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(
            token, settings.jwt_secret, algorithms=[ALGORITMA_JWT], options={"require": ["exp", "sub", "pv"]}
        )
    except jwt.InvalidTokenError:
        raise credentials_exception
    email = payload.get("sub")
    if not isinstance(email, str):
        raise credentials_exception

    user = session.exec(select(User).where(User.email == email)).first()
    if user is None or not hmac.compare_digest(str(payload.get("pv")), sidik_sandi(user)):
        raise credentials_exception  # user hilang, atau kata sandi sudah diganti sejak token dibuat

    if user.status == StatusUser.NONAKTIF:
        raise HTTPException(status_code=403, detail="User nonaktif")

    return user

def get_current_pemilik(
    current_user: Annotated[User, Depends(get_current_user)]
) -> User:
    if current_user.role != PeranUser.PEMILIK:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Endpoint ini hanya dapat diakses oleh PEMILIK",
        )
    return current_user
