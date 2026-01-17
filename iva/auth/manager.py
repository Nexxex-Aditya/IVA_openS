from __future__ import annotations

import logging
import secrets
from datetime import datetime, timedelta
from typing import Optional

import aiosqlite
from passlib.context import CryptContext
from pydantic import BaseModel, EmailStr, Field

from iva.config import get_config

logger = logging.getLogger(__name__)

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

JWT_SECRET_KEY = secrets.token_urlsafe(32)
JWT_ALGORITHM = "HS256"
JWT_EXPIRY_HOURS = 24 * 7

class UserCreate(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=8)
    name: str = Field(..., min_length=2)

class UserLogin(BaseModel):
    email: EmailStr
    password: str

class User(BaseModel):
    id: int
    email: str
    name: str
    is_admin: bool = False
    is_active: bool = True
    created_at: datetime
    last_login: Optional[datetime] = None

class TokenData(BaseModel):
    user_id: int
    email: str
    is_admin: bool = False
    exp: datetime

class AuthManager:
    
    def __init__(self, db_path: Optional[str] = None):
        config = get_config()
        self.db_path = db_path or config.memory.db_path
        self._initialized = False
    
    async def _ensure_initialized(self):
        if self._initialized:
            return
        
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    email TEXT UNIQUE NOT NULL,
                    password_hash TEXT NOT NULL,
                    name TEXT NOT NULL,
                    is_admin INTEGER DEFAULT 0,
                    is_active INTEGER DEFAULT 1,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    last_login TIMESTAMP,
                    invite_code TEXT,
                    invited_by INTEGER
                )
                CREATE TABLE IF NOT EXISTS invite_codes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    code TEXT UNIQUE NOT NULL,
                    created_by INTEGER NOT NULL,
                    used_by INTEGER,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    used_at TIMESTAMP,
                    expires_at TIMESTAMP,
                    FOREIGN KEY (created_by) REFERENCES users(id),
                    FOREIGN KEY (used_by) REFERENCES users(id)
                )
                CREATE TABLE IF NOT EXISTS sessions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    token_hash TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    expires_at TIMESTAMP NOT NULL,
                    is_valid INTEGER DEFAULT 1,
                    FOREIGN KEY (user_id) REFERENCES users(id)
                )
                    INSERT INTO users (email, password_hash, name, is_admin)
                    VALUES (?, ?, ?, 1)
        return pwd_context.hash(password)
    
    def verify_password(self, password: str, password_hash: str) -> bool:
        return pwd_context.verify(password, password_hash)
    
    def create_token(self, user: User) -> str:
        import jwt
        
        payload = {
            "user_id": user.id,
            "email": user.email,
            "is_admin": user.is_admin,
            "exp": datetime.utcnow() + timedelta(hours=JWT_EXPIRY_HOURS)
        }
        
        return jwt.encode(payload, JWT_SECRET_KEY, algorithm=JWT_ALGORITHM)
    
    def verify_token(self, token: str) -> Optional[TokenData]:
        import jwt
        
        try:
            payload = jwt.decode(token, JWT_SECRET_KEY, algorithms=[JWT_ALGORITHM])
            return TokenData(
                user_id=payload["user_id"],
                email=payload["email"],
                is_admin=payload.get("is_admin", False),
                exp=datetime.fromtimestamp(payload["exp"])
            )
        except jwt.ExpiredSignatureError:
            logger.warning("Token expired")
            return None
        except jwt.InvalidTokenError as e:
            logger.warning(f"Invalid token: {e}")
            return None
    
    async def register(
        self,
        email: str,
        password: str,
        name: str,
        invite_code: Optional[str] = None
    ) -> tuple[bool, str, Optional[User]]:
        await self._ensure_initialized()
        
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                "SELECT id FROM users WHERE email = ?", (email,)
            )
            if await cursor.fetchone():
                return False, "Email already registered", None
            
            cursor = await db.execute("SELECT COUNT(*) FROM users")
            user_count = (await cursor.fetchone())[0]
            
            if user_count > 0 and invite_code:
                cursor = await db.execute("""
                    SELECT id, expires_at, used_by FROM invite_codes
                    WHERE code = ?
                INSERT INTO users (email, password_hash, name, invite_code)
                VALUES (?, ?, ?, ?)
                    UPDATE invite_codes 
                    SET used_by = ?, used_at = CURRENT_TIMESTAMP
                    WHERE code = ?
        Authenticate a user.
        
        Returns (success, message, token).
                SELECT * FROM users WHERE email = ?
                UPDATE users SET last_login = CURRENT_TIMESTAMP
                WHERE id = ?
        await self._ensure_initialized()
        
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(
                "SELECT * FROM users WHERE id = ?", (user_id,)
            )
            row = await cursor.fetchone()
            
            if not row:
                return None
            
            return User(
                id=row["id"],
                email=row["email"],
                name=row["name"],
                is_admin=bool(row["is_admin"]),
                is_active=bool(row["is_active"]),
                created_at=datetime.fromisoformat(row["created_at"]),
                last_login=datetime.fromisoformat(row["last_login"]) if row["last_login"] else None
            )
    
    async def create_invite_code(self, admin_id: int, expires_hours: int = 72) -> str:
        await self._ensure_initialized()
        
        code = secrets.token_urlsafe(16)
        expires_at = datetime.utcnow() + timedelta(hours=expires_hours)
        
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                INSERT INTO invite_codes (code, created_by, expires_at)
                VALUES (?, ?, ?)
        await self._ensure_initialized()
        
        users = []
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute("SELECT * FROM users ORDER BY created_at DESC")
            
            async for row in cursor:
                users.append(User(
                    id=row["id"],
                    email=row["email"],
                    name=row["name"],
                    is_admin=bool(row["is_admin"]),
                    is_active=bool(row["is_active"]),
                    created_at=datetime.fromisoformat(row["created_at"]),
                    last_login=datetime.fromisoformat(row["last_login"]) if row["last_login"] else None
                ))
        
        return users

_auth_manager: Optional[AuthManager] = None

def get_auth_manager() -> AuthManager:
    global _auth_manager
    if _auth_manager is None:
        _auth_manager = AuthManager()
    return _auth_manager