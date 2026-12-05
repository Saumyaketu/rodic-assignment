from datetime import date
from pathlib import Path

from fastapi.testclient import TestClient

from app.auth import create_access_token
from app.database import get_db
from app.main import app
from app.services.retrieval import retrieve_passages
from tests.conftest import create_and_index_doc, create_user, make_text_pdf


def test_access_filter_blocks_restricted_package_at_retrieval(db_session, tmp_path: Path):
    eng_pkg1 = create_user(db_session, "eng1", "engineer", ["PKG-1"])
    eng_pkg2 = create_user(db_session, "eng2", "engineer", ["PKG-2"])
    head_office = create_user(db_session, "ho", "head_office", ["all"])

    p_all = make_text_pdf(
        tmp_path / "general.pdf",
        [["Clause 1.1: Standard embankment compaction density is 1.75 g/cc across project."]],
    )
    p_pkg2 = make_text_pdf(
        tmp_path / "pkg2_secret.pdf",
        [["PKG-2 Toll Plaza at Km 31+200 has 12 FASTag lanes of 3.75m width and INR 4.85 Crore ROB compensation."]],
    )

    create_and_index_doc(db_session, "general-spec", "General Spec", p_all, package="all")
    doc_pkg2 = create_and_index_doc(
        db_session, "mom-pkg2", "MoM PKG-2 Toll Plaza", p_pkg2, doc_type="minutes", package="PKG-2"
    )

    # PKG-1 engineer queries about PKG-2 Toll Plaza -> MUST NOT retrieve doc_pkg2 even in closest_passages!
    res_pkg1 = retrieve_passages(db_session, eng_pkg1, "What is the toll plaza lane width and ROB compensation?")
    all_ids_pkg1 = {p.document_id for p in res_pkg1.passages + res_pkg1.closest_passages}
    assert doc_pkg2.id not in all_ids_pkg1
    assert res_pkg1.is_sufficient is False

    # PKG-2 engineer retrieves it cleanly
    res_pkg2 = retrieve_passages(db_session, eng_pkg2, "What is the toll plaza lane width and ROB compensation?")
    assert res_pkg2.is_sufficient is True
    assert any(p.document_id == doc_pkg2.id for p in res_pkg2.passages)

    # Head office sees everything
    res_ho = retrieve_passages(db_session, head_office, "What is the toll plaza lane width and ROB compensation?")
    assert res_ho.is_sufficient is True
    assert any(p.document_id == doc_pkg2.id for p in res_ho.passages)


def test_pdf_and_render_endpoints_enforce_403_for_unauthorized_engineer(db_session, tmp_path: Path):
    eng_pkg1 = create_user(db_session, "eng1_api", "engineer", ["PKG-1"])
    p_pkg2 = make_text_pdf(tmp_path / "pkg2_api.pdf", [["Restricted PKG-2 Minutes"]])
    doc_pkg2 = create_and_index_doc(
        db_session, "mom-pkg2-api", "MoM PKG-2", p_pkg2, doc_type="minutes", package="PKG-2"
    )

    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    try:
        client = TestClient(app)
        tok = create_access_token(eng_pkg1)
        headers = {"Authorization": f"Bearer {tok}"}

        # Document listing hides PKG-2 doc
        list_resp = client.get("/api/documents", headers=headers)
        assert list_resp.status_code == 200
        assert all(d["id"] != doc_pkg2.id for d in list_resp.json())

        # Direct PDF and page render return 403 Forbidden
        pdf_resp = client.get(f"/api/documents/{doc_pkg2.id}/pdf", headers=headers)
        assert pdf_resp.status_code == 403

        render_resp = client.get(f"/api/documents/{doc_pkg2.id}/pages/1/render", headers=headers)
        assert render_resp.status_code == 403
    finally:
        app.dependency_overrides.clear()
