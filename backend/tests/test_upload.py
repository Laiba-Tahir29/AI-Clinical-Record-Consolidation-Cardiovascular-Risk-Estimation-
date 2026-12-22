"""Tests for how uploads are assigned to demo or generated patient IDs."""

import re

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.routers import upload


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(upload, "UPLOAD_DIR", str(tmp_path))
    monkeypatch.setattr(upload, "PATIENT_FILE_REGISTRY", {})
    monkeypatch.setattr(
        "backend.services.supabase_client.persist_patient_on_upload",
        lambda **kwargs: None,
    )
    app = FastAPI()
    app.include_router(upload.router)
    return TestClient(app)


def upload_as(client, filename):
    response = client.post("/upload", files={"file": (filename, b"%PDF-1.4", "application/pdf")})
    assert response.status_code == 200
    return response.json()["patient_id"]


@pytest.mark.parametrize(
    ("filename", "patient_id"),
    [
        ("Patient_8821_Historical_Cardio_Reports.pdf", "PT-8821"),
        ("Jameson_Wright_FollowUp_Labs_2023.pdf", "PT-1204"),
        ("Sanchez_M_Routine_Cardiology_Summary.pdf", "PT-22105"),
        ("cardio_report_low_risk.pdf", "PT-22105"),
        ("cardio-report-medium-risk.pdf", "PT-1204"),
        ("PT-1204.pdf", "PT-1204"),
    ],
)
def test_demo_files_keep_their_patient_id(client, filename, patient_id):
    assert upload_as(client, filename) == patient_id


@pytest.mark.parametrize(
    "filename",
    ["followup_allowed.pdf", "follow-up.pdf", "blood_flow_study.pdf", "Lowe_labs.pdf", "Cartwright_ECG.pdf", "scan_20120430.pdf"],
)
def test_other_files_get_a_new_patient_id(client, filename):
    first, second = upload_as(client, filename), upload_as(client, filename)

    assert re.fullmatch(r"PT-[0-9A-F]{6}", first)
    assert first != second
