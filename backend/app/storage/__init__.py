from functools import lru_cache

from app.core.config import get_settings
from app.storage.base import StorageBackend, StorageError


@lru_cache
def get_storage() -> StorageBackend:
    s = get_settings()
    if s.storage_backend == "s3":
        if not s.s3_bucket:
            raise RuntimeError("S3_BUCKET must be set when STORAGE_BACKEND=s3")
        from app.storage.s3 import S3Storage

        return S3Storage(
            bucket=s.s3_bucket,
            region=s.s3_region,
            access_key_id=s.s3_access_key_id,
            secret_access_key=s.s3_secret_access_key,
            endpoint_url=s.s3_endpoint_url,
        )
    from app.storage.local import LocalStorage

    return LocalStorage(s.local_storage_dir)


__all__ = ["StorageBackend", "StorageError", "get_storage"]
