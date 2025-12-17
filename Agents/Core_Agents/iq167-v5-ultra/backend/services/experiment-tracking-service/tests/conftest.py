"""
IQ-167 V5.0 ULTRA - Experiment Tracking Service
Test Configuration and Fixtures.
"""

import asyncio
import pytest
import pytest_asyncio
from typing import AsyncGenerator, Dict, Any
from uuid import uuid4

from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker

from main import app
from database import Base, get_db
from config import settings


# Test database URL
TEST_DATABASE_URL = settings.DATABASE_URL.replace(
    "/iq167_experiments", "/iq167_experiments_test"
)

# Create test engine
test_engine = create_async_engine(TEST_DATABASE_URL, echo=False)
test_session = async_sessionmaker(
    test_engine,
    class_=AsyncSession,
    expire_on_commit=False
)


@pytest.fixture(scope="session")
def event_loop():
    """Create event loop for tests."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest_asyncio.fixture
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    """Create test database session."""
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    
    async with test_session() as session:
        yield session
    
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


@pytest_asyncio.fixture
async def client(db_session: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    """Create test client."""
    async def override_get_db():
        yield db_session
    
    app.dependency_overrides[get_db] = override_get_db
    
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
    
    app.dependency_overrides.clear()


@pytest.fixture
def sample_project_data() -> Dict[str, Any]:
    """Sample project data."""
    return {
        "name": f"test-project-{uuid4().hex[:8]}",
        "description": "Test project for experiments",
        "owner": "test-user",
        "team": "ml-team",
        "tags": ["test", "development"]
    }


@pytest.fixture
def sample_experiment_data() -> Dict[str, Any]:
    """Sample experiment data."""
    return {
        "name": f"test-experiment-{uuid4().hex[:8]}",
        "description": "Test experiment",
        "experiment_type": "training",
        "hypothesis": "Model will converge",
        "objective_metric": "loss",
        "objective_direction": "minimize",
        "owner": "test-user",
        "tags": ["test"]
    }


@pytest.fixture
def sample_run_data() -> Dict[str, Any]:
    """Sample run data."""
    return {
        "run_name": f"test-run-{uuid4().hex[:8]}",
        "source_type": "script",
        "source_name": "train.py",
        "user_id": "test-user",
        "user_name": "Test User",
        "git_commit": "abc123",
        "git_branch": "main",
        "python_version": "3.11.0",
        "tags": ["test"]
    }


@pytest.fixture
def sample_study_data() -> Dict[str, Any]:
    """Sample hyperparameter study data."""
    return {
        "name": f"test-study-{uuid4().hex[:8]}",
        "description": "Test hyperparameter study",
        "objective_metric": "val_loss",
        "direction": "minimize",
        "search_algorithm": "bayesian",
        "search_space": {
            "learning_rate": {
                "type": "float",
                "low": 1e-5,
                "high": 1e-2,
                "log_scale": True
            },
            "batch_size": {
                "type": "categorical",
                "choices": [16, 32, 64, 128]
            },
            "dropout": {
                "type": "float",
                "low": 0.0,
                "high": 0.5
            }
        },
        "max_trials": 50,
        "max_concurrent_trials": 5
    }


@pytest.fixture
def sample_metrics() -> Dict[str, float]:
    """Sample metrics."""
    return {
        "loss": 0.5,
        "accuracy": 0.85,
        "val_loss": 0.55,
        "val_accuracy": 0.82
    }


@pytest.fixture
def sample_parameters() -> Dict[str, Any]:
    """Sample parameters."""
    return {
        "learning_rate": 0.001,
        "batch_size": 32,
        "epochs": 100,
        "optimizer": "adam",
        "hidden_size": 256
    }
