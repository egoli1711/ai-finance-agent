"""API v1 yönlendiricileri için ortak bağımlılıklar ve hata eşleme yardımcıları."""

from typing import Annotated, NoReturn

from fastapi import Depends, HTTPException, status

from app.repositories.store import (
    FinanceRepository,
    RepositoryConflictError,
    RepositoryValidationError,
    get_repository,
)
from app.security.auth import AuthenticatedUser, get_current_user

CurrentUserDep = Annotated[AuthenticatedUser, Depends(get_current_user)]
RepoDep = Annotated[FinanceRepository, Depends(get_repository)]


def raise_not_found(message: str = "Kayıt bulunamadı.") -> NoReturn:
    """Kaynak bulunamadığında veya başka kullanıcıya ait olduğunda 404 döndürür."""
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=message)


def raise_from_repo_error(exc: RepositoryConflictError | RepositoryValidationError) -> NoReturn:
    """Repository doğrulama/çakışma hatalarını standart HTTP durum kodlarına dönüştürür."""
    if isinstance(exc, RepositoryConflictError):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
