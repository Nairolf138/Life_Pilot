"""Parcours synthétique S3 dans le conteneur API du projet Compose de test."""

from hashlib import sha256
from uuid import UUID

import boto3
from botocore import UNSIGNED
from botocore.config import Config
from botocore.exceptions import ClientError
from fastapi import HTTPException

from app.core.config import get_settings
from app.services.storage_service import StorageService

settings = get_settings()
assert settings.storage_backend == "s3"
client = boto3.client(
    "s3",
    endpoint_url=settings.storage_s3_endpoint_url,
    aws_access_key_id=settings.storage_s3_access_key,
    aws_secret_access_key=settings.storage_s3_secret_key,
    region_name=settings.storage_s3_region,
)
client.create_bucket(Bucket=settings.storage_s3_bucket)

storage = StorageService(settings)
owner = UUID(int=1)
sample = b"Document synthetique de test S3 LifePilot\n"
stored = storage.upload_document_bytes(
    user_id=owner,
    document_type="invoice",
    filename="fixture.txt",
    mime_type="text/plain",
    content=sample,
)
assert stored.file_hash == sha256(sample).hexdigest()


def read_document(user_id):
    return storage.download_document_file(
        user_id=user_id,
        document_type="invoice",
        file_path=stored.file_path,
        file_hash=stored.file_hash,
        mime_type=stored.mime_type,
    )


assert read_document(owner).content == sample
try:
    read_document(UUID(int=2))
except HTTPException as error:
    assert error.status_code == 403
else:
    raise AssertionError("Le fichier a été lu par un autre utilisateur")

anonymous = boto3.client(
    "s3",
    endpoint_url=settings.storage_s3_endpoint_url,
    region_name=settings.storage_s3_region,
    config=Config(signature_version=UNSIGNED),
)
try:
    anonymous.get_object(Bucket=settings.storage_s3_bucket, Key=stored.file_path)
except ClientError as error:
    assert error.response["ResponseMetadata"]["HTTPStatusCode"] == 403
else:
    raise AssertionError("Le bucket a autorisé une lecture anonyme")

print("Stockage S3 vérifié : écriture, lecture, empreinte et accès privés")
