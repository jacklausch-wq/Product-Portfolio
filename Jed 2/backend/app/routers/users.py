from __future__ import annotations

from typing import List

from fastapi import APIRouter, Depends, HTTPException

from ..auth import current_user, hash_password, require_admin, verify_password
from ..db import pool
from ..models import PasswordChange, UserCreate, UserOut, UserPassword

# Admin-managed accounts. Everything here requires an admin (you, from the desktop
# dashboard) except /auth/me, which just reports who the caller is.
router = APIRouter(prefix="/api/v1", tags=["users"])


@router.get("/auth/me", response_model=UserOut)
async def whoami(user: dict = Depends(current_user)):
    """Cheap credential check used by the desktop login screen."""
    return {"username": user["username"], "is_admin": user["is_admin"]}


@router.post("/auth/password", status_code=204)
async def change_own_password(body: PasswordChange, user: dict = Depends(current_user)):
    """Any signed-in user changes their OWN password (needs the current one)."""
    row = await pool().fetchrow(
        "SELECT password_hash FROM users WHERE username = $1", user["username"]
    )
    if not row or not verify_password(body.current_password, row["password_hash"]):
        raise HTTPException(status_code=403, detail="Current password is incorrect")
    await pool().execute(
        "UPDATE users SET password_hash = $2 WHERE username = $1",
        user["username"],
        hash_password(body.new_password),
    )


@router.get("/users", response_model=List[UserOut], dependencies=[Depends(require_admin)])
async def list_users():
    rows = await pool().fetch(
        "SELECT username, is_admin, created_at FROM users ORDER BY created_at"
    )
    return [dict(r) for r in rows]


@router.post("/users", response_model=UserOut, dependencies=[Depends(require_admin)])
async def create_user(body: UserCreate):
    exists = await pool().fetchval("SELECT 1 FROM users WHERE username = $1", body.username)
    if exists:
        raise HTTPException(status_code=409, detail="Username already exists")
    row = await pool().fetchrow(
        """
        INSERT INTO users (username, password_hash, is_admin)
        VALUES ($1, $2, $3)
        RETURNING username, is_admin, created_at
        """,
        body.username,
        hash_password(body.password),
        body.is_admin,
    )
    return dict(row)


@router.post(
    "/users/{username}/password",
    response_model=UserOut,
    dependencies=[Depends(require_admin)],
)
async def reset_password(username: str, body: UserPassword):
    row = await pool().fetchrow(
        "UPDATE users SET password_hash = $2 WHERE username = $1 "
        "RETURNING username, is_admin, created_at",
        username,
        hash_password(body.password),
    )
    if not row:
        raise HTTPException(status_code=404, detail="No such user")
    return dict(row)


@router.delete("/users/{username}", status_code=204)
async def delete_user(username: str, admin: dict = Depends(require_admin)):
    if username == admin["username"]:
        raise HTTPException(status_code=400, detail="You cannot delete your own account")
    # Never let the last admin be removed, or the dashboard locks everyone out.
    target = await pool().fetchrow("SELECT is_admin FROM users WHERE username = $1", username)
    if target is None:
        raise HTTPException(status_code=404, detail="No such user")
    if target["is_admin"]:
        admin_count = await pool().fetchval("SELECT count(*) FROM users WHERE is_admin")
        if admin_count <= 1:
            raise HTTPException(status_code=400, detail="Cannot delete the last admin")
    await pool().execute("DELETE FROM users WHERE username = $1", username)
