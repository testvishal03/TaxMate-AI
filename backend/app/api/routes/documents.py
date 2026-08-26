from fastapi import APIRouter, Depends, File, Form, Response, UploadFile, status
from sqlalchemy.orm import Session

from app.api.dependencies.auth import current_user
from app.core.database import get_db
from app.core.config import get_settings
from app.models import DocumentType, User
from app.repositories import DocumentRepository
from app.schemas import DocumentOut, ExtractionOut
from app.services.documents import DocumentProcessingService, DocumentService

router = APIRouter(prefix="/documents", tags=["Documents"])


@router.post("/upload", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
async def upload(file: UploadFile = File(...), document_type: DocumentType = Form(DocumentType.FORM_16), user: User = Depends(current_user), db: Session = Depends(get_db)):
    # Read only one byte beyond the configured limit so oversized uploads do not consume unbounded memory.
    limit = get_settings().max_upload_size_mb * 1024 * 1024
    content = await file.read(limit + 1)
    return DocumentService(db).upload(user.id, file.filename or "document.pdf", file.content_type or "", content, document_type)


@router.get("", response_model=list[DocumentOut])
def list_documents(user: User = Depends(current_user), db: Session = Depends(get_db)): return DocumentRepository(db).for_user(user.id)


@router.get("/{document_id}", response_model=DocumentOut)
def get_document(document_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)): return DocumentService(db).get(document_id, user.id)


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(document_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    DocumentService(db).delete(document_id, user.id); return Response(status_code=204)


@router.post("/{document_id}/process", response_model=DocumentOut)
def process_document(document_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)): return DocumentProcessingService(db).process(document_id, user.id)


@router.get("/{document_id}/extraction", response_model=None)
def extraction(document_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)): return DocumentProcessingService(db).extraction_response(document_id, user.id)
