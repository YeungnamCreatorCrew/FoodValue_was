"""로그인한 사용자의 찜한 품목·최근 본 품목. 모두 Authorization: Bearer 토큰이 필요하다."""
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Response, status
from sqlalchemy.orm import Session

from app.core.auth import CurrentUser
from app.core.constants import ID_MAX, RECENT_ITEM_LIMIT
from app.core.db import get_db
from app.schemas.price import PriceSummary
from app.services import my_items_service as service

router = APIRouter(prefix='/me', tags=['me'])
Db = Annotated[Session, Depends(get_db)]
ItemId = Annotated[int, Path(ge=1, le=ID_MAX)]
NO_CONTENT = status.HTTP_204_NO_CONTENT


def _listed(fn, *args):
    try:
        fn(*args)
    except service.NotListedError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, '시세 제공 품목을 찾을 수 없습니다') from None
    return Response(status_code=NO_CONTENT)


@router.get('/favorites', response_model=list[PriceSummary])
def favorites(user: CurrentUser, db: Db):
    return service.favorites(db, user.id)


@router.put('/favorites/{item_id}', status_code=NO_CONTENT)
def add_favorite(item_id: ItemId, user: CurrentUser, db: Db):
    """찜하기. 이미 찜했으면 그대로 둔다."""
    return _listed(service.add_favorite, db, user.id, item_id)


@router.delete('/favorites/{item_id}', status_code=NO_CONTENT)
def remove_favorite(item_id: ItemId, user: CurrentUser, db: Db):
    service.remove_favorite(db, user.id, item_id)
    return Response(status_code=NO_CONTENT)


@router.get('/recent', response_model=list[PriceSummary])
def recent(user: CurrentUser, db: Db, limit: int = Query(10, ge=1, le=RECENT_ITEM_LIMIT)):
    return service.recent(db, user.id, limit)


@router.post('/recent/{item_id}', status_code=NO_CONTENT)
def record_view(item_id: ItemId, user: CurrentUser, db: Db):
    """품목 상세를 봤다고 기록한다(웹이 상세 화면에 들어갈 때 부른다)."""
    return _listed(service.record_view, db, user.id, item_id)


@router.delete('/recent', status_code=NO_CONTENT)
def clear_recent(user: CurrentUser, db: Db):
    service.clear_recent(db, user.id)
    return Response(status_code=NO_CONTENT)
