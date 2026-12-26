"""Kimlik doğrulama ve aktif kullanıcı oturum uç noktaları."""

from typing import Annotated

from fastapi import APIRouter, Depends

from app.security.auth import AuthenticatedUser, get_current_user

router = APIRouter()

CurrentUserDep = Annotated[AuthenticatedUser, Depends(get_current_user)]


@router.get("/me", response_model=AuthenticatedUser, summary="Aktif kullanıcı bilgisini döndürür")
async def get_me(current_user: CurrentUserDep) -> AuthenticatedUser:
    """Doğrulanmış Supabase JWT üzerinden türetilen kullanıcı kimliğini döndürür."""
    return current_user
