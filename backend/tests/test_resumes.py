import io
import zipfile
from pathlib import Path

from app.core.config import get_settings
from app.db import mongo
from tests.conftest import register

PDF_BYTES = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"


def make_docx() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("word/document.xml", "<w:document/>")
    return buf.getvalue()


async def upload(client, name="cv.pdf", data=PDF_BYTES, ctype="application/pdf"):
    return await client.post("/api/v1/resumes", files={"file": (name, data, ctype)})


async def test_upload_pdf(auth_client):
    r = await upload(auth_client, name="My CV.pdf")
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["original_filename"] == "My CV.pdf"
    assert body["is_active"] is True
    assert body["parsed"] is False

    doc = await mongo.get_db().resumes.find_one()
    key = doc["storage_key"]
    assert "My CV" not in key  # stored under a random UUID name
    stored = Path(get_settings().local_storage_dir) / key
    assert stored.read_bytes() == PDF_BYTES


async def test_upload_docx(auth_client):
    r = await upload(
        auth_client,
        name="cv.docx",
        data=make_docx(),
        ctype="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )
    assert r.status_code == 201, r.text


async def test_reject_wrong_extension(auth_client):
    r = await upload(auth_client, name="cv.txt", data=b"hello", ctype="text/plain")
    assert r.status_code == 422


async def test_reject_spoofed_content(auth_client):
    # An executable renamed to .pdf must be rejected by magic-byte sniffing.
    r = await upload(auth_client, name="cv.pdf", data=b"MZ\x90\x00fake-exe")
    assert r.status_code == 422
    # A random zip renamed to .docx too.
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("evil.sh", "rm -rf /")
    r = await upload(auth_client, name="cv.docx", data=buf.getvalue())
    assert r.status_code == 422


async def test_reject_too_large(auth_client):
    big = PDF_BYTES + b"0" * (get_settings().max_resume_bytes + 10)
    r = await upload(auth_client, data=big)
    assert r.status_code == 413


async def test_path_traversal_filename_is_sanitised(auth_client):
    r = await upload(auth_client, name="../../etc/passwd.pdf")
    assert r.status_code == 201
    assert r.json()["original_filename"] == "passwd.pdf"


async def test_list_and_active_flag(auth_client):
    first = (await upload(auth_client, name="a.pdf")).json()
    second = (await upload(auth_client, name="b.pdf")).json()
    items = (await auth_client.get("/api/v1/resumes")).json()
    assert [i["id"] for i in items] == [second["id"], first["id"]]
    assert [i["is_active"] for i in items] == [True, False]


async def test_download_own_resume(auth_client):
    rid = (await upload(auth_client)).json()["id"]
    r = await auth_client.get(f"/api/v1/resumes/{rid}/file")
    assert r.status_code == 200
    assert r.content == PDF_BYTES
    assert "attachment" in r.headers["content-disposition"]


async def test_delete_resume_promotes_previous(auth_client):
    first = (await upload(auth_client, name="a.pdf")).json()
    second = (await upload(auth_client, name="b.pdf")).json()
    key = (await mongo.get_db().resumes.find_one({"original_filename": "b.pdf"}))["storage_key"]

    r = await auth_client.delete(f"/api/v1/resumes/{second['id']}")
    assert r.status_code == 204
    assert not (Path(get_settings().local_storage_dir) / key).exists()
    items = (await auth_client.get("/api/v1/resumes")).json()
    assert [(i["id"], i["is_active"]) for i in items] == [(first["id"], True)]


async def test_other_user_cannot_access_resume(auth_client):
    rid = (await upload(auth_client)).json()["id"]

    r = await register(auth_client, email="bob@example.com", name="Bob Test")
    bob = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert (await auth_client.get(f"/api/v1/resumes/{rid}/file", headers=bob)).status_code == 404
    assert (await auth_client.delete(f"/api/v1/resumes/{rid}", headers=bob)).status_code == 404
    assert (await auth_client.get("/api/v1/resumes", headers=bob)).json() == []


async def test_invalid_resume_id(auth_client):
    assert (await auth_client.get("/api/v1/resumes/not-an-id/file")).status_code == 404


async def test_upload_requires_auth(client):
    assert (await upload(client)).status_code == 401
