import jwt
from fastapi import HTTPException, status
from jwt import PyJWKClient

from src.config import get_settings


def validate_access_token(
    token: str,
    jwks_client: PyJWKClient | None = None,
) -> dict:
    settings = get_settings()

    if (
        not settings.entra_tenant_id
        or not settings.entra_api_audience
        or not settings.entra_api_scope
    ):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Microsoft Entra authentication is not configured",
        )

    authority = settings.entra_authority
    issuer = f"{authority}/v2.0"

    if jwks_client is None:
        jwks_url = f"{authority}/discovery/v2.0/keys"
        jwks_client = PyJWKClient(jwks_url)

    try:
        signing_key = jwks_client.get_signing_key_from_jwt(token)

        claims = jwt.decode(
            token,
            signing_key.key,
            algorithms=["RS256"],
            audience=settings.entra_api_audience,
            issuer=issuer,
            options={
                "require": ["exp", "iss", "aud", "tid", "oid"],
            },
        )

    except (jwt.PyJWTError, jwt.PyJWKClientError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired Microsoft access token",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    if claims["tid"] != settings.entra_tenant_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid Microsoft tenant",
        )

    if not isinstance(claims["oid"], str) or not claims["oid"]:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid Microsoft user identity",
        )
    required_scope = settings.entra_api_scope.rsplit("/", 1)[-1]
    granted_scopes = claims.get("scp", "").split()

    if required_scope not in granted_scopes:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Required Microsoft delegated scope is missing",
        )
    return claims
