import os
import time
from collections import Counter

import httpx
import jwt
from psycopg.conninfo import conninfo_to_dict
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

CLERK_JWKS_URL = os.getenv("CLERK_JWKS_URL", "")
ALLOWED_ORIGINS = [o.strip() for o in os.getenv("ALLOWED_ORIGINS", "http://localhost:5173").split(",")]
REQUESTS_PER_MINUTE = 240

# Skips logins when testing on your own computer: everyone is "dev_user".
# Refuses to start against any database that isn't on this computer.
DEV_MODE = os.getenv("DEV_MODE", "").lower() == "true"
if DEV_MODE and conninfo_to_dict(os.getenv("DATABASE_URL", "")).get("host") not in ("127.0.0.1", "localhost"):
    raise RuntimeError("DEV_MODE only works with a database on this computer.")

security = HTTPBearer(auto_error=False)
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
    credentials: HTTPAuthorizationCredentials | None = Depends(security),
) -> str:
    if DEV_MODE:
        return "dev_user"
    if credentials is None:
        raise HTTPException(status_code=401, detail="Not authenticated")
    try:
        user_id = verify(credentials.credentials)
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid or expired token")
    _limit(user_id)
    return user_id
