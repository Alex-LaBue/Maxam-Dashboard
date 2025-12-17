"""
IQ-167 V5.0 ULTRA - Feature Store Service
Service layer tests.
"""

import pytest
from datetime import datetime, timedelta
from uuid import uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from services.feature_service import FeatureService
from services.transformation_service import TransformationService
from services.statistics_service import StatisticsService
from services.lineage_service import LineageService
from services.materialization_service import MaterializationService


# ============================================================
# Feature Service Tests
# ============================================================

class TestFeatureService:
    """Test FeatureService."""
    
    @pytest.mark.asyncio
    async def test_create_feature(self, db_session: AsyncSession, sample_feature_data):
        """Test creating a feature."""
        service = FeatureService(db_session)
        
        feature = await service.create_feature(
            name=sample_feature_data["name"],
            dtype=sample_feature_data["dtype"],
            entity_type=sample_feature_data["entity_type"],
            description=sample_feature_data.get("description"),
            agent_type=sample_feature_data.get("agent_type"),
            owner=sample_feature_data.get("owner"),
            tags=sample_feature_data.get("tags", [])
        )
        
        assert feature is not None
        assert feature.name == sample_feature_data["name"]
        assert feature.dtype == sample_feature_data["dtype"]
        assert feature.is_active is True
    
    @pytest.mark.asyncio
    async def test_get_feature_by_name(self, db_session: AsyncSession, sample_feature_data):
        """Test getting a feature by name."""
        service = FeatureService(db_session)
        
        # Create feature
        await service.create_feature(
            name=sample_feature_data["name"],
            dtype=sample_feature_data["dtype"],
            entity_type=sample_feature_data["entity_type"]
        )
        
        # Get by name
        feature = await service.get_feature_by_name(sample_feature_data["name"])
        assert feature is not None
        assert feature.name == sample_feature_data["name"]
    
    @pytest.mark.asyncio
    async def test_list_features_by_agent(self, db_session: AsyncSession, sample_feature_data):
        """Test listing features by agent type."""
        service = FeatureService(db_session)
        
        # Create feature
        await service.create_feature(
            name=sample_feature_data["name"],
            dtype=sample_feature_data["dtype"],
            entity_type=sample_feature_data["entity_type"],
            agent_type="technical"
        )
        
        # List by agent type
        features = await service.list_features(agent_type="technical")
        assert len(features) >= 1
        assert all(f.agent_type == "technical" for f in features)


# ============================================================
# Transformation Service Tests
# ============================================================

class TestTransformationService:
    """Test TransformationService."""
    
    @pytest.mark.asyncio
    async def test_get_builtin_transformations(self, db_session: AsyncSession):
        """Test getting built-in transformations."""
        service = TransformationService(db_session)
        
        builtins = service.get_builtin_transformations()
        assert len(builtins) > 0
        assert "normalize_zscore" in builtins
        assert "rolling_mean" in builtins
    
    @pytest.mark.asyncio
    async def test_create_transformation(self, db_session: AsyncSession, sample_transformation_data):
        """Test creating a transformation."""
        service = TransformationService(db_session)
        
        transformation = await service.create_transformation(
            name=sample_transformation_data["name"],
            transform_type=sample_transformation_data["transform_type"],
            input_features=sample_transformation_data["input_features"],
            output_features=sample_transformation_data["output_features"],
            config=sample_transformation_data.get("config"),
            description=sample_transformation_data.get("description")
        )
        
        assert transformation is not None
        assert transformation.name == sample_transformation_data["name"]
    
    @pytest.mark.asyncio
    async def test_normalize_zscore(self, db_session: AsyncSession, sample_numeric_values):
        """Test z-score normalization."""
        from services.transformation_service import normalize_zscore
        
        mean = sum(sample_numeric_values) / len(sample_numeric_values)
        variance = sum((x - mean) ** 2 for x in sample_numeric_values) / len(sample_numeric_values)
        std = variance ** 0.5
        
        normalized = normalize_zscore(sample_numeric_values, mean, std)
        
        # Check mean is approximately 0
        norm_mean = sum(normalized) / len(normalized)
        assert abs(norm_mean) < 0.0001
    
    @pytest.mark.asyncio
    async def test_rolling_mean(self, db_session: AsyncSession, sample_numeric_values):
        """Test rolling mean calculation."""
        from services.transformation_service import rolling_mean
        
        result = rolling_mean(sample_numeric_values, window=3)
        
        # First 2 values should be None
        assert result[0] is None
        assert result[1] is None
        
        # Third value should be mean of first 3
        expected = (10.0 + 20.0 + 30.0) / 3
        assert abs(result[2] - expected) < 0.0001


# ============================================================
# Statistics Service Tests
# ============================================================

class TestStatisticsService:
    """Test StatisticsService."""
    
    @pytest.mark.asyncio
    async def test_compute_numeric_stats(self, db_session: AsyncSession, sample_feature_data, sample_numeric_values):
        """Test computing statistics for numeric features."""
        # Create feature first
        feature_service = FeatureService(db_session)
        feature = await feature_service.create_feature(
            name=sample_feature_data["name"],
            dtype="float64",
            entity_type=sample_feature_data["entity_type"]
        )
        
        stats_service = StatisticsService(db_session)
        
        stats = await stats_service.compute_statistics(
            feature_id=feature.id,
            values=sample_numeric_values,
            window_start=datetime.utcnow() - timedelta(days=1),
            window_end=datetime.utcnow()
        )
        
        assert stats is not None
        assert stats.count == len(sample_numeric_values)
        assert stats.null_count == 0
        assert stats.min_value == 10.0
        assert stats.max_value == 100.0
        assert stats.mean == 55.0  # (10+20+...+100)/10
    
    @pytest.mark.asyncio
    async def test_detect_drift(self, db_session: AsyncSession, sample_feature_data):
        """Test drift detection."""
        # Create feature
        feature_service = FeatureService(db_session)
        feature = await feature_service.create_feature(
            name=sample_feature_data["name"],
            dtype="float64",
            entity_type=sample_feature_data["entity_type"]
        )
        
        stats_service = StatisticsService(db_session)
        
        # Create baseline stats
        baseline_values = [10.0, 20.0, 30.0, 40.0, 50.0]
        baseline_stats = await stats_service.compute_statistics(
            feature_id=feature.id,
            values=baseline_values,
            window_start=datetime.utcnow() - timedelta(days=30),
            window_end=datetime.utcnow() - timedelta(days=7)
        )
        
        # Create current stats with significant shift
        current_values = [100.0, 110.0, 120.0, 130.0, 140.0]
        current_stats = await stats_service.compute_statistics(
            feature_id=feature.id,
            values=current_values,
            window_start=datetime.utcnow() - timedelta(days=7),
            window_end=datetime.utcnow()
        )
        
        # Detect drift
        alert = await stats_service.detect_drift(
            feature_id=feature.id,
            baseline_stats_id=baseline_stats.id,
            current_stats_id=current_stats.id
        )
        
        # Should detect drift due to significant mean shift
        assert alert is not None
        assert alert.drift_type == "mean_shift"


# ============================================================
# Lineage Service Tests
# ============================================================

class TestLineageService:
    """Test LineageService."""
    
    @pytest.mark.asyncio
    async def test_create_lineage(self, db_session: AsyncSession):
        """Test creating lineage record."""
        service = LineageService(db_session)
        
        lineage = await service.create_lineage(
            source_type="data_source",
            source_id=str(uuid4()),
            source_name="market_data",
            target_type="feature",
            target_id=str(uuid4()),
            target_name="price_normalized",
            relationship_type="derived_from",
            description="Price feature derived from market data"
        )
        
        assert lineage is not None
        assert lineage.relationship_type == "derived_from"
    
    @pytest.mark.asyncio
    async def test_get_upstream(self, db_session: AsyncSession):
        """Test getting upstream lineage."""
        service = LineageService(db_session)
        
        # Create lineage chain: source -> mid -> target
        source_id = str(uuid4())
        mid_id = str(uuid4())
        target_id = str(uuid4())
        
        await service.create_lineage(
            source_type="data_source",
            source_id=source_id,
            source_name="source",
            target_type="feature",
            target_id=mid_id,
            target_name="mid_feature",
            relationship_type="derived_from"
        )
        
        await service.create_lineage(
            source_type="feature",
            source_id=mid_id,
            source_name="mid_feature",
            target_type="feature",
            target_id=target_id,
            target_name="target_feature",
            relationship_type="transforms"
        )
        
        # Get upstream of target
        upstream = await service.get_upstream("feature", target_id)
        
        assert len(upstream) >= 2
    
    @pytest.mark.asyncio
    async def test_analyze_impact(self, db_session: AsyncSession):
        """Test impact analysis."""
        service = LineageService(db_session)
        
        # Create lineage
        source_id = str(uuid4())
        feature1_id = str(uuid4())
        feature2_id = str(uuid4())
        
        await service.create_lineage(
            source_type="data_source",
            source_id=source_id,
            source_name="source",
            target_type="feature",
            target_id=feature1_id,
            target_name="feature_1",
            relationship_type="derived_from"
        )
        
        await service.create_lineage(
            source_type="data_source",
            source_id=source_id,
            source_name="source",
            target_type="feature",
            target_id=feature2_id,
            target_name="feature_2",
            relationship_type="derived_from"
        )
        
        # Analyze impact of source change
        impact = await service.analyze_impact("data_source", source_id)
        
        assert impact["total_affected"] >= 2
        assert len(impact["features"]) >= 2


# ============================================================
# Materialization Service Tests
# ============================================================

class TestMaterializationService:
    """Test MaterializationService."""
    
    @pytest.mark.asyncio
    async def test_create_job(self, db_session: AsyncSession):
        """Test creating a materialization job."""
        # First create a feature view
        from models import FeatureView, FeatureSet
        
        feature_set = FeatureSet(
            id=uuid4(),
            name=f"test_set_{uuid4().hex[:8]}",
            entity_type="asset",
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow()
        )
        db_session.add(feature_set)
        await db_session.commit()
        
        feature_view = FeatureView(
            id=uuid4(),
            name=f"test_view_{uuid4().hex[:8]}",
            feature_set_id=feature_set.id,
            entity_columns=["asset_id"],
            online_enabled=True,
            offline_enabled=True,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow()
        )
        db_session.add(feature_view)
        await db_session.commit()
        
        service = MaterializationService(db_session)
        
        job = await service.create_job(
            feature_view_id=feature_view.id,
            target_store="online",
            start_time=datetime.utcnow() - timedelta(days=1),
            end_time=datetime.utcnow()
        )
        
        assert job is not None
        assert job.status == "pending"
        assert job.target_store == "online"
    
    @pytest.mark.asyncio
    async def test_get_materialization_stats(self, db_session: AsyncSession):
        """Test getting materialization statistics."""
        service = MaterializationService(db_session)
        
        stats = await service.get_materialization_stats(days=7)
        
        assert "total_jobs" in stats
        assert "success_rate" in stats
        assert "avg_duration_seconds" in stats
