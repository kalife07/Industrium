import time
from uuid import uuid4

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi import FastAPI
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

from app.core.auth import CurrentIdentity, SigningKeys, get_signing_keys
from tests.tokens import KEY_ID, FakeSigningKeys, claims, sign

ISSUER = "http://supabase.test/auth/v1"
USER = uuid4()
PUBLIC = {"/api/v1/health"}


@pytest.fixture
def identity_client(app: FastAPI, client: TestClient, no_env: None) -> TestClient:
    @app.get("/who")
    async def who(identity: CurrentIdentity) -> str:
        return str(identity.user_id)

    app.dependency_overrides[get_signing_keys] = FakeSigningKeys
    return client


def ask(client: TestClient, token: str) -> int:
    return client.get("/who", headers={"Authorization": f"Bearer {token}"}).status_code


def test_a_valid_token_is_accepted(identity_client: TestClient) -> None:
    assert ask(identity_client, sign(claims(USER, ISSUER))) == 200


@pytest.mark.parametrize(
    "change",
    [
        {"exp": int(time.time()) - 60},
        {"aud": "anon"},
        {"iss": "http://someone-else.test/auth/v1"},
        {"sub": "not-a-uuid"},
        {"sub": None},
    ],
    ids=["expired", "audience", "issuer", "subject", "no subject"],
)
def test_wrong_claims_are_refused(identity_client: TestClient, change: dict[str, object]) -> None:
    content = {key: value for key, value in claims(USER, ISSUER, **change).items() if value}
    assert ask(identity_client, sign(content)) == 401


def test_tokens_from_other_keys_are_refused(identity_client: TestClient) -> None:
    content = claims(USER, ISSUER)
    stranger = ec.generate_private_key(ec.SECP256R1())
    forged = [
        jwt.encode(content, stranger, algorithm="ES256", headers={"kid": KEY_ID}),
        jwt.encode(content, "x" * 32, algorithm="HS256", headers={"kid": KEY_ID}),
        jwt.encode(content, "", algorithm="none", headers={"kid": KEY_ID}),
        sign(content, key_id="unknown"),
        "not-a-token",
    ]
    assert [ask(identity_client, token) for token in forged] == [401] * len(forged)


def test_an_unknown_key_does_not_call_supabase_each_time(monkeypatch: pytest.MonkeyPatch) -> None:
    keys = SigningKeys("http://supabase.test/jwks")
    refreshes: list[bool] = []

    def fake_set(refresh: bool = False) -> jwt.PyJWKSet:
        refreshes.append(refresh)
        key = FakeSigningKeys().get(KEY_ID)
        assert key is not None
        return jwt.PyJWKSet([key._jwk_data])

    monkeypatch.setattr(keys._client, "get_jwk_set", fake_set)
    assert keys.get(KEY_ID) is not None
    for _ in range(5):
        assert keys.get("made-up") is None
    assert refreshes.count(True) == 1


def test_every_endpoint_needs_a_sign_in(app: FastAPI, client: TestClient, no_env: None) -> None:
    """Deny by default: a new endpoint is refused here until it declares who may use it."""
    checked = 0
    for path, methods in app.openapi()["paths"].items():
        for method in methods:
            if path not in PUBLIC:
                response = client.request(method, path)
                assert response.status_code == 401, f"{method} {path}"
                assert response.json()["code"] == "NOT_AUTHENTICATED"
                checked += 1
    assert checked >= 8


def test_no_endpoint_is_hidden_from_the_documentation(app: FastAPI) -> None:
    """The test above reads the documentation, so nothing may be missing from it."""
    hidden = [r.path for r in app.routes if isinstance(r, APIRoute) and not r.include_in_schema]
    assert hidden == []
