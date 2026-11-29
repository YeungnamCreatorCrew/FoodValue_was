import os
import uuid

import pytest
from sqlalchemy import text

from app.core.constants import RECENT_ITEM_LIMIT
from tests.price_postgres_fixture import local

pytestmark = pytest.mark.skipif(os.getenv('FOODVALUE_TEST_POSTGRES') != '1', reason='로컬 PostgreSQL 명시 실행 필요')
ROOT = '/api/v1'


@pytest.fixture
def listed(local):
    """시세 목록에 나오는 테스트 품목(소매 계열만 있고 가격은 없음)과 정리."""
    client, engine, item_id = local
    tag = uuid.uuid4().hex[:8]
    with engine.begin() as conn:
        series_id = conn.scalar(text("INSERT INTO price_series(item_id,market,item_code,kind_code,rank_code,unit_quantity,unit) "
                                     "VALUES(:id,'RETAIL',:code,'99','99',1,'kg') RETURNING id"),
                                {'id': item_id, 'code': f'{item_id % 1000:03d}'})
    try:
        yield client, engine, item_id, tag
    finally:
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM users WHERE email LIKE :p"), {'p': f'%{tag}@test.local'})
            conn.execute(text('DELETE FROM price_series WHERE id=:id'), {'id': series_id})


def signup(client, tag, name='a', password='secret123'):
    return client.post(f'{ROOT}/auth/signup', json={'email': f'{name}{tag}@test.local', 'password': password,
                                                    'nickname': f'{name}{tag}'})


def auth(token):
    return {'Authorization': f'Bearer {token}'}


def test_signup_login_me_logout(listed):
    client, engine, _, tag = listed
    created = signup(client, tag)
    assert created.status_code == 201
    body = created.json()
    assert body['tokenType'] == 'Bearer' and body['user']['email'] == f'a{tag}@test.local'
    with engine.connect() as conn:
        stored = conn.scalar(text('SELECT password_hash FROM users WHERE email=:e'), {'e': f'a{tag}@test.local'})
        token_rows = conn.scalar(text('SELECT count(*) FROM user_session WHERE token_hash=:t'), {'t': body['accessToken']})
    assert stored.startswith('scrypt$') and token_rows == 0  # 비밀번호·토큰 원문은 DB에 없다

    assert signup(client, tag).status_code == 409  # 같은 이메일
    login = client.post(f'{ROOT}/auth/login', json={'email': f'  A{tag}@TEST.local ', 'password': 'secret123'})
    assert login.status_code == 200
    token = login.json()['accessToken']
    assert client.get(f'{ROOT}/auth/me', headers=auth(token)).json()['nickname'] == f'a{tag}'

    assert client.post(f'{ROOT}/auth/logout', headers=auth(token)).status_code == 204
    assert client.get(f'{ROOT}/auth/me', headers=auth(token)).status_code == 401
    # 다른 세션(가입 때 받은 토큰)은 그대로 유효하다
    assert client.get(f'{ROOT}/auth/me', headers=auth(body['accessToken'])).status_code == 200


def test_login_failures_and_validation(listed):
    client, _, _, tag = listed
    signup(client, tag)
    wrong = client.post(f'{ROOT}/auth/login', json={'email': f'a{tag}@test.local', 'password': 'nope12345'})
    unknown = client.post(f'{ROOT}/auth/login', json={'email': f'x{tag}@test.local', 'password': 'nope12345'})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json()['detail'] == unknown.json()['detail']  # 가입 여부를 알려주지 않는다
    assert signup(client, tag, name='b', password='short1').status_code == 400
    assert signup(client, tag, name='c', password='onlyletters').status_code == 400
    assert client.get(f'{ROOT}/auth/me').status_code == 401
    assert client.get(f'{ROOT}/auth/me', headers=auth('made-up')).status_code == 401


def test_expired_session_is_rejected(listed):
    client, engine, _, tag = listed
    token = signup(client, tag).json()['accessToken']
    with engine.begin() as conn:
        conn.execute(text("UPDATE user_session SET expires_at=now()-interval '1 minute' "
                          "WHERE user_id=(SELECT id FROM users WHERE email=:e)"), {'e': f'a{tag}@test.local'})
    assert client.get(f'{ROOT}/auth/me', headers=auth(token)).status_code == 401


def test_favorites(listed):
    client, _, item_id, tag = listed
    token = signup(client, tag).json()['accessToken']
    assert client.get(f'{ROOT}/me/favorites').status_code == 401
    assert client.put(f'{ROOT}/me/favorites/{item_id}', headers=auth(token)).status_code == 204
    assert client.put(f'{ROOT}/me/favorites/{item_id}', headers=auth(token)).status_code == 204  # 두 번 눌러도 하나
    rows = client.get(f'{ROOT}/me/favorites', headers=auth(token)).json()
    assert [row['id'] for row in rows] == [item_id] and rows[0]['status'] == 'NO_DATA'
    assert client.put(f'{ROOT}/me/favorites/999999999', headers=auth(token)).status_code == 404

    other = signup(client, tag, name='b').json()['accessToken']
    assert client.get(f'{ROOT}/me/favorites', headers=auth(other)).json() == []  # 사람마다 따로

    assert client.delete(f'{ROOT}/me/favorites/{item_id}', headers=auth(token)).status_code == 204
    assert client.get(f'{ROOT}/me/favorites', headers=auth(token)).json() == []


def test_recent_keeps_latest_and_limit(listed):
    client, engine, item_id, tag = listed
    token = signup(client, tag).json()['accessToken']
    assert client.post(f'{ROOT}/me/recent/{item_id}', headers=auth(token)).status_code == 204
    assert client.post(f'{ROOT}/me/recent/{item_id}', headers=auth(token)).status_code == 204
    assert [row['id'] for row in client.get(f'{ROOT}/me/recent', headers=auth(token)).json()] == [item_id]

    # 한도를 넘는 오래된 기록은 지워진다
    with engine.begin() as conn:
        user_id = conn.scalar(text('SELECT id FROM users WHERE email=:e'), {'e': f'a{tag}@test.local'})
        others = [conn.scalar(text("INSERT INTO item(name,category,default_unit,default_storage,food_type) "
                                   "VALUES(:n,'ETC','kg','FRIDGE','RAW') RETURNING id"), {'n': f'recent-{tag}-{i}'})
                  for i in range(RECENT_ITEM_LIMIT + 3)]
        conn.execute(text("INSERT INTO user_recent_item(user_id,item_id,viewed_at) VALUES(:u,:i,now()-interval '1 day')"),
                     [{'u': user_id, 'i': other} for other in others])
    try:
        client.post(f'{ROOT}/me/recent/{item_id}', headers=auth(token))
        with engine.connect() as conn:
            kept = conn.scalars(text('SELECT item_id FROM user_recent_item WHERE user_id=:u'), {'u': user_id}).all()
        assert len(kept) == RECENT_ITEM_LIMIT and item_id in kept  # 방금 본 품목은 남고 오래된 것부터 지워진다
    finally:
        with engine.begin() as conn:
            conn.execute(text('DELETE FROM item WHERE name LIKE :p'), {'p': f'recent-{tag}-%'})

    assert client.delete(f'{ROOT}/me/recent', headers=auth(token)).status_code == 204
    assert client.get(f'{ROOT}/me/recent', headers=auth(token)).json() == []
