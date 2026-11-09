from __future__ import annotations

import io
from pathlib import Path
from fastapi.testclient import TestClient

from app.routers.documents import process_document_pipeline


def _auth_token(client: TestClient, email: str = "doc.user@aegis.com") -> str:
    res = client.post(
        "/api/auth/register",
        json={
            "email": email,
            "password": "Password1234",
            "full_name": "Document Safety Officer",
        },
    )
    if res.status_code == 201:
        return res.json()["access_token"]
    login = client.post(
        "/api/auth/login",
        json={"email": email, "password": "Password1234"},
    )
    return login.json()["access_token"]


def test_document_lifecycle_and_extraction(client: TestClient):
    token = _auth_token(client, "officer1@aegis.com")
    headers = {"Authorization": f"Bearer {token}"}

    # 1. Upload TXT safety policy
    txt_content = (
        "ZONE A SAFETY PROTOCOL\n"
        "All workers must wear high-visibility vests and hard hats in Zone A at all times.\n"
        "Hazard warning: Slippery surface near chemical vat 4.\n"
        "Emergency procedure: In case of chemical leak, evacuate immediately to Assembly Point C.\n"
    ).encode("utf-8")

    # 2. Upload CSV inspection findings
    csv_content = (
        "Item,Location,Hazard_Type,Severity,Action_Required\n"
        "1,Zone A,Slippery floor,High,Clean immediately\n"
        "2,Zone B,Missing helmet on scaffold,Critical,Issue warning and enforce hardhat\n"
    ).encode("utf-8")

    upload_res = client.post(
        "/api/documents/upload",
        headers=headers,
        files=[
            ("files", ("zone_a_policy.txt", txt_content, "text/plain")),
            ("files", ("safety_audit.csv", csv_content, "text/csv")),
        ],
    )
    assert upload_res.status_code == 201
    docs = upload_res.json()
    assert len(docs) == 2
    txt_doc_id = docs[0]["id"]
    csv_doc_id = docs[1]["id"]

    # Process documents synchronously for test verification
    process_document_pipeline(txt_doc_id)
    process_document_pipeline(csv_doc_id)

    # 3. Verify Document List
    list_res = client.get("/api/documents", headers=headers)
    assert list_res.status_code == 200
    listed_ids = [d["id"] for d in list_res.json()]
    assert txt_doc_id in listed_ids
    assert csv_doc_id in listed_ids

    # 4. Verify Document Preview & Page Preservation
    preview = client.get(f"/api/documents/{txt_doc_id}/preview", headers=headers)
    assert preview.status_code == 200
    p_data = preview.json()
    assert p_data["document"]["status"] == "processed"
    assert len(p_data["pages"]) >= 1
    assert "Zone A" in p_data["pages"][0]["text"]

    # 5. Verify Safety Extractions
    extractions = client.get(f"/api/documents/{txt_doc_id}/extractions", headers=headers)
    assert extractions.status_code == 200
    extracted_items = extractions.json()
    assert len(extracted_items) >= 2
    categories = {item["category"] for item in extracted_items}
    assert any(c in categories for c in ["ppe_requirements", "safety_rules", "workplace_hazards", "emergency_procedures"])

    # 6. Verify Semantic Search
    search_res = client.post(
        "/api/knowledge/search",
        headers=headers,
        json={"query": "What PPE is required in Zone A?", "limit": 5},
    )
    assert search_res.status_code == 200
    search_body = search_res.json()
    assert len(search_body["results"]) >= 1
    doc_names = [h["document_name"] for h in search_body["results"]]
    assert "zone_a_policy.txt" in doc_names
    assert any("vest" in h["passage"].lower() or "hard hat" in h["passage"].lower() for h in search_body["results"])
    assert search_body["results"][0]["score"] > 0
    assert len(search_body["answer"]) > 10

    # 7. Verify Emergency Search
    search_em = client.post(
        "/api/knowledge/search",
        headers=headers,
        json={"query": "chemical leak emergency procedure", "limit": 5},
    )
    assert search_em.status_code == 200
    search_em_body = search_em.json()
    assert len(search_em_body["results"]) >= 1
    assert "evacuate" in search_em_body["results"][0]["passage"].lower()

    # 8. Verify Knowledge Stats
    stats = client.get("/api/knowledge/stats", headers=headers).json()
    assert stats["total_documents"] >= 2
    assert stats["processed_documents"] >= 2
    assert stats["extraction_count"] >= 2
    assert stats["search_queries"] >= 2

    # 9. Verify User Permission Isolation
    token2 = _auth_token(client, "officer2@aegis.com")
    headers2 = {"Authorization": f"Bearer {token2}"}

    # Officer 2 cannot access Officer 1's document
    assert client.get(f"/api/documents/{txt_doc_id}", headers=headers2).status_code == 404
    assert client.get(f"/api/documents/{txt_doc_id}/preview", headers=headers2).status_code == 404
    assert client.delete(f"/api/documents/{txt_doc_id}", headers=headers2).status_code == 404

    # 10. Delete Document
    del_res = client.delete(f"/api/documents/{txt_doc_id}", headers=headers)
    assert del_res.status_code == 200
    assert client.get(f"/api/documents/{txt_doc_id}", headers=headers).status_code == 404


def test_knowledge_base_qa_required_questions(client: TestClient):
    token = _auth_token(client, "safety_qa@aegis.com")
    headers = {"Authorization": f"Bearer {token}"}

    sample_pdf = Path("backend/data/documents/3ca202a3-9460-4f2d-9b44-d098729ae96f.pdf")
    assert sample_pdf.is_file(), "Sample policy PDF file must exist"

    pdf_bytes = sample_pdf.read_bytes()
    upload_res = client.post(
        "/api/documents/upload",
        headers=headers,
        files=[
            ("files", ("Aegis_Sight_Sample_Workplace_Safety_Policy.pdf", pdf_bytes, "application/pdf")),
        ],
    )
    assert upload_res.status_code == 201
    doc_id = upload_res.json()[0]["id"]
    process_document_pipeline(doc_id)

    # 1. Question: What PPE is required in Zone A?
    res_zone_a = client.post(
        "/api/knowledge/search",
        headers=headers,
        json={"query": "What PPE is required in Zone A?", "limit": 5},
    )
    assert res_zone_a.status_code == 200
    data_zone_a = res_zone_a.json()
    assert data_zone_a["answer"] == "Workers entering Zone A must wear a certified safety helmet, high-visibility vest and protective safety shoes."
    assert "must not be used." not in data_zone_a["answer"]
    assert len(data_zone_a["results"]) >= 1
    assert data_zone_a["results"][0]["document_name"] == "Aegis_Sight_Sample_Workplace_Safety_Policy.pdf"
    assert data_zone_a["results"][0]["page_number"] in (1, 2)

    # Regression check: What PPE is mandatory in Zone A?
    res_zone_a_mand = client.post(
        "/api/knowledge/search",
        headers=headers,
        json={"query": "What PPE is mandatory in Zone A?", "limit": 5},
    )
    assert res_zone_a_mand.status_code == 200
    assert res_zone_a_mand.json()["answer"] == "Workers entering Zone A must wear a certified safety helmet, high-visibility vest and protective safety shoes."

    # 2. Question: What PPE is required in the grinding area?
    res_grind = client.post(
        "/api/knowledge/search",
        headers=headers,
        json={"query": "What PPE is required in the grinding area?", "limit": 5},
    )
    assert res_grind.status_code == 200
    data_grind = res_grind.json()
    assert data_grind["answer"] == "Workers must wear the standard production-floor PPE, impact-rated safety goggles and suitable hearing protection."
    assert len(data_grind["results"]) >= 1
    assert data_grind["results"][0]["document_name"] == "Aegis_Sight_Sample_Workplace_Safety_Policy.pdf"

    # 3. Question: What PPE is required when handling chemicals?
    res_chem = client.post(
        "/api/knowledge/search",
        headers=headers,
        json={"query": "What PPE is required when handling chemicals?", "limit": 5},
    )
    assert res_chem.status_code == 200
    data_chem = res_chem.json()
    assert "chemical-resistant gloves" in data_chem["answer"].lower()
    assert "splash-resistant goggles" in data_chem["answer"].lower()
    assert len(data_chem["results"]) >= 1
    assert data_chem["results"][0]["document_name"] == "Aegis_Sight_Sample_Workplace_Safety_Policy.pdf"

    # 4. Question: What corrective action is required for INS-014?
    res_ins = client.post(
        "/api/knowledge/search",
        headers=headers,
        json={"query": "What corrective action is required for INS-014?", "limit": 5},
    )
    assert res_ins.status_code == 200
    data_ins = res_ins.json()
    assert data_ins["answer"] == "Stop the grinding task and provide approved goggles before work resumes."
    assert len(data_ins["results"]) >= 1
    assert data_ins["results"][0]["document_name"] == "Aegis_Sight_Sample_Workplace_Safety_Policy.pdf"
    assert data_ins["results"][0]["page_number"] == 2

    # 5. Question: What should workers do during a fire emergency?
    res_fire = client.post(
        "/api/knowledge/search",
        headers=headers,
        json={"query": "What should workers do during a fire emergency?", "limit": 5},
    )
    assert res_fire.status_code == 200
    data_fire = res_fire.json()
    assert "raise the alarm" in data_fire["answer"].lower()
    assert "assembly point" in data_fire["answer"].lower()
    assert len(data_fire["results"]) >= 1
    assert data_fire["results"][0]["document_name"] == "Aegis_Sight_Sample_Workplace_Safety_Policy.pdf"
    assert data_fire["results"][0]["page_number"] == 2

    # 6. Negative test: No supporting information found
    res_negative = client.post(
        "/api/knowledge/search",
        headers=headers,
        json={"query": "What is the company stock price?", "limit": 5},
    )
    assert res_negative.status_code == 200
    data_negative = res_negative.json()
    assert data_negative["answer"] == "No supporting information found in the uploaded documents."
    assert data_negative["results"] == []
