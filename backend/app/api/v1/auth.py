from typing import Annotated

from fastapi import APIRouter, Cookie, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse

from app.core.config import get_settings
from app.core.rate_limit import limiter
from app.models.user import LoginRequest, RegisterRequest, TokenResponse, UserOut
from app.services import auth_service
from app.services.auth_service import AuthError, EmailTakenError, IssuedTokens

router = APIRouter(prefix="/auth", tags=["auth"])
COOKIE_PATH = "/api/v1/auth"


def _set_refresh_cookie(response: Response, token: str) -> None:
    s = get_settings()
    response.set_cookie(
        key=s.refresh_cookie_name,
        value=token,
        max_age=s.refresh_token_ttl_days * 24 * 3600,
        httponly=True,
        secure=s.cookie_secure,
        samesite="strict",
        path=COOKIE_PATH,
    )


def _clear_refresh_cookie(response: Response) -> None:
    s = get_settings()
    response.delete_cookie(
        key=s.refresh_cookie_name,
        path=COOKIE_PATH,
        httponly=True,
        secure=s.cookie_secure,
        samesite="strict",
    )


def _token_response(response: Response, issued: IssuedTokens) -> TokenResponse:
    _set_refresh_cookie(response, issued.refresh_token)
    return TokenResponse(
        access_token=issued.access_token,
        expires_in=get_settings().access_token_ttl_min * 60,
        user=UserOut.from_doc(issued.user),
    )


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit(get_settings().auth_rate_limit)
async def register(request: Request, response: Response, body: RegisterRequest) -> TokenResponse:
    try:
        user = await auth_service.register_user(body)
    except EmailTakenError:
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with this email already exists")
    return _token_response(response, await auth_service.issue_tokens(user))


@router.post("/login", response_model=TokenResponse)
@limiter.limit(get_settings().auth_rate_limit)
async def login(request: Request, response: Response, body: LoginRequest) -> TokenResponse:
    try:
        user = await auth_service.authenticate(body.email, body.password)
    except AuthError as e:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, str(e))
    return _token_response(response, await auth_service.issue_tokens(user))


RefreshCookie = Annotated[str | None, Cookie(alias=get_settings().refresh_cookie_name)]


@router.post("/refresh", response_model=TokenResponse)
async def refresh(response: Response, refresh_token: RefreshCookie = None):
    if not refresh_token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")
    try:
        issued = await auth_service.rotate_refresh_token(refresh_token)
    except AuthError as e:
        # Clear the dead cookie in the same 401 reply.
        error = JSONResponse(status_code=status.HTTP_401_UNAUTHORIZED, content={"detail": str(e)})
        _clear_refresh_cookie(error)
        return error
    return _token_response(response, issued)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(response: Response, refresh_token: RefreshCookie = None) -> Response:
    if refresh_token:
        await auth_service.revoke_refresh_token(refresh_token)
    response.status_code = status.HTTP_204_NO_CONTENT
    _clear_refresh_cookie(response)
    return response
