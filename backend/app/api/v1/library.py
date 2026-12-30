"""Library API routes: saved scores, folders, sharing."""

from datetime import datetime, timezone
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select, func, or_
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db
from app.config import settings
from app.models.job import Job, JobStatus
from app.models.user import User
from app.schemas.job import JobResponse
from app.utils.logging import get_logger
from app.utils.storage import get_file_url

router = APIRouter(prefix="/library", tags=["Library"])
logger = get_logger(__name__)


class LibraryItem(BaseModel):
    """A saved score in the user's library."""

    job_id: UUID
    title: str
    composer: Optional[str]
    created_at: datetime
    pdf_url: Optional[str]
    xml_url: Optional[str]
    page_count: Optional[int]
    duration_seconds: Optional[float]
    tags: list[str] = Field(default_factory=list)
    folder_id: Optional[UUID] = None


class LibraryListResponse(BaseModel):
    items: list[LibraryItem]
    total: int
    limit: int
    offset: int


class FolderCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    parent_id: Optional[UUID] = None


class FolderResponse(BaseModel):
    id: UUID
    name: str
    parent_id: Optional[UUID]
    created_at: datetime
    item_count: int


class FolderUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    parent_id: Optional[UUID] = None


# In-memory folder storage (replace with DB table in production)
_folders: dict[UUID, dict] = {}


@router.get("", response_model=LibraryListResponse)
async def list_library(
    folder_id: Optional[UUID] = Query(None),
    search: Optional[str] = Query(None),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> LibraryListResponse:
    """List completed jobs in user's library."""
    query = select(Job).where(
        Job.user_id == user.id,
        Job.status == JobStatus.COMPLETED,
    )

    if folder_id:
        # Filter by folder (would need folder_id column on Job)
        pass

    if search:
        query = query.where(
            or_(
                Job.original_filename.ilike(f"%{search}%"),
                Job.options["title"].as_string().ilike(f"%{search}%"),
            )
        )

    # Count total
    count_query = select(func.count()).select_from(query.subquery())
    total = await db.scalar(count_query) or 0

    query = query.order_by(Job.completed_at.desc()).limit(limit).offset(offset)
    result = await db.execute(query)
    jobs = result.scalars().all()

    items = []
    for job in jobs:
        pdf_url = None
        xml_url = None
        if job.output_pdf_storage_key:
            pdf_url = await get_file_url(job.output_pdf_storage_key)
        if job.output_xml_storage_key:
            xml_url = await get_file_url(job.output_xml_storage_key)

        title = job.options.get("title") or job.original_filename.rsplit(".", 1)[0].replace("_", " ").title()
        composer = job.options.get("composer")

        items.append(LibraryItem(
            job_id=job.id,
            title=title,
            composer=composer,
            created_at=job.completed_at or job.created_at,
            pdf_url=pdf_url,
            xml_url=xml_url,
            page_count=job.page_count,
            duration_seconds=job.duration_seconds,
            tags=[],  # Would come from a tags table
        ))

    return LibraryListResponse(items=items, total=total, limit=limit, offset=offset)


# Declared before /{job_id}, which would otherwise match "folders".
# Folder endpoints (simplified - would need DB table in production)
@router.post("/folders", response_model=FolderResponse, status_code=status.HTTP_201_CREATED)
async def create_folder(
    data: FolderCreate,
    user: User = Depends(get_current_user),
) -> FolderResponse:
    """Create a new folder."""
    import uuid
    folder_id = uuid.uuid4()
    folder = {
        "id": folder_id,
        "user_id": user.id,
        "name": data.name,
        "parent_id": data.parent_id,
        "created_at": datetime.now(timezone.utc),
    }
    _folders[folder_id] = folder

    return FolderResponse(
        id=folder_id,
        name=data.name,
        parent_id=data.parent_id,
        created_at=folder["created_at"],
        item_count=0,
    )


@router.get("/folders", response_model=list[FolderResponse])
async def list_folders(
    user: User = Depends(get_current_user),
) -> list[FolderResponse]:
    """List user's folders."""
    user_folders = [f for f in _folders.values() if f["user_id"] == user.id]
    return [
        FolderResponse(
            id=f["id"],
            name=f["name"],
            parent_id=f["parent_id"],
            created_at=f["created_at"],
            item_count=0,  # Would query Job count
        )
        for f in user_folders
    ]


@router.patch("/folders/{folder_id}", response_model=FolderResponse)
async def update_folder(
    folder_id: UUID,
    data: FolderUpdate,
    user: User = Depends(get_current_user),
) -> FolderResponse:
    """Update a folder."""
    folder = _folders.get(folder_id)
    if not folder or folder["user_id"] != user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Folder not found",
        )

    if data.name is not None:
        folder["name"] = data.name
    if data.parent_id is not None:
        folder["parent_id"] = data.parent_id

    return FolderResponse(
        id=folder["id"],
        name=folder["name"],
        parent_id=folder["parent_id"],
        created_at=folder["created_at"],
        item_count=0,
    )


@router.delete("/folders/{folder_id}")
async def delete_folder(
    folder_id: UUID,
    user: User = Depends(get_current_user),
) -> dict:
    """Delete a folder."""
    folder = _folders.get(folder_id)
    if not folder or folder["user_id"] != user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Folder not found",
        )

    del _folders[folder_id]
    return {"message": "Folder deleted"}


@router.get("/{job_id}", response_model=LibraryItem)
async def get_library_item(
    job_id: UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> LibraryItem:
    """Get a single library item."""
    job = await db.get(Job, job_id)
    if not job or job.user_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Item not found",
        )

    pdf_url = None
    xml_url = None
    if job.output_pdf_storage_key:
        pdf_url = await get_file_url(job.output_pdf_storage_key)
    if job.output_xml_storage_key:
        xml_url = await get_file_url(job.output_xml_storage_key)

    title = job.options.get("title") or job.original_filename.rsplit(".", 1)[0].replace("_", " ").title()
    composer = job.options.get("composer")

    return LibraryItem(
        job_id=job.id,
        title=title,
        composer=composer,
        created_at=job.completed_at or job.created_at,
        pdf_url=pdf_url,
        xml_url=xml_url,
        page_count=job.page_count,
        duration_seconds=job.duration_seconds,
        tags=[],
    )


@router.delete("/{job_id}")
async def delete_library_item(
    job_id: UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Delete a library item (and its files)."""
    job = await db.get(Job, job_id)
    if not job or job.user_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Item not found",
        )

    # Delete files from storage
    from app.utils.storage import get_storage
    storage = get_storage()
    for key in [job.input_storage_key, job.output_pdf_storage_key, job.output_xml_storage_key]:
        if key:
            await storage.delete(key)

    await db.delete(job)
    await db.commit()

    logger.info("Library item deleted", job_id=str(job_id), user_id=user.id)
    return {"message": "Item deleted"}


@router.post("/{job_id}/tags")
async def add_tags(
    job_id: UUID,
    tags: list[str],
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Add tags to a library item."""
    job = await db.get(Job, job_id)
    if not job or job.user_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Item not found",
        )

    # Would store in a tags table
    return {"message": f"Added {len(tags)} tags"}


@router.delete("/{job_id}/tags/{tag}")
async def remove_tag(
    job_id: UUID,
    tag: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Remove a tag from a library item."""
    job = await db.get(Job, job_id)
    if not job or job.user_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Item not found",
        )

    return {"message": f"Removed tag: {tag}"}