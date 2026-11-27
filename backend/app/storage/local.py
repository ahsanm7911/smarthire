from pathlib import Path

import aiofiles
import aiofiles.os

from app.storage.base import StorageError


class LocalStorage:
    def __init__(self, root: Path):
        self.root = root.resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        path = (self.root / key).resolve()
        # Defence in depth against path traversal, even though keys are server-generated.
        if not path.is_relative_to(self.root):
            raise StorageError("invalid storage key")
        return path

    async def save(self, key: str, data: bytes, content_type: str) -> None:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        async with aiofiles.open(path, "wb") as f:
            await f.write(data)

    async def open(self, key: str) -> bytes:
        path = self._path(key)
        if not path.is_file():
            raise StorageError("file not found")
        async with aiofiles.open(path, "rb") as f:
            return await f.read()

    async def delete(self, key: str) -> None:
        path = self._path(key)
        if path.is_file():
            await aiofiles.os.remove(path)

    async def exists(self, key: str) -> bool:
        return self._path(key).is_file()
