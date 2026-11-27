import pytest

from app.storage.base import StorageError
from app.storage.local import LocalStorage


async def test_local_storage_roundtrip(tmp_path):
    s = LocalStorage(tmp_path)
    await s.save("resumes/u1/abc.pdf", b"data", "application/pdf")
    assert await s.exists("resumes/u1/abc.pdf")
    assert await s.open("resumes/u1/abc.pdf") == b"data"
    await s.delete("resumes/u1/abc.pdf")
    assert not await s.exists("resumes/u1/abc.pdf")
    await s.delete("resumes/u1/abc.pdf")  # deleting twice is a no-op


async def test_local_storage_missing_file(tmp_path):
    with pytest.raises(StorageError):
        await LocalStorage(tmp_path).open("nope.pdf")


async def test_local_storage_blocks_traversal(tmp_path):
    s = LocalStorage(tmp_path / "root")
    with pytest.raises(StorageError):
        await s.save("../escape.txt", b"x", "text/plain")
