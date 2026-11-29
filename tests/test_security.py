from app.core import security


def test_password_hash_round_trip():
    stored = security.hash_password('secret123')
    assert stored.startswith('scrypt$')
    assert 'secret123' not in stored
    assert security.verify_password('secret123', stored)
    assert not security.verify_password('secret124', stored)


def test_same_password_gets_different_salt():
    assert security.hash_password('secret123') != security.hash_password('secret123')


def test_verify_rejects_broken_hash():
    assert not security.verify_password('secret123', 'not-a-hash')
    assert not security.verify_password('secret123', 'argon2$1$2$3$4$5')


def test_token_is_random_and_hashed():
    a, b = security.new_token(), security.new_token()
    assert a != b and len(a) >= 40
    assert len(security.token_hash(a)) == 64
    assert security.token_hash(a) == security.token_hash(a)
