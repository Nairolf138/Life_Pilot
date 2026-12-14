"""Services d'authentification pour l'API Life Pilot."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
from enum import StrEnum
from hmac import digest
from typing import Annotated, Literal
from uuid import UUID

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.logging import get_correlation_id
from app.core.security import ALGORITHM, create_access_token, verify_password
from app.db.session import get_db_session
from app.services.audit_log_service import (
    AuditAction,
    AuditActor,
    AuditLogEntry,
    AuditLogService,
    AuditResult,
)

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")
ATTEMPTS_PER_MINUTE = {"login": 10, "refresh": 60}


class TokenType(StrEnum):
    """Types de jetons émis par le service d'authentification."""

    ACCESS = "access"
    REFRESH = "refresh"


@dataclass(frozen=True, slots=True)
class AuthenticatedUser:
    """Utilisateur authentifié exposé aux routes privées."""

    id: UUID
    email: str
    display_name: str | None
    locale: str
    timezone: str
    currency_default: str
    mfa_enabled: bool
    passkey_enabled: bool


@dataclass(frozen=True, slots=True)
class TokenPair:
    """Paire de jetons retournée au client."""

    access_token: str
    refresh_token: str
    token_type: str
    expires_in: int


class AuthService:
    """Authentifie les utilisateurs et émet des JWT à durée limitée."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def reserve_auth_attempt(
        self, route: Literal["login", "refresh"], client_host: str | None
    ) -> None:
        """Compte une tentative avant la vérification des identifiants."""

        client_key = digest(
            get_settings().require_jwt_key(),
            f"auth-rate-limit:{client_host or ''}".encode(),
            "sha256",
        )
        bucket = {"route": route, "client_key": client_key}
        await self._session.execute(
            text("DELETE FROM auth_rate_limits WHERE expires_at <= statement_timestamp()")
        )
        allowed = await self._session.scalar(
            text(
                """
                INSERT INTO auth_rate_limits (route, client_key, attempts, expires_at)
                VALUES (:route, :client_key, 1, statement_timestamp() + INTERVAL '1 minute')
                ON CONFLICT (route, client_key) DO UPDATE
                SET attempts = CASE WHEN auth_rate_limits.expires_at <= statement_timestamp()
                                    THEN 1 ELSE auth_rate_limits.attempts + 1 END,
                    expires_at = CASE WHEN auth_rate_limits.expires_at <= statement_timestamp()
                                      THEN excluded.expires_at ELSE auth_rate_limits.expires_at END
                WHERE auth_rate_limits.expires_at <= statement_timestamp()
                   OR auth_rate_limits.attempts < :limit
                RETURNING 1
                """
            ),
            {**bucket, "limit": ATTEMPTS_PER_MINUTE[route]},
        )
        if allowed is not None:
            await self._session.commit()
            return

        result = await self._session.execute(
            text(
                """
                SELECT GREATEST(1, CEIL(EXTRACT(EPOCH FROM expires_at - clock_timestamp())))::int
                FROM auth_rate_limits WHERE route = :route AND client_key = :client_key
                """
            ),
            bucket,
        )
        retry_after = result.scalar_one()
        await self._session.commit()
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Trop de tentatives. Réessayez plus tard.",
            headers={"Retry-After": str(retry_after)},
        )

    async def authenticate(self, email: str, password: str) -> AuthenticatedUser:
        """Valide les identifiants d'un utilisateur actif."""

        user_row = await self._fetch_user_by_email(email)
        accepted = (
            user_row is not None
            and bool(user_row.password_hash)
            and verify_password(password, user_row.password_hash)
        )
        target_id = user_row.id if user_row is not None else None
        correlation_id = get_correlation_id()
        await AuditLogService(self._session).record(
            AuditLogEntry(
                actor=AuditActor.USER if accepted else AuditActor.SYSTEM,
                action=AuditAction.LOGIN,
                entity_type="user",
                entity_id=target_id,
                user_id=target_id if accepted else None,
                result=AuditResult.SUCCESS if accepted else AuditResult.FAILURE,
                correlation_id=UUID(correlation_id) if correlation_id else None,
            )
        )
        await self._session.commit()
        if not accepted:
            raise_invalid_credentials()
        return _user_from_row(user_row)

    async def refresh(self, refresh_token: str) -> TokenPair:
        """Renouvelle une session à partir d'un jeton de rafraîchissement valide."""

        subject = decode_token_subject(refresh_token, expected_type=TokenType.REFRESH)
        user = await self.get_user_by_id(_uuid_from_subject(subject))
        return create_token_pair(user)

    async def get_user_by_id(self, user_id: UUID) -> AuthenticatedUser:
        """Charge un utilisateur par identifiant pour une route privée."""

        result = await self._session.execute(
            text(
                """
                SELECT
                    id,
                    email,
                    display_name,
                    locale,
                    timezone,
                    currency_default,
                    COALESCE(mfa_enabled, false) AS mfa_enabled,
                    COALESCE(passkey_enabled, false) AS passkey_enabled
                FROM users
                WHERE id = :user_id
                """
            ),
            {"user_id": user_id},
        )
        row = result.mappings().first()
        if row is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Utilisateur introuvable.",
                headers={"WWW-Authenticate": "Bearer"},
            )
        return _user_from_row(row)

    async def _fetch_user_by_email(self, email: str):
        result = await self._session.execute(
            text(
                """
                SELECT
                    id,
                    email,
                    display_name,
                    locale,
                    timezone,
                    currency_default,
                    password_hash,
                    COALESCE(mfa_enabled, false) AS mfa_enabled,
                    COALESCE(passkey_enabled, false) AS passkey_enabled
                FROM users
                WHERE lower(email) = lower(:email)
                FOR KEY SHARE
                """
            ),
            {"email": email},
        )
        return result.mappings().first()


def create_token_pair(user: AuthenticatedUser) -> TokenPair:
    """Crée des jetons d'accès et de rafraîchissement avec claims MFA-ready."""

    settings = get_settings()
    access_expires = timedelta(minutes=settings.access_token_expire_minutes)
    refresh_expires = timedelta(minutes=settings.refresh_token_expire_minutes)
    common_claims = {
        "email": user.email,
        "mfa": user.mfa_enabled,
        "passkey": user.passkey_enabled,
    }
    access_token = create_access_token(
        subject=str(user.id),
        expires_delta=access_expires,
        additional_claims={"typ": TokenType.ACCESS.value, **common_claims},
    )
    refresh_token = create_access_token(
        subject=str(user.id),
        expires_delta=refresh_expires,
        additional_claims={"typ": TokenType.REFRESH.value, **common_claims},
    )
    return TokenPair(
        access_token=access_token,
        refresh_token=refresh_token,
        token_type="bearer",
        expires_in=int(access_expires.total_seconds()),
    )


def decode_token_subject(token: str, expected_type: TokenType) -> str:
    """Décode un JWT et vérifie son type applicatif."""

    signing_key = get_settings().require_jwt_key()
    try:
        payload = jwt.decode(
            token,
            signing_key,
            algorithms=[ALGORITHM],
            options={"require": ["exp", "sub"]},
        )
        subject = payload.get("sub")
        token_type = payload.get("typ")
    except jwt.InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Identifiants invalides.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    if not subject or token_type != expected_type.value:
        raise_invalid_credentials()
    return str(subject)


async def get_auth_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> AuthService:
    """Construit le service d'authentification pour FastAPI."""

    return AuthService(session)


async def get_current_user(
    token: Annotated[str, Depends(oauth2_scheme)],
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
) -> AuthenticatedUser:
    """Dépendance FastAPI protégeant les routes privées par jeton Bearer."""

    subject = decode_token_subject(token, expected_type=TokenType.ACCESS)
    return await auth_service.get_user_by_id(_uuid_from_subject(subject))


def _uuid_from_subject(subject: str) -> UUID:
    try:
        return UUID(subject)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Identifiants invalides.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc


def raise_invalid_credentials() -> None:
    """Retourne une erreur uniforme pour éviter l'énumération de comptes."""

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Identifiants invalides.",
        headers={"WWW-Authenticate": "Bearer"},
    )


def _user_from_row(row) -> AuthenticatedUser:
    return AuthenticatedUser(
        id=row.id,
        email=row.email,
        display_name=row.display_name,
        locale=row.locale,
        timezone=row.timezone,
        currency_default=row.currency_default,
        mfa_enabled=bool(row.mfa_enabled),
        passkey_enabled=bool(row.passkey_enabled),
    )
