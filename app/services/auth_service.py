"""회원가입·로그인·로그아웃과 세션 토큰 확인"""
from datetime import timedelta

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError

from app.core import security
from app.core.constants import SESSION_DAYS
from app.models.user import User, UserSession


class DuplicateError(Exception):
    def __init__(self, field: str):
        super().__init__(field)
        self.field = field


class LoginError(Exception):
    pass


def _open_session(db, user):
    """새 세션을 만들고 (토큰 원문, 세션)을 돌려준다. 원문은 여기서만 존재한다."""
    token = security.new_token()
    session = UserSession(user_id=user.id, token_hash=security.token_hash(token),
                          expires_at=func.now() + timedelta(days=SESSION_DAYS))
    db.add(session)
    db.flush()
    db.refresh(session)
    return token, session


def signup(db, email, password, nickname):
    if db.scalar(select(User.id).where(User.email == email)):
        raise DuplicateError('email')
    if db.scalar(select(User.id).where(User.nickname == nickname)):
        raise DuplicateError('nickname')
    user = User(email=email, password_hash=security.hash_password(password), nickname=nickname)
    db.add(user)
    try:
        db.flush()
    except IntegrityError:  # 동시에 같은 이메일·닉네임으로 가입한 경우
        db.rollback()
        raise DuplicateError('email or nickname') from None
    db.refresh(user)
    token, session = _open_session(db, user)
    db.commit()
    return token, session, user


def login(db, email, password):
    user = db.scalar(select(User).where(User.email == email))
    if user is None:
        security.verify_password(password, security.DUMMY_HASH)  # 응답 시간을 맞춘다
        raise LoginError
    if not security.verify_password(password, user.password_hash):
        raise LoginError
    token, session = _open_session(db, user)
    db.commit()
    return token, session, user


def user_for_token(db, token):
    """유효한(로그아웃·만료 전) 세션의 사용자. 없으면 None."""
    return db.scalar(select(User).join(UserSession, UserSession.user_id == User.id).where(
        UserSession.token_hash == security.token_hash(token), UserSession.revoked_at.is_(None),
        UserSession.expires_at > func.now()))


def logout(db, token):
    db.execute(update(UserSession).where(UserSession.token_hash == security.token_hash(token),
                                         UserSession.revoked_at.is_(None)).values(revoked_at=func.now()))
    db.commit()
