from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.core.auth import CurrentUser, Token
from app.core.db import get_db
from app.schemas.auth import AuthResponse, LoginRequest, SignupRequest, UserResponse
from app.services import auth_service as service

router = APIRouter(prefix='/auth', tags=['auth'])
Db = Annotated[Session, Depends(get_db)]

DUPLICATE_MESSAGES = {
    'email': '이미 가입한 이메일이에요',
    'nickname': '이미 쓰고 있는 닉네임이에요',
}


def _response(token, session, user):
    return AuthResponse(access_token=token, expires_at=session.expires_at, user=UserResponse.model_validate(user))


@router.post('/signup', response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def signup(body: SignupRequest, db: Db):
    try:
        return _response(*service.signup(db, body.email, body.password, body.nickname))
    except service.DuplicateError as error:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            DUPLICATE_MESSAGES.get(error.field, '이미 쓰고 있는 이메일이나 닉네임이에요')) from None


@router.post('/login', response_model=AuthResponse)
def login(body: LoginRequest, db: Db):
    try:
        return _response(*service.login(db, body.email, body.password))
    except service.LoginError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, '이메일 또는 비밀번호가 맞지 않아요') from None


@router.post('/logout', status_code=status.HTTP_204_NO_CONTENT)
def logout(token: Token, db: Db):
    service.logout(db, token)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get('/me', response_model=UserResponse)
def me(user: CurrentUser):
    return user
