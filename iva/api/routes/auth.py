from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, EmailStr, Field

from iva.auth.manager import (
    AuthManager,
    User,
    UserCreate,
    UserLogin,
    TokenData,
    get_auth_manager,
)

router = APIRouter()
security = HTTPBearer(auto_error=False)

class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=8)
    name: str = Field(..., min_length=2)
    invite_code: Optional[str] = None

class LoginRequest(BaseModel):
    email: EmailStr
    password: str

class AuthResponse(BaseModel):
    success: bool
    message: str
    token: Optional[str] = None
    user: Optional[dict] = None

class InviteCodeResponse(BaseModel):
    code: str
    expires_in_hours: int = 72

async def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security)
) -> Optional[TokenData]:
    if credentials is None:
        return None
    
    auth = get_auth_manager()
    token_data = auth.verify_token(credentials.credentials)
    return token_data

async def require_auth(
    credentials: HTTPAuthorizationCredentials = Depends(security)
) -> TokenData:
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    auth = get_auth_manager()
    token_data = auth.verify_token(credentials.credentials)
    
    if token_data is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    return token_data

async def require_admin(token_data: TokenData = Depends(require_auth)) -> TokenData:
    if not token_data.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin privileges required"
        )
    return token_data

@router.post("/register", response_model=AuthResponse)
async def register(request: RegisterRequest) -> AuthResponse:
    auth = get_auth_manager()
    
    success, message, user = await auth.register(
        email=request.email,
        password=request.password,
        name=request.name,
        invite_code=request.invite_code
    )
    
    if not success:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=message
        )
    
    _, _, token = await auth.login(request.email, request.password)
    
    return AuthResponse(
        success=True,
        message="Registration successful",
        token=token,
        user={
            "id": user.id,
            "email": user.email,
            "name": user.name,
            "is_admin": user.is_admin
        }
    )

@router.post("/login", response_model=AuthResponse)
async def login(request: LoginRequest) -> AuthResponse:
    auth = get_auth_manager()
    
    success, message, token = await auth.login(
        email=request.email,
        password=request.password
    )
    
    if not success:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=message
        )
    
    token_data = auth.verify_token(token)
    user = await auth.get_user(token_data.user_id)
    
    return AuthResponse(
        success=True,
        message="Login successful",
        token=token,
        user={
            "id": user.id,
            "email": user.email,
            "name": user.name,
            "is_admin": user.is_admin
        }
    )

@router.get("/me")
async def get_current_user_info(token_data: TokenData = Depends(require_auth)) -> dict:
    auth = get_auth_manager()
    user = await auth.get_user(token_data.user_id)
    
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
    
    return {
        "id": user.id,
        "email": user.email,
        "name": user.name,
        "is_admin": user.is_admin,
        "created_at": user.created_at.isoformat(),
        "last_login": user.last_login.isoformat() if user.last_login else None
    }

@router.post("/invite", response_model=InviteCodeResponse)
async def create_invite_code(
    expires_hours: int = 72,
    token_data: TokenData = Depends(require_admin)
) -> InviteCodeResponse:
    auth = get_auth_manager()
    code = await auth.create_invite_code(token_data.user_id, expires_hours)
    
    return InviteCodeResponse(code=code, expires_in_hours=expires_hours)

@router.get("/users")
async def list_users(token_data: TokenData = Depends(require_admin)) -> list[dict]:
    auth = get_auth_manager()
    users = await auth.list_users()
    
    return [
        {
            "id": u.id,
            "email": u.email,
            "name": u.name,
            "is_admin": u.is_admin,
            "is_active": u.is_active,
            "created_at": u.created_at.isoformat(),
            "last_login": u.last_login.isoformat() if u.last_login else None
        }
        for u in users
    ]

@router.post("/logout")
async def logout(token_data: TokenData = Depends(require_auth)) -> dict:
    return {"success": True, "message": "Logged out successfully"}