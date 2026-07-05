import os
import httpx
import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

CLERK_JWKS_URL = os.getenv("CLERK_JWKS_URL", "")

security = HTTPBearer()
_jwks_cache: dict | None = None


def _get_jwks() -> dict:
    global _jwks_cache
    if _jwks_cache is None:
        if not CLERK_JWKS_URL:
            raise RuntimeError("CLERK_JWKS_URL env var not set")
        resp = httpx.get(CLERK_JWKS_URL, timeout=10)
        resp.raise_for_status()
        _jwks_cache = resp.json()
    return _jwks_cache


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
) -> str:
    token = credentials.credentials
    try:
        jwks = _get_jwks()
        header = jwt.get_unverified_header(token)
        key_data = next(
            (k for k in jwks["keys"] if k.get("kid") == header.get("kid")),
            jwks["keys"][0] if len(jwks["keys"]) == 1 else None,
        )
        if key_data is None:
            raise ValueError("No matching signing key")
        public_key = jwt.algorithms.RSAAlgorithm.from_jwk(key_data)
        payload = jwt.decode(token, public_key, algorithms=["RS256"])
        return payload["sub"]
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid or expired token")
