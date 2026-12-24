"""Calls to Clerk's backend API, which owns logins and email addresses."""
import os

import httpx

API = "https://api.clerk.com/v1"


def configured() -> bool:
    return bool(os.getenv("CLERK_SECRET_KEY"))


def _call(method: str, user_id: str) -> httpx.Response:
    return httpx.request(
        method, f"{API}/users/{user_id}", timeout=15,
        headers={"Authorization": f"Bearer {os.environ['CLERK_SECRET_KEY']}"},
    )


def verified_email(user_id: str) -> str | None:
    """The user's main email, if they've proved it's theirs."""
    r = _call("GET", user_id)
    r.raise_for_status()
    user = r.json()
    for e in user.get("email_addresses", []):
        if e["id"] == user.get("primary_email_address_id"):
            if (e.get("verification") or {}).get("status") == "verified":
                return e["email_address"]
    return None


def delete_user(user_id: str):
    r = _call("DELETE", user_id)
    if r.status_code != 404:  # already gone is fine
        r.raise_for_status()
