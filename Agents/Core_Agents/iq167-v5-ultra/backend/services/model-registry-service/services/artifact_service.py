"""
IQ-167 V5.0 ULTRA - Model Registry Service
Artifact Service - Model artifact storage business logic.
"""

import hashlib
import os
from datetime import datetime
from typing import Dict, List, Optional, Any
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, func

from models import ModelVersion, ModelArtifact
from config import settings


class ArtifactService:
    """Service for model artifact operations."""
    
    def __init__(self, db: AsyncSession):
        self.db = db
    
    def compute_checksum(self, data: bytes) -> str:
        """Compute SHA256 checksum."""
        return hashlib.sha256(data).hexdigest()
    
    def get_artifact_type(self, filename: str) -> str:
        """Determine artifact type from filename."""
        ext = os.path.splitext(filename)[1].lower()
        
        type_map = {
            ".pt": "pytorch_model",
            ".pth": "pytorch_model",
            ".bin": "binary_model",
            ".pb": "tensorflow_model",
            ".h5": "keras_model",
            ".keras": "keras_model",
            ".pkl": "sklearn_model",
            ".joblib": "sklearn_model",
            ".onnx": "onnx_model",
            ".json": "config",
            ".yaml": "config",
            ".yml": "config",
            ".safetensors": "safetensors_model",
            ".txt": "text",
            ".md": "documentation",
            ".py": "code"
        }
        
        return type_map.get(ext, "other")
    
    async def store_artifact(
        self,
        version_id: UUID,
        filename: str,
        data: bytes
    ) -> str:
        """Store artifact and return storage URI."""
        storage_path = f"{settings.ARTIFACT_STORAGE_PATH}{version_id}/{filename}"
        
        if settings.ARTIFACT_STORAGE_TYPE == "local":
            local_path = os.path.join(settings.ARTIFACT_LOCAL_PATH, str(version_id))
            os.makedirs(local_path, exist_ok=True)
            file_path = os.path.join(local_path, filename)
            with open(file_path, "wb") as f:
                f.write(data)
            return f"file://{file_path}"
        
        return storage_path
    
    async def retrieve_artifact(self, storage_uri: str) -> bytes:
        """Retrieve artifact from storage."""
        if storage_uri.startswith("file://"):
            file_path = storage_uri[7:]
            with open(file_path, "rb") as f:
                return f.read()
        
        raise ValueError("Cloud storage retrieval not implemented")
    
    async def upload_artifact(
        self,
        version_id: UUID,
        filename: str,
        content: bytes,
        artifact_type: Optional[str] = None,
        content_type: Optional[str] = None,
        metadata: Dict[str, Any] = None
    ) -> ModelArtifact:
        """Upload a model artifact."""
        # Verify version exists
        version_result = await self.db.execute(
            select(ModelVersion).where(ModelVersion.id == version_id)
        )
        version = version_result.scalar_one_or_none()
        
        if not version:
            raise ValueError("Version not found")
        
        size_bytes = len(content)
        
        # Check size limit
        max_size = settings.MAX_MODEL_SIZE_MB * 1024 * 1024
        if size_bytes > max_size:
            raise ValueError(f"File size {size_bytes} exceeds maximum {max_size}")
        
        # Compute checksum
        checksum = self.compute_checksum(content)
        
        # Determine artifact type
        if not artifact_type:
            artifact_type = self.get_artifact_type(filename)
        
        # Store artifact
        storage_uri = await self.store_artifact(version_id, filename, content)
        
        # Create artifact record
        artifact = ModelArtifact(
            id=uuid4(),
            version_id=version_id,
            filename=filename,
            artifact_type=artifact_type,
            size_bytes=size_bytes,
            checksum=checksum,
            storage_uri=storage_uri,
            content_type=content_type,
            metadata=metadata or {},
            created_at=datetime.utcnow()
        )
        
        self.db.add(artifact)
        
        # Update version with artifact info
        version.artifact_uri = storage_uri
        version.artifact_size_bytes = size_bytes
        version.updated_at = datetime.utcnow()
        
        await self.db.commit()
        await self.db.refresh(artifact)
        
        return artifact
    
    async def get_artifact(self, artifact_id: UUID) -> Optional[ModelArtifact]:
        """Get artifact by ID."""
        result = await self.db.execute(
            select(ModelArtifact).where(ModelArtifact.id == artifact_id)
        )
        return result.scalar_one_or_none()
    
    async def list_artifacts(
        self,
        version_id: Optional[UUID] = None,
        artifact_type: Optional[str] = None,
        page: int = 1,
        page_size: int = 50
    ) -> List[ModelArtifact]:
        """List artifacts with filters."""
        query = select(ModelArtifact)
        
        if version_id:
            query = query.where(ModelArtifact.version_id == version_id)
        if artifact_type:
            query = query.where(ModelArtifact.artifact_type == artifact_type)
        
        query = query.order_by(ModelArtifact.created_at.desc())
        query = query.offset((page - 1) * page_size).limit(page_size)
        
        result = await self.db.execute(query)
        return list(result.scalars().all())
    
    async def download_artifact(self, artifact_id: UUID) -> tuple:
        """Download artifact, returns (content, artifact)."""
        artifact = await self.get_artifact(artifact_id)
        if not artifact:
            raise ValueError("Artifact not found")
        
        content = await self.retrieve_artifact(artifact.storage_uri)
        
        # Verify checksum
        if self.compute_checksum(content) != artifact.checksum:
            raise ValueError("Artifact checksum mismatch")
        
        return content, artifact
    
    async def delete_artifact(self, artifact_id: UUID) -> bool:
        """Delete an artifact."""
        artifact = await self.get_artifact(artifact_id)
        if not artifact:
            return False
        
        # Delete from storage (in production)
        # await self.delete_from_storage(artifact.storage_uri)
        
        await self.db.delete(artifact)
        await self.db.commit()
        
        return True
    
    async def get_primary_artifact(self, version_id: UUID) -> Optional[ModelArtifact]:
        """Get primary model artifact for a version."""
        model_types = [
            "pytorch_model", "tensorflow_model", "onnx_model",
            "sklearn_model", "keras_model", "binary_model", "safetensors_model"
        ]
        
        result = await self.db.execute(
            select(ModelArtifact)
            .where(and_(
                ModelArtifact.version_id == version_id,
                ModelArtifact.artifact_type.in_(model_types)
            ))
            .order_by(ModelArtifact.created_at.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()
    
    async def get_artifact_stats(self) -> Dict[str, Any]:
        """Get artifact storage statistics."""
        # Total size
        size_result = await self.db.execute(
            select(func.sum(ModelArtifact.size_bytes), func.count(ModelArtifact.id))
        )
        total_size, total_count = size_result.one()
        
        # By type
        type_result = await self.db.execute(
            select(
                ModelArtifact.artifact_type,
                func.count(ModelArtifact.id),
                func.sum(ModelArtifact.size_bytes)
            ).group_by(ModelArtifact.artifact_type)
        )
        by_type = type_result.all()
        
        return {
            "total_artifacts": total_count or 0,
            "total_size_bytes": total_size or 0,
            "total_size_gb": round((total_size or 0) / (1024 ** 3), 2),
            "by_type": {
                t: {"count": c, "size_bytes": s}
                for t, c, s in by_type
            },
            "storage_type": settings.ARTIFACT_STORAGE_TYPE,
            "storage_path": settings.ARTIFACT_STORAGE_PATH
        }
