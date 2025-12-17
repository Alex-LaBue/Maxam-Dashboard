"""
IQ-167 V5.0 ULTRA - Model Registry Service
Test Configuration and Fixtures.
"""

import asyncio
from datetime import datetime
from typing import AsyncGenerator, Dict, Any
from uuid import uuid4

import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy.pool import NullPool

from main import app
from database import get_db, Base


# Test database URL
TEST_DATABASE_URL = "postgresql+asyncpg://postgres:postgres@localhost:5432/iq167_models_test"


@pytest.fixture(scope="session")
def event_loop():
    """Create event loop for async tests."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest_asyncio.fixture(scope="function")
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    """Create test database session."""
    engine = create_async_engine(
        TEST_DATABASE_URL,
        poolclass=NullPool,
        echo=False
    )
    
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    
    async_session = async_sessionmaker(
        engine,
        class_=AsyncSession,
        expire_on_commit=False
    )
    
    async with async_session() as session:
        yield session
        await session.rollback()
    
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    
    await engine.dispose()


@pytest_asyncio.fixture(scope="function")
async def client(db_session: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    """Create test HTTP client."""
    async def override_get_db():
        yield db_session
    
    app.dependency_overrides[get_db] = override_get_db
    
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
    
    app.dependency_overrides.clear()


# ================================================================
# Sample Data Fixtures
# ================================================================

@pytest.fixture
def sample_model_data() -> Dict[str, Any]:
    """Sample model creation data."""
    return {
        "name": f"test-model-{uuid4().hex[:8]}",
        "description": "Test model for unit tests",
        "framework": "pytorch",
        "model_type": "classifier",
        "agent_type": "sentiment",
        "owner": "test-user",
        "team": "ml-team",
        "tags": ["test", "sentiment"],
        "labels": {"env": "test"},
        "metadata": {"version": "1.0"}
    }


@pytest.fixture
def sample_version_data() -> Dict[str, Any]:
    """Sample version creation data."""
    return {
        "description": "Test version",
        "run_id": "test-run-123",
        "experiment_id": "exp-456",
        "parameters": {"learning_rate": 0.001, "epochs": 100},
        "metrics": {"accuracy": 0.95, "loss": 0.05},
        "tags": ["test"],
        "metadata": {"framework_version": "2.0"}
    }


@pytest.fixture
def sample_deployment_data() -> Dict[str, Any]:
    """Sample deployment creation data."""
    return {
        "name": f"test-deployment-{uuid4().hex[:8]}",
        "description": "Test deployment",
        "target": "kubernetes",
        "environment": "staging",
        "replicas": 2,
        "resources": {
            "cpu_request": "500m",
            "cpu_limit": "2",
            "memory_request": "1Gi",
            "memory_limit": "4Gi"
        },
        "serving_protocol": "rest",
        "batch_size": 32,
        "timeout_ms": 5000
    }


@pytest.fixture
def sample_ab_test_data() -> Dict[str, Any]:
    """Sample A/B test creation data."""
    return {
        "name": f"test-ab-{uuid4().hex[:8]}",
        "description": "Test A/B experiment",
        "primary_metric": "accuracy",
        "secondary_metrics": ["latency_p95_ms", "throughput_qps"],
        "min_sample_size": 1000,
        "confidence_level": 0.95,
        "auto_promote": False
    }


@pytest.fixture
def sample_alert_rule_data() -> Dict[str, Any]:
    """Sample alert rule data."""
    return {
        "name": f"test-alert-{uuid4().hex[:8]}",
        "description": "Test alert rule",
        "metric_name": "error_rate",
        "condition": "gt",
        "threshold": 0.05,
        "window_minutes": 5,
        "severity": "high",
        "notification_channels": ["slack", "email"],
        "is_enabled": True
    }


@pytest.fixture
def sample_serving_config_data() -> Dict[str, Any]:
    """Sample serving config data."""
    return {
        "name": f"test-serving-{uuid4().hex[:8]}",
        "description": "Test serving config",
        "runtime": "triton",
        "protocol": "rest",
        "batch_size": 32,
        "max_batch_latency_ms": 100,
        "timeout_ms": 5000,
        "max_concurrent_requests": 100,
        "enable_batching": True,
        "enable_caching": False
    }


@pytest.fixture
def sample_lineage_data() -> Dict[str, Any]:
    """Sample lineage data."""
    return {
        "source_type": "dataset",
        "source_id": "dataset-123",
        "target_type": "model",
        "relationship_type": "derived_from",
        "metadata": {"version": "1.0"}
    }


@pytest.fixture
def sample_metrics() -> Dict[str, float]:
    """Sample metrics data."""
    return {
        "accuracy": 0.95,
        "precision": 0.94,
        "recall": 0.93,
        "f1_score": 0.935,
        "loss": 0.05,
        "latency_p50_ms": 10.5,
        "latency_p95_ms": 25.3,
        "latency_p99_ms": 45.2
    }
