from typing import Protocol


class StorageBackend(Protocol):
    """Stores opaque blobs under server-generated keys (never user input)."""

    async def save(self, key: str, data: bytes, content_type: str) -> None: ...

    async def open(self, key: str) -> bytes: ...

    async def delete(self, key: str) -> None: ...

    async def exists(self, key: str) -> bool: ...


class StorageError(Exception):
    pass
