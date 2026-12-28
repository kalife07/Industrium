"""Signs tokens the way Supabase does, with a key made for the test run."""

import time
from uuid import UUID

import jwt
from cryptography.hazmat.primitives.asymmetric import ec

KEY_ID = "test-key"
PRIVATE_KEY = ec.generate_private_key(ec.SECP256R1())


class FakeSigningKeys:
    def get(self, key_id: str) -> jwt.PyJWK | None:
        if key_id != KEY_ID:
            return None
        public = jwt.algorithms.ECAlgorithm(jwt.algorithms.ECAlgorithm.SHA256).to_jwk(
            PRIVATE_KEY.public_key(), as_dict=True
        )
        return jwt.PyJWK({**public, "alg": "ES256", "kid": KEY_ID})


def claims(user_id: UUID | str, issuer: str, **changes: object) -> dict[str, object]:
    return {
        "sub": str(user_id),
        "email": f"{user_id}@example.test",
        "aud": "authenticated",
        "iss": issuer,
        "exp": int(time.time()) + 600,
        **changes,
    }


def sign(content: dict[str, object], key_id: str = KEY_ID) -> str:
    return jwt.encode(content, PRIVATE_KEY, algorithm="ES256", headers={"kid": key_id})
