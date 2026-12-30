from __future__ import annotations

import base64
import datetime
import hashlib
import hmac
import json
import secrets
from typing import Any, Dict, Optional

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.config import OFFICER_AUTH_SECRET
from app.database import get_db
from app.models import Operator


def hash_secret(plain: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", plain.encode("utf-8"), salt, 120000)
    return f"{salt.hex()}:{dk.hex()}"


def verify_secret(plain: str, stored: Optional[str]) -> bool:
    if not stored or ":" not in stored:
        return False
    try:
        salt_hex, hash_hex = stored.split(":", 1)
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(hash_hex)
        actual = hashlib.pbkdf2_hmac("sha256", plain.encode("utf-8"), salt, 120000)
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(raw: str) -> bytes:
    padding = "=" * ((4 - len(raw) % 4) % 4)
    return base64.urlsafe_b64decode(raw + padding)


def create_officer_token(operator: Operator, ttl_hours: int = 12) -> str:
    exp = int((datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=ttl_hours)).timestamp())
    payload = {
        "sub": operator.badge_number,
        "operator_id": operator.id,
        "name": operator.name,
        "role": operator.role,
        "scope": "OFFICER",
        "exp": exp,
    }
    body = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    sig = hmac.new(OFFICER_AUTH_SECRET.encode("utf-8"), body.encode("ascii"), hashlib.sha256).digest()
    return f"{body}.{_b64url_encode(sig)}"


def decode_officer_token(token: str) -> Dict[str, Any]:
    if not token or "." not in token:
        raise HTTPException(status_code=401, detail="Invalid officer authentication token.")
    body, sig_b64 = token.split(".", 1)
    expected_sig = hmac.new(
        OFFICER_AUTH_SECRET.encode("utf-8"), body.encode("ascii"), hashlib.sha256
    ).digest()
    try:
        provided_sig = _b64url_decode(sig_b64)
    except Exception:
        raise HTTPException(status_code=401, detail="Malformed officer token signature.")

    if not hmac.compare_digest(expected_sig, provided_sig):
        raise HTTPException(status_code=401, detail="Officer token signature verification failed.")

    try:
        claims = json.loads(_b64url_decode(body).decode("utf-8"))
    except Exception:
        raise HTTPException(status_code=401, detail="Malformed officer token payload.")

    now_ts = int(datetime.datetime.now(datetime.timezone.utc).timestamp())
    if int(claims.get("exp", 0)) < now_ts:
        raise HTTPException(status_code=401, detail="Officer session expired. Please sign in again.")
    if claims.get("scope") != "OFFICER":
        raise HTTPException(status_code=403, detail="Insufficient role permissions.")
    return claims


def require_officer(request: Request, db: Session = Depends(get_db)) -> Operator:
    auth_hdr = request.headers.get("Authorization", "")
    token = ""
    if auth_hdr.lower().startswith("bearer "):
        token = auth_hdr[7:].strip()
    if not token:
        token = request.headers.get("X-Officer-Token", "").strip()
    if not token:
        raise HTTPException(status_code=401, detail="Officer authentication required.")

    claims = decode_officer_token(token)
    operator = (
        db.query(Operator)
        .filter(Operator.badge_number == claims.get("sub"), Operator.status == "ACTIVE")
        .first()
    )
    if not operator:
        raise HTTPException(status_code=401, detail="Officer account is inactive or not found.")
    return operator
