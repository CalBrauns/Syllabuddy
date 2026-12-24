import os
import time
from collections import Counter

import httpx
import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

CLERK_JWKS_URL = os.getenv("CLERK_JWKS_URL", "")
ALLOWED_ORIGINS = [o.strip() for o in os.getenv("ALLOWED_ORIGINS", "http://localhost:5173").split(",")]
REQUESTS_PER_MINUTE = 240

security = HTTPBearer()
_keys: dict = {}
_keys_fetched = 0.0


def _signing_key(kid: str):
    """Clerk's public key for a token, fetched again when Clerk rotates its keys."""
    global _keys, _keys_fetched
    if kid not in _keys and time.monotonic() - _keys_fetched > 60 or not _keys:
        if not CLERK_JWKS_URL:
            raise RuntimeError("CLERK_JWKS_URL env var not set")
        resp = httpx.get(CLERK_JWKS_URL, timeout=10)
        resp.raise_for_status()
        _keys = {k["kid"]: jwt.algorithms.RSAAlgorithm.from_jwk(k) for k in resp.json()["keys"]}
        _keys_fetched = time.monotonic()
    return _keys[kid]


def verify(token: str) -> str:
    key = _signing_key(jwt.get_unverified_header(token)["kid"])
    payload = jwt.decode(token, key, algorithms=["RS256"], options={"require": ["exp", "sub"]}, leeway=5)
    # azp is the site the token was made for; refuse ones made for another site
    if payload.get("azp") and payload["azp"] not in ALLOWED_ORIGINS:
        raise ValueError("Token was issued for another site")
    return payload["sub"]


_minute = 0
_hits: Counter = Counter()


def _limit(user_id: str):
    global _minute
    now = int(time.time() // 60)
    if now != _minute:
        _minute = now
        _hits.clear()
    _hits[user_id] += 1
    if _hits[user_id] > REQUESTS_PER_MINUTE:
        raise HTTPException(status_code=429, detail="Too many requests. Wait a minute and try again.")


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
) -> str:
    try:
        user_id = verify(credentials.credentials)
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid or expired token")
    _limit(user_id)
    return user_id
