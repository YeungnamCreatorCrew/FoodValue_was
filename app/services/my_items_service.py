"""찜한 품목과 최근 본 품목. 응답은 시세 목록과 같은 PriceSummary 모양이라 웹이 같은 카드로 그릴 수 있다."""
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert

from app.core.constants import RECENT_ITEM_LIMIT
from app.models.item import Item
from app.models.price import RETAIL, PriceSeries
from app.models.user import FavoriteItem, RecentItem
from app.services import price_service


class NotListedError(Exception):
    """시세 목록에 없는 품목(소매 계열이 없거나 숨긴 품목)"""


def _require_listed(db, item_id):
    listed = db.scalar(select(Item.id).join(PriceSeries, PriceSeries.item_id == Item.id).where(
        Item.id == item_id, Item.is_price_listed.is_(True), PriceSeries.market == RETAIL))
    if listed is None:
        raise NotListedError


def favorites(db, user_id):
    ids = db.scalars(select(FavoriteItem.item_id).where(FavoriteItem.user_id == user_id)
                     .order_by(FavoriteItem.created_at.desc(), FavoriteItem.item_id)).all()
    return price_service.summaries(db, ids)


def add_favorite(db, user_id, item_id):
    _require_listed(db, item_id)
    db.execute(insert(FavoriteItem).values(user_id=user_id, item_id=item_id).on_conflict_do_nothing())
    db.commit()


def remove_favorite(db, user_id, item_id):
    db.execute(delete(FavoriteItem).where(FavoriteItem.user_id == user_id, FavoriteItem.item_id == item_id))
    db.commit()


def recent(db, user_id, limit):
    ids = db.scalars(select(RecentItem.item_id).where(RecentItem.user_id == user_id)
                     .order_by(RecentItem.viewed_at.desc(), RecentItem.item_id).limit(limit)).all()
    return price_service.summaries(db, ids)


def record_view(db, user_id, item_id):
    """본 시각을 지금으로 바꾸고, 사용자당 RECENT_ITEM_LIMIT개를 넘는 오래된 기록은 지운다."""
    _require_listed(db, item_id)
    db.execute(insert(RecentItem).values(user_id=user_id, item_id=item_id)
               .on_conflict_do_update(index_elements=[RecentItem.user_id, RecentItem.item_id],
                                      set_={'viewed_at': func.now()}))
    keep = (select(RecentItem.item_id).where(RecentItem.user_id == user_id)
            .order_by(RecentItem.viewed_at.desc(), RecentItem.item_id).limit(RECENT_ITEM_LIMIT))
    db.execute(delete(RecentItem).where(RecentItem.user_id == user_id, RecentItem.item_id.not_in(keep)))
    db.commit()


def clear_recent(db, user_id):
    db.execute(delete(RecentItem).where(RecentItem.user_id == user_id))
    db.commit()
