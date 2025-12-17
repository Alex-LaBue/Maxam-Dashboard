"""
IQ-167 V5.0 ULTRA - ML Training Service
Datasets Router - Training dataset management and versioning
"""

import logging
from datetime import datetime
from typing import List, Optional, Dict, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File, BackgroundTasks
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from services.dataset_service import dataset_service

logger = logging.getLogger(__name__)
router = APIRouter()


# ============================================================
# Schemas
# ============================================================

class DatasetCreate(BaseModel):
    """Create a new dataset."""
    name: str = Field(..., min_length=1, max_length=255, description="Dataset name")
    description: Optional[str] = Field(None)
    agent_type: str = Field(..., description="Agent type this dataset is for")
    data_type: str = Field(..., description="Type: tabular, time_series, text, images")
    source: str = Field(..., description="Data source: api, file, database, streaming")
    schema_definition: Optional[Dict[str, Any]] = Field(None, description="Column schema")
    tags: List[str] = Field(default_factory=list, description="Tags for categorization")
    config: Dict[str, Any] = Field(default_factory=dict, description="Dataset configuration")


class DatasetUpdate(BaseModel):
    """Update dataset."""
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = None
    tags: Optional[List[str]] = None
    config: Optional[Dict[str, Any]] = None
    is_active: Optional[bool] = None


class DatasetVersionCreate(BaseModel):
    """Create a new dataset version."""
    description: Optional[str] = None
    source_query: Optional[str] = Field(None, description="Query to fetch data")
    preprocessing_steps: List[Dict[str, Any]] = Field(default_factory=list)
    split_config: Optional[Dict[str, Any]] = Field(None, description="Train/val/test split config")


class DataCollectionConfig(BaseModel):
    """Data collection configuration."""
    sources: List[str] = Field(..., description="Data sources to collect from")
    start_date: datetime = Field(..., description="Collection start date")
    end_date: datetime = Field(..., description="Collection end date")
    assets: Optional[List[str]] = Field(None, description="Assets to collect")
    timeframe: Optional[str] = Field("1h", description="Data timeframe")
    include_features: Optional[List[str]] = Field(None, description="Features to include")


class DatasetResponse(BaseModel):
    """Dataset response."""
    id: UUID
    name: str
    description: Optional[str]
    agent_type: str
    data_type: str
    source: str
    schema_definition: Optional[Dict[str, Any]]
    tags: List[str]
    config: Dict[str, Any]
    is_active: bool
    current_version: Optional[int]
    total_versions: int
    total_rows: Optional[int]
    total_size_bytes: Optional[int]
    last_updated: Optional[datetime]
    created_at: datetime


class DatasetVersionResponse(BaseModel):
    """Dataset version response."""
    id: UUID
    dataset_id: UUID
    version: int
    description: Optional[str]
    row_count: int
    column_count: int
    size_bytes: int
    checksum: str
    statistics: Dict[str, Any]
    preprocessing_steps: List[Dict[str, Any]]
    split_info: Optional[Dict[str, Any]]
    storage_path: str
    is_current: bool
    created_at: datetime


class DataSplitResponse(BaseModel):
    """Data split information."""
    train_rows: int
    validation_rows: int
    test_rows: int
    train_path: str
    validation_path: str
    test_path: str
    split_date: Optional[datetime]


# ============================================================
# Dataset CRUD Endpoints
# ============================================================

@router.post("", response_model=DatasetResponse, status_code=201)
async def create_dataset(
    dataset: DatasetCreate,
    db: AsyncSession = Depends(get_db)
):
    """Create a new dataset."""
    try:
        result = await dataset_service.create_dataset(
            db=db,
            name=dataset.name,
            description=dataset.description,
            agent_type=dataset.agent_type,
            data_type=dataset.data_type,
            source=dataset.source,
            schema_definition=dataset.schema_definition,
            tags=dataset.tags,
            config=dataset.config
        )
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("", response_model=List[DatasetResponse])
async def list_datasets(
    agent_type: Optional[str] = Query(None),
    data_type: Optional[str] = Query(None),
    tags: Optional[List[str]] = Query(None),
    is_active: Optional[bool] = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    db: AsyncSession = Depends(get_db)
):
    """List datasets."""
    datasets = await dataset_service.list_datasets(
        db=db,
        agent_type=agent_type,
        data_type=data_type,
        tags=tags,
        is_active=is_active,
        skip=skip,
        limit=limit
    )
    return datasets


@router.get("/{dataset_id}", response_model=DatasetResponse)
async def get_dataset(
    dataset_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Get dataset by ID."""
    dataset = await dataset_service.get_dataset(db, dataset_id)
    if not dataset:
        raise HTTPException(status_code=404, detail="Dataset not found")
    return dataset


@router.put("/{dataset_id}", response_model=DatasetResponse)
async def update_dataset(
    dataset_id: UUID,
    update: DatasetUpdate,
    db: AsyncSession = Depends(get_db)
):
    """Update a dataset."""
    try:
        result = await dataset_service.update_dataset(
            db=db,
            dataset_id=dataset_id,
            **update.dict(exclude_unset=True)
        )
        if not result:
            raise HTTPException(status_code=404, detail="Dataset not found")
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/{dataset_id}", status_code=204)
async def delete_dataset(
    dataset_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Delete a dataset."""
    success = await dataset_service.delete_dataset(db, dataset_id)
    if not success:
        raise HTTPException(status_code=404, detail="Dataset not found")


# ============================================================
# Dataset Version Endpoints
# ============================================================

@router.post("/{dataset_id}/versions", response_model=DatasetVersionResponse, status_code=201)
async def create_dataset_version(
    dataset_id: UUID,
    version: DatasetVersionCreate,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db)
):
    """Create a new version of a dataset."""
    try:
        result = await dataset_service.create_version(
            db=db,
            dataset_id=dataset_id,
            description=version.description,
            source_query=version.source_query,
            preprocessing_steps=version.preprocessing_steps,
            split_config=version.split_config
        )
        
        # Process data in background
        background_tasks.add_task(
            dataset_service.process_version,
            db,
            result["id"]
        )
        
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/{dataset_id}/versions", response_model=List[DatasetVersionResponse])
async def list_dataset_versions(
    dataset_id: UUID,
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db)
):
    """List versions of a dataset."""
    versions = await dataset_service.list_versions(
        db=db,
        dataset_id=dataset_id,
        skip=skip,
        limit=limit
    )
    return versions


@router.get("/{dataset_id}/versions/{version}", response_model=DatasetVersionResponse)
async def get_dataset_version(
    dataset_id: UUID,
    version: int,
    db: AsyncSession = Depends(get_db)
):
    """Get a specific version of a dataset."""
    result = await dataset_service.get_version(db, dataset_id, version)
    if not result:
        raise HTTPException(status_code=404, detail="Dataset version not found")
    return result


@router.post("/{dataset_id}/versions/{version}/set-current")
async def set_current_version(
    dataset_id: UUID,
    version: int,
    db: AsyncSession = Depends(get_db)
):
    """Set a version as the current version."""
    result = await dataset_service.set_current_version(db, dataset_id, version)
    if not result:
        raise HTTPException(status_code=404, detail="Dataset version not found")
    return {"success": True, "message": f"Version {version} set as current"}


@router.get("/{dataset_id}/versions/{version}/diff")
async def diff_versions(
    dataset_id: UUID,
    version: int,
    compare_to: int = Query(..., description="Version to compare against"),
    db: AsyncSession = Depends(get_db)
):
    """Compare two versions of a dataset."""
    diff = await dataset_service.diff_versions(db, dataset_id, version, compare_to)
    if not diff:
        raise HTTPException(status_code=404, detail="One or both versions not found")
    return diff


# ============================================================
# Data Upload/Download Endpoints
# ============================================================

@router.post("/{dataset_id}/upload")
async def upload_data(
    dataset_id: UUID,
    file: UploadFile = File(...),
    create_new_version: bool = Query(True),
    description: Optional[str] = Query(None),
    background_tasks: BackgroundTasks = None,
    db: AsyncSession = Depends(get_db)
):
    """Upload data file to dataset."""
    try:
        # Check file type
        allowed_types = [".csv", ".parquet", ".json", ".jsonl", ".feather"]
        if not any(file.filename.endswith(ext) for ext in allowed_types):
            raise HTTPException(
                status_code=400,
                detail=f"File type not supported. Allowed: {allowed_types}"
            )
        
        result = await dataset_service.upload_data(
            db=db,
            dataset_id=dataset_id,
            file=file,
            create_new_version=create_new_version,
            description=description
        )
        
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/{dataset_id}/download")
async def download_dataset(
    dataset_id: UUID,
    version: Optional[int] = Query(None, description="Specific version to download"),
    format: str = Query("parquet", description="Format: parquet, csv, json"),
    db: AsyncSession = Depends(get_db)
):
    """Download dataset."""
    result = await dataset_service.get_download_url(
        db=db,
        dataset_id=dataset_id,
        version=version,
        format=format
    )
    if not result:
        raise HTTPException(status_code=404, detail="Dataset not found")
    return result


# ============================================================
# Data Collection Endpoints
# ============================================================

@router.post("/{dataset_id}/collect", status_code=202)
async def collect_data(
    dataset_id: UUID,
    config: DataCollectionConfig,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db)
):
    """Collect data from configured sources."""
    try:
        job_id = await dataset_service.start_collection(
            db=db,
            dataset_id=dataset_id,
            config=config.dict()
        )
        
        background_tasks.add_task(
            dataset_service.run_collection,
            db,
            job_id
        )
        
        return {"job_id": job_id, "status": "started", "message": "Data collection started"}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/{dataset_id}/collect/{job_id}")
async def get_collection_status(
    dataset_id: UUID,
    job_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Get data collection job status."""
    status = await dataset_service.get_collection_status(db, dataset_id, job_id)
    if not status:
        raise HTTPException(status_code=404, detail="Collection job not found")
    return status


# ============================================================
# Data Split Endpoints
# ============================================================

@router.post("/{dataset_id}/versions/{version}/split", response_model=DataSplitResponse)
async def create_data_split(
    dataset_id: UUID,
    version: int,
    train_ratio: float = Query(0.7, ge=0.5, le=0.9),
    validation_ratio: float = Query(0.15, ge=0.05, le=0.3),
    test_ratio: float = Query(0.15, ge=0.05, le=0.3),
    stratify_column: Optional[str] = Query(None, description="Column to stratify by"),
    time_column: Optional[str] = Query(None, description="Column for time-based split"),
    shuffle: bool = Query(True),
    random_seed: int = Query(42),
    db: AsyncSession = Depends(get_db)
):
    """Create train/validation/test split."""
    try:
        result = await dataset_service.create_split(
            db=db,
            dataset_id=dataset_id,
            version=version,
            train_ratio=train_ratio,
            validation_ratio=validation_ratio,
            test_ratio=test_ratio,
            stratify_column=stratify_column,
            time_column=time_column,
            shuffle=shuffle,
            random_seed=random_seed
        )
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/{dataset_id}/versions/{version}/split", response_model=DataSplitResponse)
async def get_data_split(
    dataset_id: UUID,
    version: int,
    db: AsyncSession = Depends(get_db)
):
    """Get split information for a dataset version."""
    split = await dataset_service.get_split(db, dataset_id, version)
    if not split:
        raise HTTPException(status_code=404, detail="Split not found")
    return split


# ============================================================
# Data Preview & Statistics Endpoints
# ============================================================

@router.get("/{dataset_id}/preview")
async def preview_dataset(
    dataset_id: UUID,
    version: Optional[int] = Query(None),
    rows: int = Query(100, ge=1, le=1000),
    db: AsyncSession = Depends(get_db)
):
    """Preview dataset rows."""
    preview = await dataset_service.get_preview(
        db=db,
        dataset_id=dataset_id,
        version=version,
        rows=rows
    )
    if not preview:
        raise HTTPException(status_code=404, detail="Dataset not found")
    return preview


@router.get("/{dataset_id}/statistics")
async def get_dataset_statistics(
    dataset_id: UUID,
    version: Optional[int] = Query(None),
    db: AsyncSession = Depends(get_db)
):
    """Get dataset statistics."""
    stats = await dataset_service.get_statistics(
        db=db,
        dataset_id=dataset_id,
        version=version
    )
    if not stats:
        raise HTTPException(status_code=404, detail="Dataset not found")
    return stats


@router.get("/{dataset_id}/schema")
async def get_dataset_schema(
    dataset_id: UUID,
    version: Optional[int] = Query(None),
    db: AsyncSession = Depends(get_db)
):
    """Get dataset schema."""
    schema = await dataset_service.get_schema(
        db=db,
        dataset_id=dataset_id,
        version=version
    )
    if not schema:
        raise HTTPException(status_code=404, detail="Dataset not found")
    return schema


@router.get("/{dataset_id}/quality")
async def get_data_quality(
    dataset_id: UUID,
    version: Optional[int] = Query(None),
    db: AsyncSession = Depends(get_db)
):
    """Get data quality report."""
    quality = await dataset_service.get_quality_report(
        db=db,
        dataset_id=dataset_id,
        version=version
    )
    if not quality:
        raise HTTPException(status_code=404, detail="Dataset not found")
    return quality


# ============================================================
# Data Transformation Endpoints
# ============================================================

@router.post("/{dataset_id}/transform")
async def transform_dataset(
    dataset_id: UUID,
    transformations: List[Dict[str, Any]] = None,
    create_new_version: bool = Query(True),
    background_tasks: BackgroundTasks = None,
    db: AsyncSession = Depends(get_db)
):
    """Apply transformations to dataset."""
    try:
        result = await dataset_service.transform(
            db=db,
            dataset_id=dataset_id,
            transformations=transformations or [],
            create_new_version=create_new_version
        )
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/transformations")
async def list_available_transformations():
    """List available data transformations."""
    transformations = {
        "normalize": {
            "description": "Normalize numeric columns",
            "params": {"columns": "list", "method": "minmax|zscore|robust"}
        },
        "encode_categorical": {
            "description": "Encode categorical columns",
            "params": {"columns": "list", "method": "onehot|label|target"}
        },
        "fill_missing": {
            "description": "Fill missing values",
            "params": {"columns": "list", "method": "mean|median|mode|constant", "value": "any"}
        },
        "drop_columns": {
            "description": "Drop columns",
            "params": {"columns": "list"}
        },
        "rename_columns": {
            "description": "Rename columns",
            "params": {"mapping": "dict"}
        },
        "filter_rows": {
            "description": "Filter rows by condition",
            "params": {"condition": "string"}
        },
        "aggregate": {
            "description": "Aggregate data",
            "params": {"group_by": "list", "aggregations": "dict"}
        },
        "resample": {
            "description": "Resample time series",
            "params": {"timeframe": "string", "method": "ohlc|mean|sum"}
        },
        "lag_features": {
            "description": "Create lag features",
            "params": {"columns": "list", "lags": "list"}
        },
        "rolling_features": {
            "description": "Create rolling window features",
            "params": {"columns": "list", "windows": "list", "functions": "list"}
        },
        "technical_indicators": {
            "description": "Calculate technical indicators",
            "params": {"indicators": "list"}
        }
    }
    return transformations


# ============================================================
# Dataset Templates
# ============================================================

@router.get("/templates")
async def list_dataset_templates():
    """List dataset templates for different agent types."""
    templates = {
        "sentiment_agent": {
            "data_type": "text",
            "schema": {
                "timestamp": "datetime",
                "source": "string",
                "text": "string",
                "asset": "string",
                "label": "int"
            },
            "sources": ["twitter", "reddit", "news", "discord"]
        },
        "technical_agent": {
            "data_type": "time_series",
            "schema": {
                "timestamp": "datetime",
                "asset": "string",
                "open": "float",
                "high": "float",
                "low": "float",
                "close": "float",
                "volume": "float"
            },
            "sources": ["binance", "coinbase", "kraken"]
        },
        "fundamental_agent": {
            "data_type": "tabular",
            "schema": {
                "timestamp": "datetime",
                "protocol": "string",
                "tvl": "float",
                "revenue_24h": "float",
                "users_24h": "int",
                "fees_24h": "float"
            },
            "sources": ["defillama", "dune", "tokenterminal"]
        },
        "liquidity_agent": {
            "data_type": "time_series",
            "schema": {
                "timestamp": "datetime",
                "asset": "string",
                "venue": "string",
                "bid_price": "float",
                "ask_price": "float",
                "bid_size": "float",
                "ask_size": "float",
                "depth_10bps": "float"
            },
            "sources": ["orderbook_snapshots", "trade_data"]
        },
        "risk_agent": {
            "data_type": "time_series",
            "schema": {
                "timestamp": "datetime",
                "asset": "string",
                "returns": "float",
                "volatility": "float",
                "var_95": "float",
                "correlation_btc": "float"
            },
            "sources": ["price_data", "derived_metrics"]
        },
        "portfolio_agent": {
            "data_type": "time_series",
            "schema": {
                "timestamp": "datetime",
                "asset": "string",
                "returns": "float",
                "weight": "float",
                "covariance": "float"
            },
            "sources": ["price_data", "portfolio_snapshots"]
        }
    }
    return templates


@router.post("/from-template/{template_name}", response_model=DatasetResponse, status_code=201)
async def create_from_template(
    template_name: str,
    name: str = Query(..., description="Dataset name"),
    description: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db)
):
    """Create dataset from template."""
    try:
        result = await dataset_service.create_from_template(
            db=db,
            template_name=template_name,
            name=name,
            description=description
        )
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
