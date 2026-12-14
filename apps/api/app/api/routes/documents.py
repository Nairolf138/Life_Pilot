"""Routes documents de l'API Life Pilot."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import (
    APIRouter,
    Body,
    Depends,
    File,
    Form,
    Query,
    Response,
    UploadFile,
    status,
)

from app.schemas.document import (
    DocumentExtractRequest,
    DocumentResponse,
    DocumentTransactionLink,
    DocumentUpdate,
    DocumentUploadResponse,
)
from app.services.auth_service import AuthenticatedUser, get_current_user
from app.services.document_service import DocumentService, get_document_service
from app.services.storage_service import MAX_DOCUMENT_REQUEST_BYTES

router = APIRouter(prefix="/documents", tags=["documents"])


@router.get("", response_model=list[DocumentResponse])
async def list_documents(
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    document_service: Annotated[DocumentService, Depends(get_document_service)],
    financial_unmatched: Annotated[
        bool,
        Query(description="Limiter aux documents financiers non rapprochés."),
    ] = False,
) -> list[DocumentResponse]:
    """Liste les documents de l'utilisateur authentifié."""

    return await document_service.list_documents(
        current_user.id,
        filter_name="financial_unmatched" if financial_unmatched else None,
    )


@router.get("/{id}", response_model=DocumentResponse)
async def get_document(
    id: UUID,
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    document_service: Annotated[DocumentService, Depends(get_document_service)],
) -> DocumentResponse:
    """Retourne le détail d'un document de l'utilisateur authentifié."""

    return await document_service.get_document(current_user.id, id)


@router.get("/{id}/download")
async def download_document(
    id: UUID,
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    document_service: Annotated[DocumentService, Depends(get_document_service)],
) -> Response:
    """Télécharge un document privé après authentification et contrôle d'accès."""

    downloaded_file = await document_service.download_document(current_user.id, id)
    return Response(
        content=downloaded_file.content,
        media_type=downloaded_file.mime_type or "application/octet-stream",
        headers={
            "Cache-Control": "no-store",
            "Content-Disposition": f'attachment; filename="{id}"',
            "Content-Length": str(downloaded_file.file_size),
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.post(
    "/upload",
    response_model=DocumentUploadResponse,
    status_code=status.HTTP_201_CREATED,
    max_body_size=MAX_DOCUMENT_REQUEST_BYTES,
    form_limits={"max_files": 1},
)
async def upload_document(
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    document_service: Annotated[DocumentService, Depends(get_document_service)],
    file: Annotated[UploadFile, File(description="Fichier document à stocker.")],
    document_type: Annotated[str, Form(description="Type métier du document.")],
    title: Annotated[str | None, Form(description="Titre lisible du document.")] = None,
) -> DocumentUploadResponse:
    """Téléverse un document avec déduplication par hash de fichier."""

    return await document_service.upload_document(
        current_user.id,
        file=file,
        document_type=document_type,
        title=title,
    )


@router.post("/{id}/extract", response_model=DocumentResponse)
async def extract_document(
    id: UUID,
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    document_service: Annotated[DocumentService, Depends(get_document_service)],
    payload: Annotated[
        DocumentExtractRequest | None,
        Body(description="Résultat OCR optionnel à enregistrer."),
    ] = None,
) -> DocumentResponse:
    """Enregistre ou déclenche le statut d'extraction d'un document."""

    return await document_service.extract_document(
        current_user.id, id, payload or DocumentExtractRequest()
    )


@router.post("/{id}/link-transaction", response_model=DocumentResponse)
async def link_document_transaction(
    id: UUID,
    payload: DocumentTransactionLink,
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    document_service: Annotated[DocumentService, Depends(get_document_service)],
) -> DocumentResponse:
    """Lie un document à une transaction de l'utilisateur authentifié."""

    return await document_service.link_transaction(current_user.id, id, payload)


@router.patch("/{id}", response_model=DocumentResponse)
async def update_document(
    id: UUID,
    payload: DocumentUpdate,
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    document_service: Annotated[DocumentService, Depends(get_document_service)],
) -> DocumentResponse:
    """Met à jour les métadonnées d'un document."""

    return await document_service.update_document(current_user.id, id, payload)
