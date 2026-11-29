"""로그인한 사용자를 꺼내는 FastAPI 의존성. 요청 헤더 Authorization: Bearer {토큰}"""
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.models.user import User
from app.services import auth_service

_bearer = HTTPBearer(auto_error=False)
Credentials = Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)]


def bearer_token(credentials: Credentials) -> str:
    if credentials is None or not credentials.credentials:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, '로그인이 필요해요', headers={'WWW-Authenticate': 'Bearer'})
    return credentials.credentials


def current_user(token: Annotated[str, Depends(bearer_token)], db: Annotated[Session, Depends(get_db)]) -> User:
    user = auth_service.user_for_token(db, token)
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, '로그인이 만료됐어요. 다시 로그인해 주세요',
                            headers={'WWW-Authenticate': 'Bearer'})
    return user


CurrentUser = Annotated[User, Depends(current_user)]
Token = Annotated[str, Depends(bearer_token)]
