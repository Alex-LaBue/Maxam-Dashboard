"""
IQ-167 V5.0 ULTRA - ML Training Service Tests
Pytest configuration and fixtures.
"""

import asyncio
import os
from typing import AsyncGenerator, Generator
from uuid import uuid4

import pytest
import pytest_asyncio
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy.pool import NullPool

# Set test environment
os.environ["TESTING"] = "true"
os.environ["DATABASE_URL"] = "postgresql+asyncpg://postgres:postgres@localhost:5439/iq167_ml_test"
os.environ["REDIS_URL"] = "redis://localhost:6389/15"

from main import app
from database import Base, get_db
from models import *


# Test database URL
TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+asyncpg://postgres:postgres@localhost:5439/iq167_ml_test"
)

# Create test engine
test_engine = create_async_engine(
    TEST_DATABASE_URL,
    poolclass=NullPool,
    echo=False
)

# Create test session factory
TestSessionLocal = async_sessionmaker(
    bind=test_engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False
)


@pytest.fixture(scope="session")
def event_loop() -> Generator:
    """Create event loop for session scope."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest_asyncio.fixture(scope="function")
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    """Create a fresh database session for each test."""
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    
    async with TestSessionLocal() as session:
        yield session
        await session.rollback()
    
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


@pytest_asyncio.fixture(scope="function")
async def client(db_session: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    """Create test client with database override."""
    
    async def override_get_db():
        yield db_session
    
    app.dependency_overrides[get_db] = override_get_db
    
    async with AsyncClient(app=app, base_url="http://test") as ac:
        yield ac
    
    app.dependency_overrides.clear()


@pytest.fixture
def sample_experiment_data():
    """Sample experiment data."""
    return {
        "name": "test-experiment",
        "description": "Test experiment",
        "agent_type": "sentiment",
        "model_type": "transformer",
        "config": {
            "epochs": 10,
            "batch_size": 32,
            "learning_rate": 0.001
        },
        "tags": ["test", "ci"]
    }


@pytest.fixture
def sample_model_data():
    """Sample model data."""
    return {
        "name": "test-model",
        "agent_type": "sentiment",
        "framework": "pytorch",
        "description": "Test model",
        "hyperparameters": {
            "hidden_size": 256,
            "num_layers": 4
        }
    }


@pytest.fixture
def sample_training_run_data():
    """Sample training run data."""
    return {
        "name": "test-run",
        "config": {
            "epochs": 5,
            "batch_size": 64,
            "optimizer": "adam"
        }
    }


@pytest.fixture
def sample_pipeline_data():
    """Sample pipeline data."""
    return {
        "name": "test-pipeline",
        "agent_type": "sentiment",
        "description": "Test training pipeline",
        "stages": [
            {
                "name": "data_prep",
                "stage_type": "data_prep",
                "config": {"sources": ["twitter"]}
            },
            {
                "name": "training",
                "stage_type": "training",
                "config": {"epochs": 10}
            },
            {
                "name": "evaluation",
                "stage_type": "evaluation",
                "config": {"metrics": ["accuracy"]}
            }
        ]
    }


@pytest.fixture
def sample_hpo_study_data():
    """Sample HPO study data."""
    return {
        "name": "test-hpo-study",
        "agent_type": "sentiment",
        "model_type": "transformer",
        "objective_metric": "validation_loss",
        "direction": "minimize",
        "search_space": [
            {"name": "learning_rate", "param_type": "loguniform", "low": 1e-5, "high": 1e-2},
            {"name": "hidden_size", "param_type": "categorical", "choices": [128, 256, 512]},
            {"name": "num_layers", "param_type": "int", "low": 2, "high": 8}
        ],
        "n_trials": 20
    }


@pytest.fixture
def sample_dataset_data():
    """Sample dataset data."""
    return {
        "name": "test-dataset",
        "agent_type": "sentiment",
        "data_type": "text",
        "source": "api",
        "schema_definition": {
            "timestamp": "datetime",
            "text": "string",
            "label": "int"
        },
        "tags": ["test"]
    }


@pytest.fixture
def sample_evaluation_data():
    """Sample evaluation data."""
    return {
        "name": "test-evaluation",
        "config": {
            "metrics": ["accuracy", "f1", "precision", "recall"],
            "test_size": 0.2
        }
    }
