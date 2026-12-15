from pydantic import BaseModel, EmailStr, Field

from app.schemas.tipe import KataSandiBaru, Masukan
from app.schemas.user import UserPublic


class LoginRequest(Masukan):
    email: EmailStr
    kata_sandi: str = Field(max_length=256)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str
    user: UserPublic


class GantiKataSandiRequest(Masukan):
    kata_sandi_lama: str = Field(max_length=256)
    kata_sandi_baru: KataSandiBaru

