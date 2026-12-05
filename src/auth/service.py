import os
import re
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import bcrypt
import jwt

from ..domain.models import User
from ..domain.ports import IUserRepository


class AuthenticationError(Exception):
    """Base class for expected authentication failures."""


class InvalidCredentialsError(AuthenticationError):
    """Raised when an email/password pair cannot be authenticated."""


class InvalidAccessTokenError(AuthenticationError):
    """Raised when an access token is invalid, expired, or logged out."""


class SessionInvalidatedError(InvalidAccessTokenError):
    """Raised when a newer login evicted the token from the active session limit."""


class DuplicateEmailError(AuthenticationError):
    """Raised when registration uses an email already in the repository."""


class InvalidPasswordResetTokenError(AuthenticationError):
    """Raised when a password reset token is invalid, expired, or misused."""


class AuthConfigurationError(RuntimeError):
    """Raised when JWT signing is attempted without a configured secret."""


class AuthService:
    MAX_ACTIVE_SESSIONS = 2
    TOKEN_LIFETIME = timedelta(hours=12)
    PASSWORD_RESET_TOKEN_LIFETIME = timedelta(minutes=15)
    EMAIL_PATTERN = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")

    def __init__(
        self,
        repository: IUserRepository,
        secret_key: str | None = None,
    ) -> None:
        self.repository = repository
        self.secret_key = secret_key

    def register(self, email: str, password: str, full_name: str) -> User:
        normalized_email = email.strip().casefold()
        normalized_name = full_name.strip()
        password_bytes = password.encode("utf-8")
        if not self.EMAIL_PATTERN.fullmatch(normalized_email):
            raise ValueError("A valid email address is required")
        if not normalized_name or len(normalized_name) > 128:
            raise ValueError("Full name must be between 1 and 128 characters")
        if not 8 <= len(password_bytes) <= 72:
            raise ValueError("Password must contain 8 to 72 UTF-8 bytes")
        password_hash = bcrypt.hashpw(password_bytes, bcrypt.gensalt()).decode("ascii")
        try:
            return self.repository.create_user(
                User(
                    email=normalized_email,
                    password_hash=password_hash,
                    full_name=normalized_name,
                )
            )
        except ValueError as exc:
            if "email" in str(exc).casefold():
                raise DuplicateEmailError("Email already registered") from exc
            raise

    def login(self, email: str, password: str) -> tuple[User, str]:
        normalized_email = email.strip().casefold()
        user = self.repository.get_user_by_email(normalized_email)
        password_bytes = password.encode("utf-8")
        if (
            user is None
            or len(password_bytes) > 72
            or not self._password_matches(password_bytes, user.password_hash)
        ):
            raise InvalidCredentialsError("Invalid email or password")
        if user.id is None:
            raise InvalidCredentialsError("Invalid email or password")

        secret_key = self._secret_key()
        session_id = uuid4().hex
        active_sessions = list(user.active_sessions)
        if not active_sessions and user.active_session_id is not None:
            active_sessions.append(user.active_session_id)
        active_sessions = list(dict.fromkeys(active_sessions))
        active_sessions.append(session_id)
        active_sessions = active_sessions[-self.MAX_ACTIVE_SESSIONS :]
        self.repository.set_active_sessions(user.id, active_sessions)
        now = datetime.now(UTC)
        token = jwt.encode(
            {
                "sub": str(user.id),
                "sid": session_id,
                "iat": now,
                "exp": now + self.TOKEN_LIFETIME,
            },
            secret_key,
            algorithm="HS256",
        )
        return (
            User(
                id=user.id,
                email=user.email,
                password_hash=user.password_hash,
                full_name=user.full_name,
                role=user.role,
                active_session_id=session_id,
                active_sessions=tuple(active_sessions),
                current_session_id=session_id,
                created_at=user.created_at,
            ),
            token,
        )

    def authenticate(self, token: str) -> User:
        try:
            claims = jwt.decode(
                token,
                self._secret_key(),
                algorithms=["HS256"],
                options={"require": ["sub", "sid", "exp"]},
            )
            user_id = int(claims["sub"])
            session_id = claims["sid"]
        except (jwt.InvalidTokenError, KeyError, TypeError, ValueError) as exc:
            raise InvalidAccessTokenError("Invalid or expired token") from exc

        user = self.repository.get_user_by_id(user_id)
        if user is None:
            raise InvalidAccessTokenError("Invalid or expired token")
        if not isinstance(session_id, str) or not session_id:
            raise InvalidAccessTokenError("Invalid or expired token")
        active_sessions = user.active_sessions or (
            (user.active_session_id,) if user.active_session_id else ()
        )
        if not active_sessions:
            raise InvalidAccessTokenError("Session is no longer active")
        if session_id not in active_sessions:
            raise SessionInvalidatedError(
                "Session invalidated: max 2 devices reached"
            )
        return User(
            id=user.id,
            email=user.email,
            password_hash=user.password_hash,
            full_name=user.full_name,
            role=user.role,
            active_session_id=user.active_session_id,
            active_sessions=active_sessions,
            current_session_id=session_id,
            created_at=user.created_at,
        )

    def logout(self, user: User) -> None:
        if user.id is None:
            raise InvalidAccessTokenError("Invalid or expired token")
        if user.current_session_id is None:
            raise InvalidAccessTokenError("Invalid or expired token")
        remaining_sessions = tuple(
            session_id
            for session_id in user.active_sessions
            if session_id != user.current_session_id
        )
        self.repository.set_active_sessions(user.id, remaining_sessions)

    def create_password_reset_token(self, email: str) -> str | None:
        secret_key = self._secret_key()
        user = self.repository.get_user_by_email(email.strip().casefold())
        if user is None or user.id is None:
            return None
        now = datetime.now(UTC)
        return jwt.encode(
            {
                "sub": str(user.id),
                "purpose": "password_reset",
                "iat": now,
                "exp": now + self.PASSWORD_RESET_TOKEN_LIFETIME,
            },
            secret_key,
            algorithm="HS256",
        )

    def reset_password(self, token: str, new_password: str) -> None:
        password_bytes = new_password.encode("utf-8")
        if not 8 <= len(password_bytes) <= 72:
            raise ValueError("Password must contain 8 to 72 UTF-8 bytes")
        try:
            claims = jwt.decode(
                token,
                self._secret_key(),
                algorithms=["HS256"],
                options={
                    "require": ["sub", "purpose", "iat", "exp"],
                },
            )
            if claims["purpose"] != "password_reset":
                raise InvalidPasswordResetTokenError(
                    "Invalid or expired reset token"
                )
            user_id = int(claims["sub"])
        except InvalidPasswordResetTokenError:
            raise
        except (jwt.InvalidTokenError, KeyError, TypeError, ValueError) as exc:
            raise InvalidPasswordResetTokenError(
                "Invalid or expired reset token"
            ) from exc

        password_hash = bcrypt.hashpw(password_bytes, bcrypt.gensalt()).decode("ascii")
        try:
            self.repository.update_password_and_clear_sessions(
                user_id,
                password_hash,
            )
        except KeyError as exc:
            raise InvalidPasswordResetTokenError(
                "Invalid or expired reset token"
            ) from exc

    @staticmethod
    def _password_matches(password: bytes, stored_hash: str) -> bool:
        try:
            return bcrypt.checkpw(password, stored_hash.encode("ascii"))
        except (ValueError, TypeError):
            return False

    def _secret_key(self) -> str:
        secret = self.secret_key
        if secret is None:
            secret = os.environ.get("JWT_SECRET_KEY", "")
        if len(secret.encode("utf-8")) < 32:
            raise AuthConfigurationError(
                "JWT_SECRET_KEY must contain at least 32 bytes"
            )
        return secret
