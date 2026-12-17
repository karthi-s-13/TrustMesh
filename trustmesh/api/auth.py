"""Developer auth + API key management."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field

from trustmesh.auth.store import get_auth_store

router = APIRouter(prefix="/v1", tags=["auth"])


class RegisterBody(BaseModel):
    email: str
    password: str = Field(min_length=8)


class LoginBody(BaseModel):
    email: str
    password: str


class CreateKeyBody(BaseModel):
    label: str = "Default"


def _bearer_user(authorization: Optional[str]):
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="unauthorized")
    token = authorization[7:].strip()
    store = get_auth_store()
    user = store.user_from_session(token)
    if user is None:
        raise HTTPException(status_code=401, detail="unauthorized")
    return user


@router.post("/auth/register")
async def register(body: RegisterBody) -> Dict[str, Any]:
    store = get_auth_store()
    try:
        user = store.register(body.email, body.password)
        _, token = store.login(body.email, body.password)
    except ValueError as exc:
        code = str(exc)
        if code == "email_taken":
            raise HTTPException(status_code=409, detail="email_taken") from exc
        raise HTTPException(status_code=400, detail=code) from exc
    return {"user_id": user.id, "email": user.email, "token": token}


@router.post("/auth/login")
async def login(body: LoginBody) -> Dict[str, Any]:
    store = get_auth_store()
    try:
        user, token = store.login(body.email, body.password)
    except ValueError as exc:
        raise HTTPException(status_code=401, detail="invalid_login") from exc
    return {"user_id": user.id, "email": user.email, "token": token}


@router.get("/keys")
async def list_keys(authorization: Optional[str] = Header(default=None)) -> Dict[str, List[Dict[str, Any]]]:
    user = _bearer_user(authorization)
    rows = get_auth_store().list_api_keys(user.id)
    return {
        "keys": [
            {
                "id": k.id,
                "label": k.label,
                "prefix": k.prefix,
                "hint": k.hint,
                "created_at": k.created_at,
                "revoked": k.revoked,
            }
            for k in rows
        ]
    }


@router.post("/keys")
async def create_key(
    body: CreateKeyBody,
    authorization: Optional[str] = Header(default=None),
) -> Dict[str, Any]:
    user = _bearer_user(authorization)
    rec, raw = get_auth_store().create_api_key(user.id, body.label)
    return {
        "id": rec.id,
        "label": rec.label,
        "prefix": rec.prefix,
        "hint": rec.hint,
        "created_at": rec.created_at,
        "key": raw,
    }


@router.delete("/keys/{key_id}")
async def revoke_key(
    key_id: str,
    authorization: Optional[str] = Header(default=None),
) -> Dict[str, Any]:
    user = _bearer_user(authorization)
    rec = get_auth_store().revoke_api_key(user.id, key_id)
    if rec is None:
        raise HTTPException(status_code=404, detail="key_not_found")
    return {"id": rec.id, "revoked": True}
