import re
from datetime import datetime

from pydantic import Field, field_validator

from app.core.constants import (NICKNAME_MAX_LENGTH, NICKNAME_MIN_LENGTH, PASSWORD_MAX_LENGTH,
    PASSWORD_MIN_LENGTH)
from app.schemas.common import CamelModel

# 형식만 가볍게 본다(실제 메일 발송 확인은 하지 않는다). email-validator 패키지를 더하지 않기 위해 정규식으로 둔다.
EMAIL_PATTERN = re.compile(r'^[^@\s]+@[^@\s]+\.[^@\s]+$')


def _email(value: str) -> str:
    value = value.strip().lower()
    if not EMAIL_PATTERN.match(value):
        raise ValueError('이메일 형식이 올바르지 않아요')
    return value


class SignupRequest(CamelModel):
    email: str = Field(max_length=255)
    password: str = Field(min_length=PASSWORD_MIN_LENGTH, max_length=PASSWORD_MAX_LENGTH)
    nickname: str = Field(max_length=NICKNAME_MAX_LENGTH + 10)

    @field_validator('email')
    @classmethod
    def check_email(cls, value: str) -> str:
        return _email(value)

    @field_validator('password')
    @classmethod
    def check_password(cls, value: str) -> str:
        if not (re.search(r'[A-Za-z]', value) and re.search(r'\d', value)):
            raise ValueError('비밀번호는 영문과 숫자를 함께 넣어 주세요')
        return value

    @field_validator('nickname')
    @classmethod
    def check_nickname(cls, value: str) -> str:
        value = value.strip()
        if not NICKNAME_MIN_LENGTH <= len(value) <= NICKNAME_MAX_LENGTH:
            raise ValueError(f'닉네임은 {NICKNAME_MIN_LENGTH}~{NICKNAME_MAX_LENGTH}자로 정해 주세요')
        return value


class LoginRequest(CamelModel):
    email: str = Field(max_length=255)
    password: str = Field(max_length=PASSWORD_MAX_LENGTH)

    @field_validator('email')
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.strip().lower()


class UserResponse(CamelModel):
    id: int
    email: str
    nickname: str
    created_at: datetime


class AuthResponse(CamelModel):
    access_token: str
    token_type: str = 'Bearer'
    expires_at: datetime
    user: UserResponse
