from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException

from catchi.domain.profile import Profile
from catchi.entrypoint.webapp.deps import (
    get_current_profile,
    memorials_repository,
)
from catchi.entrypoint.webapp.schemas import (
    MemorialDetailResponse,
    MemorialListResponse,
)
from catchi.entrypoint.webapp.serializers import memorial_to_view

router = APIRouter(prefix="/api/me/memorial", tags=["memorial"])


@router.get("", response_model=MemorialListResponse)
async def list_memorials(
    profile: Profile = Depends(get_current_profile),
) -> MemorialListResponse:
    memorials = await memorials_repository.list_for(profile.profile_id)
    # Newest first — most recent loss is what the player wants to see.
    memorials.sort(key=lambda m: m.died_at, reverse=True)
    return MemorialListResponse(memorials=[memorial_to_view(m) for m in memorials])


@router.get("/{cat_id}", response_model=MemorialDetailResponse)
async def get_memorial(
    cat_id: uuid.UUID,
    profile: Profile = Depends(get_current_profile),
) -> MemorialDetailResponse:
    memorial = await memorials_repository.get(profile.profile_id, cat_id)
    if memorial is None:
        raise HTTPException(status_code=404, detail="memorial_not_found")
    return MemorialDetailResponse(memorial=memorial_to_view(memorial))
