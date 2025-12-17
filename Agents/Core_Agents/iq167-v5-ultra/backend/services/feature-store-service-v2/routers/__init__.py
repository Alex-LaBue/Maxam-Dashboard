"""
IQ-167 V5.0 ULTRA - Feature Store Service Routers

All API routers for the feature store service.
"""

from routers import (
    health,
    data_sources,
    feature_groups,
    features,
    transformations,
    feature_views,
    materialization,
    serving,
    statistics,
    entities,
    training_datasets,
    scheduled_jobs
)

__all__ = [
    "health",
    "data_sources",
    "feature_groups",
    "features",
    "transformations",
    "feature_views",
    "materialization",
    "serving",
    "statistics",
    "entities",
    "training_datasets",
    "scheduled_jobs"
]
