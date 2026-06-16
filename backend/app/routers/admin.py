"""Admin router for ingestion and administrative operations."""

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlmodel.ext.asyncio.session import AsyncSession

from app.database import get_session
from app.services.rag import ingest_document

router = APIRouter(prefix="/api/v1/admin", tags=["admin"])


@router.post("/ingest")
async def admin_ingest(
    file: UploadFile = File(...),
    session: AsyncSession = Depends(get_session)
):
    """Uploads and ingests a document (PDF, MD, or TXT) into the Local RAG Engine."""
    filename = file.filename or ""
    if not (filename.lower().endswith(".pdf") or 
            filename.lower().endswith(".md") or 
            filename.lower().endswith(".txt")):
        raise HTTPException(
            status_code=400,
            detail="Unsupported file format. Only .pdf, .md, and .txt files are allowed."
        )

    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")

    try:
        doc = await ingest_document(session=session, filename=filename, file_bytes=content)
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"An error occurred during ingestion: {str(e)}"
        )

    return {
        "status": "success",
        "document_id": doc.id,
        "filename": doc.filename,
        "message": f"Successfully ingested document '{filename}'."
    }
