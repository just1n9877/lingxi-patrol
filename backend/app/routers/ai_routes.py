from fastapi import APIRouter, Depends

from app.deps import get_current_user
from app.models import User
from app.schemas import AIProviderStatusOut
from app.services.multimodal_analysis import get_provider_status

router = APIRouter()


@router.get("/providers/status", response_model=AIProviderStatusOut)
def provider_status(_: User = Depends(get_current_user)) -> dict[str, object]:
    return get_provider_status()
