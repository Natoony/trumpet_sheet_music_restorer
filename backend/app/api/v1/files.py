"""Serves files from local storage through signed, expiring links."""

from fastapi import APIRouter, HTTPException, Query, Response, status

from app.utils.storage import content_type_for, get_storage, is_valid_file_token

router = APIRouter(prefix="/files", tags=["Files"])


@router.get("/{key:path}")
async def get_file(key: str, token: str = Query(...)) -> Response:
    if not is_valid_file_token(key, token):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This link is invalid or has expired")
    data = await get_storage().get(key)
    if data is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "File not found")
    return Response(data, media_type=content_type_for(key))
