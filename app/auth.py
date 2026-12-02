"""Argon2 password hashing, DB-backed sessions, CSRF validation, and role guards."""
import hashlib
import os
import secrets
from fastapi import Depends, HTTPException, Request
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from app import db

ph = PasswordHasher()
COOKIE_NAME = "portal_session"


def hash_password(password: str) -> str:
    """Hash a plaintext password with Argon2."""
    return ph.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    """Verify a plaintext password against an Argon2 hash."""
    try:
        return ph.verify(password_hash, password)
    except VerifyMismatchError:
        return False


def digest(token: str) -> str:
    """Return the SHA-256 hex digest of a session token."""
    return hashlib.sha256(token.encode()).hexdigest()


async def seed_god_account():
    """Create initial God Mode account from env vars if none exists."""
    username = os.getenv("GOD_USERNAME", "god")
    password = os.getenv("GOD_PASSWORD", "change-me-now")
    async with db.transaction() as cur:
        await cur.execute("SELECT account_id FROM accounts WHERE role='god' LIMIT 1")
        if not await cur.fetchone():
            await cur.execute(
                "INSERT INTO accounts (role, username, password_hash) VALUES ('god', %s, %s)",
                (username, hash_password(password)),
            )


async def seed_default_student_accounts():
    """Provision a default login for any student without an account if DEFAULT_STUDENT_PASSWORD is set."""
    default_password = os.getenv("DEFAULT_STUDENT_PASSWORD", "").strip()
    if not default_password:
        return
    async with db.transaction() as cur:
        await cur.execute(
            """
            SELECT s.student_id
            FROM students s
            LEFT JOIN accounts a ON a.student_id = s.student_id AND a.role = 'student'
            WHERE a.account_id IS NULL
            """
        )
        missing = await cur.fetchall()
        if not missing:
            return
        pw_hash = hash_password(default_password)
        await cur.executemany(
            "INSERT IGNORE INTO accounts (role, student_id, password_hash) VALUES ('student', %s, %s)",
            [(row["student_id"], pw_hash) for row in missing],
        )


async def get_current_user(request: Request) -> dict | None:
    """Load the active authenticated user from the session cookie."""
    token = request.cookies.get(COOKIE_NAME)
    if not token:
        return None
    async with db.transaction() as cur:
        await cur.execute(
            """
            SELECT a.account_id, a.role, a.student_id, a.username, w.csrf_token
            FROM web_sessions w
            JOIN accounts a ON a.account_id = w.account_id
            WHERE w.token_hash = %s AND w.expires_at > UTC_TIMESTAMP() AND a.is_active = TRUE
            """,
            (digest(token),),
        )
        return await cur.fetchone()


def require_role(*allowed_roles: str):
    """FastAPI dependency enforcing authentication and role membership."""
    async def dependency(user: dict | None = Depends(get_current_user)):
        if not user:
            raise HTTPException(status_code=303, headers={"Location": "/login"})
        if user["role"] not in allowed_roles:
            raise HTTPException(status_code=403, detail="Insufficient permissions.")
        return user
    return dependency


def verify_csrf(user: dict, token: str):
    """Verify a submitted CSRF token against the session's stored token."""
    if not token or not secrets.compare_digest(user["csrf_token"], token):
        raise HTTPException(status_code=403, detail="Invalid CSRF token.")
