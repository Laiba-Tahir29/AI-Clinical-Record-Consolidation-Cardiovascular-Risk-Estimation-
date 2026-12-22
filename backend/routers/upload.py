import os
import re
import shutil
import uuid
from typing import Optional
from fastapi import APIRouter, UploadFile, File, HTTPException
from ..models.schemas import UploadResponse

router = APIRouter(tags=["Document Ingestion"])

UPLOAD_DIR = os.path.join(os.path.dirname(__file__), "..", "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)

# In-memory mapping from patient_id to stored file path
PATIENT_FILE_REGISTRY = {}

# Filename words that identify the bundled demo patients
DEMO_PATIENT_KEYWORDS = {
    "PT-1204": {"1204", "medium", "wright"},
    "PT-22105": {"22105", "low", "sanchez"},
    "PT-8821": {"8821", "caldwell"},
}


def _demo_patient_id(filename: str) -> Optional[str]:
    """Return the demo patient named by a whole word in the filename, if any."""
    words = set(re.split(r"[^a-z0-9]+", filename.lower()))
    for patient_id, keywords in DEMO_PATIENT_KEYWORDS.items():
        if words & keywords:
            return patient_id
    return None


@router.post("/upload", response_model=UploadResponse, summary="Upload patient multi-report PDF")
async def upload_pdf(file: UploadFile = File(...)):
    """
    Accepts a multi-report clinical PDF, saves it to the local storage,
    and returns a patient_id for subsequent pipeline analysis.
    """
    if not file.filename:
        raise HTTPException(status_code=400, detail="No file provided")

    filename = file.filename.lower()
    if not filename.endswith(".pdf") and file.content_type != "application/pdf":
        raise HTTPException(status_code=400, detail="Only PDF documents are supported for clinical ingestion.")

    # Demo files map to preset patients; every other upload gets its own ID
    patient_id = _demo_patient_id(filename) or f"PT-{uuid.uuid4().hex[:6].upper()}"

    # Save uploaded file safely
    base_name = os.path.basename(file.filename)
    safe_filename = f"{patient_id}_{base_name}"
    saved_path = os.path.join(UPLOAD_DIR, safe_filename)

    try:
        with open(saved_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
        PATIENT_FILE_REGISTRY[patient_id] = saved_path
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to save document: {str(e)}")

    # Persist patient row to Supabase if configured
    try:
        from ..services.supabase_client import persist_patient_on_upload
        persist_patient_on_upload(patient_id=patient_id, name=f"Patient {patient_id}")
    except Exception as e:
        print(f"[Supabase Notice] Background patient sync: {e}")

    return UploadResponse(patient_id=patient_id)
