"""Storage abstraction for local filesystem and S3-compatible backends."""

import uuid
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Optional

import boto3
import filetype
from botocore.config import Config as BotoConfig

from app.config import settings


class StorageBackend(ABC):
    """Abstract storage backend."""

    @abstractmethod
    async def put(self, key: str, data: bytes, content_type: str) -> str:
        """Store data and return the key."""
        pass

    @abstractmethod
    async def get(self, key: str) -> Optional[bytes]:
        """Retrieve data by key."""
        pass

    @abstractmethod
    async def delete(self, key: str) -> bool:
        """Delete a key. Returns True if deleted."""
        pass

    @abstractmethod
    async def exists(self, key: str) -> bool:
        """Check if key exists."""
        pass


class LocalStorage(StorageBackend):
    """Local filesystem storage."""

    def __init__(self, base_path: Path):
        self.base_path = base_path
        self.base_path.mkdir(parents=True, exist_ok=True)

    def _full_path(self, key: str) -> Path:
        # Prevent path traversal
        safe_key = key.lstrip("/").replace("..", "")
        return self.base_path / safe_key

    async def put(self, key: str, data: bytes, content_type: str) -> str:
        path = self._full_path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return key

    async def get(self, key: str) -> Optional[bytes]:
        path = self._full_path(key)
        if not path.exists():
            return None
        with open(path, "rb") as f:
            return f.read()

    async def delete(self, key: str) -> bool:
        path = self._full_path(key)
        if path.exists():
            path.unlink()
            # Clean up empty parent directories
            try:
                for parent in path.parents:
                    if parent == self.base_path:
                        break
                    if not any(parent.iterdir()):
                        parent.rmdir()
                    else:
                        break
            except OSError:
                pass
            return True
        return False

    async def exists(self, key: str) -> bool:
        return self._full_path(key).exists()


class S3Storage(StorageBackend):
    """S3-compatible storage (AWS S3, Cloudflare R2, MinIO, etc.)."""

    def __init__(
        self,
        endpoint_url: Optional[str],
        access_key: str,
        secret_key: str,
        bucket: str,
        region: str,
    ):
        self.bucket = bucket

        self.client = boto3.client(
            "s3",
            endpoint_url=endpoint_url,
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            region_name=region,
            config=BotoConfig(s3={"addressing_style": "virtual"}),
        )

    async def put(self, key: str, data: bytes, content_type: str) -> str:
        self.client.put_object(Bucket=self.bucket, Key=key, Body=data, ContentType=content_type)
        return key

    async def get(self, key: str) -> Optional[bytes]:
        try:
            response = self.client.get_object(Bucket=self.bucket, Key=key)
            return response["Body"].read()
        except self.client.exceptions.NoSuchKey:
            return None

    async def delete(self, key: str) -> bool:
        try:
            self.client.delete_object(Bucket=self.bucket, Key=key)
            return True
        except self.client.exceptions.NoSuchKey:
            return False

    async def exists(self, key: str) -> bool:
        try:
            self.client.head_object(Bucket=self.bucket, Key=key)
            return True
        except self.client.exceptions.NoSuchKey:
            return False


def get_storage_backend() -> StorageBackend:
    """Factory function to get the configured storage backend."""
    if settings.STORAGE_BACKEND in ("s3", "r2"):
        if not all([settings.S3_ACCESS_KEY, settings.S3_SECRET_KEY, settings.S3_BUCKET]):
            raise ValueError("S3 credentials not configured")
        return S3Storage(
            endpoint_url=settings.S3_ENDPOINT_URL,
            access_key=settings.S3_ACCESS_KEY,
            secret_key=settings.S3_SECRET_KEY,
            bucket=settings.S3_BUCKET,
            region=settings.S3_REGION,
        )
    else:
        return LocalStorage(settings.LOCAL_STORAGE_PATH)


# Global instance (initialized on startup)
_storage: Optional[StorageBackend] = None


def get_storage() -> StorageBackend:
    """Get the global storage instance."""
    global _storage
    if _storage is None:
        _storage = get_storage_backend()
    return _storage


async def init_storage() -> None:
    """Initialize storage on startup."""
    global _storage
    _storage = get_storage_backend()


async def close_storage() -> None:
    """Close storage connections."""
    global _storage
    _storage = None


# Convenience functions for common operations
# Allowed MIME types for uploads
ALLOWED_MIME_TYPES = {
    # Images
    "image/png",
    "image/jpeg",
    "image/jpg",
    "image/tiff",
    "image/bmp",
    # PDF
    "application/pdf",
    # Audio
    "audio/mpeg",
    "audio/wav",
    "audio/flac",
    "audio/ogg",
    "audio/mp4",
    "audio/x-wav",
    "audio/x-m4a",
    # ZIP (for hybrid jobs)
    "application/zip",
}

EXTENSION_TYPES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".tif": "image/tiff",
    ".tiff": "image/tiff",
    ".bmp": "image/bmp",
    ".pdf": "application/pdf",
    ".mp3": "audio/mpeg",
    ".wav": "audio/wav",
    ".flac": "audio/flac",
    ".ogg": "audio/ogg",
    ".m4a": "audio/mp4",
    ".zip": "application/zip",
}

# Magic byte signatures for common file types (fallback if python-magic fails)
MAGIC_SIGNATURES = {
    b"\x89PNG\r\n\x1a\n": "image/png",
    b"\xff\xd8\xff": "image/jpeg",
    b"II*\x00": "image/tiff",
    b"MM\x00*": "image/tiff",
    b"BM": "image/bmp",
    b"%PDF": "application/pdf",
    b"ID3": "audio/mpeg",
    b"\xff\xfb": "audio/mpeg",
    b"\xff\xf3": "audio/mpeg",
    b"RIFF": "audio/wav",
    b"fLaC": "audio/flac",
    b"OggS": "audio/ogg",
    b"\x00\x00\x00\x18ftyp": "audio/mp4",
    b"\x00\x00\x00\x20ftyp": "audio/mp4",
    b"PK\x03\x04": "application/zip",
}


def validate_file_type(file_data: bytes, filename: str, content_type: str) -> str:
    """Validate file type using magic bytes and extension.
    
    Returns the detected MIME type if valid, raises ValueError if not.
    """
    # Check file extension
    ext = Path(filename).suffix.lower()
    
    expected_mime = EXTENSION_TYPES.get(ext)
    if not expected_mime:
        raise ValueError(f"Unsupported file extension: {ext}")
    
    # Use filetype for content validation
    try:
        kind = filetype.guess(file_data)
        detected = kind.mime if kind else None
    except Exception:
        detected = None
    
    # Fallback to magic byte signatures
    if not detected:
        for signature, mime in MAGIC_SIGNATURES.items():
            if file_data.startswith(signature):
                detected = mime
                break
    
    # Special handling for RIFF (could be WAV or other)
    if detected == "audio/x-wav" or detected == "audio/vnd.wave":
        detected = "audio/wav"
    if detected == "audio/x-flac":
        detected = "audio/flac"
    # An M4A is an MP4 with only sound, and many recorders label it as a plain MP4.
    if detected == "video/mp4" and ext == ".m4a":
        detected = "audio/mp4"
    # A PDF may have a few other bytes before its header.
    if not detected and ext == ".pdf" and b"%PDF" in file_data[:1024]:
        detected = "application/pdf"

    # An MP3 without tags starts with a frame header: eleven set bits.
    if not detected and ext == ".mp3" and file_data[:1] == b"\xff" and file_data[1:2] >= b"\xe0":
        detected = "audio/mpeg"

    # Without this, ffmpeg would open whatever it recognises, such as a playlist of other files.
    if not detected:
        raise ValueError(f"This does not look like a {ext} file")
    if detected not in ALLOWED_MIME_TYPES:
        raise ValueError(f"File type '{detected}' is not allowed")
    
    # Verify the detected type matches the extension
    if detected != expected_mime:
        # Allow some close matches
        close_matches = {
            "image/jpeg": ["image/jpg"],
            "audio/wav": ["audio/x-wav"],
            "audio/mpeg": ["audio/mp3"],
        }
        if expected_mime not in close_matches.get(detected, []):
            raise ValueError(
                f"File content type ({detected}) does not match extension ({ext})"
            )
    
    return expected_mime


async def save_upload_file(
    file_data: bytes,
    filename: str,
    content_type: str,
    prefix: str = "uploads",
) -> str:
    """Save an uploaded file and return its storage key."""
    # Validate file type using magic bytes
    validated_mime = validate_file_type(file_data, filename, content_type)
    
    ext = Path(filename).suffix.lower()
    key = f"{prefix}/{uuid.uuid4()}{ext}"
    storage = get_storage()
    await storage.put(key, file_data, validated_mime)
    return key


async def save_job_output(
    job_id: str,
    file_data: bytes,
    filename: str,
    content_type: str,
) -> str:
    """Save a job output file."""
    key = f"outputs/{job_id}/{filename}"
    storage = get_storage()
    await storage.put(key, file_data, content_type)
    return key
