from fastapi import APIRouter, HTTPException, Response, status

from app.api.v1.auth import _clear_refresh_cookie
from app.core.deps import CurrentUser
from app.models.resume import CandidateProfileOut
from app.models.user import PasswordChange, UserOut, UserUpdate
from app.services import resume_service, user_service
from app.services.auth_service import AuthError

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/me", response_model=UserOut)
async def get_me(user: CurrentUser) -> UserOut:
    return UserOut.from_doc(user)


@router.patch("/me", response_model=UserOut)
async def update_me(body: UserUpdate, user: CurrentUser) -> UserOut:
    updated = await user_service.update_profile(user, body)
    return UserOut.from_doc(updated)


@router.post("/me/password", status_code=status.HTTP_204_NO_CONTENT)
async def change_password(body: PasswordChange, user: CurrentUser, response: Response) -> Response:
    try:
        await user_service.change_password(user, body.current_password, body.new_password)
    except AuthError as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e))
    response.status_code = status.HTTP_204_NO_CONTENT
    _clear_refresh_cookie(response)
    return response


@router.get("/me/candidate-profile", response_model=CandidateProfileOut)
async def candidate_profile(user: CurrentUser) -> CandidateProfileOut:
    """Merged profile (active, analysed resume + preferences) used for interview personalisation."""
    data = await resume_service.get_candidate_profile(user)
    if data is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Upload and analyse a resume first.")
    return CandidateProfileOut(**data)
