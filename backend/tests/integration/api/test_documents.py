import httpx
import pytest

from tests.helpers import DOCS

pytestmark = pytest.mark.integration


async def upload(
    client: httpx.AsyncClient, name: str, kind: str = "resume", data: bytes | None = None
) -> httpx.Response:
    content = data if data is not None else (DOCS / name).read_bytes()
    return await client.post(
        "/api/v1/documents", files={"file": (name, content)}, data={"kind": kind}
    )


async def test_upload_pdf_and_docx_and_list(app_client: httpx.AsyncClient, ravi: str) -> None:
    r = await upload(app_client, "ravi_resume.pdf")
    assert r.status_code == 201, r.text
    assert r.json()["kind"] == "resume" and r.json()["parse_status"] == "pending"
    r2 = await upload(app_client, "ravi_linkedin.pdf", "linkedin_pdf")
    assert r2.status_code == 201
    docs = (await app_client.get("/api/v1/documents")).json()
    assert {d["kind"] for d in docs} == {"resume", "linkedin_pdf"}


async def test_docx_resume_accepted_but_not_for_linkedin(
    app_client: httpx.AsyncClient, ravi: str
) -> None:
    assert (await upload(app_client, "ravi_resume.docx")).status_code == 201
    r = await upload(app_client, "ravi_resume.docx", "linkedin_pdf")
    assert r.status_code == 415
    assert r.json()["error"]["code"] == "unsupported_file_type"


async def test_rejects_exe_renamed_to_pdf(app_client: httpx.AsyncClient, ravi: str) -> None:
    r = await upload(app_client, "not_a_pdf.pdf")
    assert r.status_code == 415


async def test_rejects_files_over_5_mb(app_client: httpx.AsyncClient, ravi: str) -> None:
    big = (DOCS / "ravi_resume.pdf").read_bytes() + b"0" * (5 * 1024 * 1024)
    r = await upload(app_client, "big.pdf", data=big)
    assert r.status_code == 413
    assert r.json()["error"]["code"] == "file_too_large"


async def test_replace_deletes_old_file_and_same_bytes_is_noop(
    app_client: httpx.AsyncClient, ravi: str
) -> None:
    first = (await upload(app_client, "ravi_resume.pdf")).json()
    again = (await upload(app_client, "ravi_resume.pdf")).json()
    assert again["id"] == first["id"]
    replaced = (await upload(app_client, "ravi_resume.docx")).json()
    assert replaced["id"] != first["id"]
    docs = (await app_client.get("/api/v1/documents")).json()
    assert [d["id"] for d in docs] == [replaced["id"]]
    db = app_client.app.state.db  # type: ignore[attr-defined]
    assert await db["uploads.files"].count_documents({}) == 1


async def test_files_are_encrypted_at_rest(app_client: httpx.AsyncClient, ravi: str) -> None:
    await upload(app_client, "ravi_resume.pdf")
    db = app_client.app.state.db  # type: ignore[attr-defined]
    chunk = await db["uploads.chunks"].find_one({})
    assert not bytes(chunk["data"]).startswith(b"%PDF")


async def test_user_isolation_and_delete(
    app_client: httpx.AsyncClient, other_client: httpx.AsyncClient, ravi: str
) -> None:
    doc = (await upload(app_client, "ravi_resume.pdf")).json()
    assert (await other_client.get("/api/v1/documents")).json() == []
    assert (await other_client.delete(f"/api/v1/documents/{doc['id']}")).status_code == 404
    assert (await app_client.delete(f"/api/v1/documents/{doc['id']}")).status_code == 204
    assert (await app_client.get("/api/v1/documents")).json() == []


async def test_upload_requires_auth(app_client: httpx.AsyncClient) -> None:
    assert (await upload(app_client, "ravi_resume.pdf")).status_code == 401


async def test_linkedin_url_is_validated_and_stored(
    app_client: httpx.AsyncClient, ravi: str
) -> None:
    r = await app_client.put(
        "/api/v1/profile/linkedin-url", json={"url": "linkedin.com/in/ravi-menon-example"}
    )
    assert r.status_code == 200
    assert r.json() == {"url": "https://linkedin.com/in/ravi-menon-example"}
    bad = await app_client.put(
        "/api/v1/profile/linkedin-url", json={"url": "https://evil.example/in/x"}
    )
    assert bad.status_code == 422
