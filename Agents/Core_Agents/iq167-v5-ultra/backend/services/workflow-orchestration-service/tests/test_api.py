"""
IQ-167 V5.0 ULTRA - Workflow Orchestration Service API Tests

Comprehensive API endpoint tests.
"""

import pytest
from httpx import AsyncClient


# =============================================================================
# Health Endpoint Tests
# =============================================================================

class TestHealthEndpoints:
    """Test health check endpoints."""
    
    @pytest.mark.asyncio
    async def test_health_check(self, client: AsyncClient):
        """Test main health endpoint."""
        response = await client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert "status" in data
        assert "service" in data
    
    @pytest.mark.asyncio
    async def test_liveness_probe(self, client: AsyncClient):
        """Test liveness probe."""
        response = await client.get("/health/live")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "alive"
    
    @pytest.mark.asyncio
    async def test_readiness_probe(self, client: AsyncClient):
        """Test readiness probe."""
        response = await client.get("/health/ready")
        assert response.status_code == 200
        data = response.json()
        assert "status" in data
    
    @pytest.mark.asyncio
    async def test_startup_probe(self, client: AsyncClient):
        """Test startup probe."""
        response = await client.get("/health/startup")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "started"


# =============================================================================
# Workflow Endpoint Tests
# =============================================================================

class TestWorkflowEndpoints:
    """Test workflow definition endpoints."""
    
    @pytest.mark.asyncio
    async def test_list_workflows(self, client: AsyncClient):
        """Test listing workflows."""
        response = await client.get("/workflows")
        assert response.status_code == 200
        assert isinstance(response.json(), list)
    
    @pytest.mark.asyncio
    async def test_list_workflow_types(self, client: AsyncClient):
        """Test listing workflow types."""
        response = await client.get("/workflows/types")
        assert response.status_code == 200
        data = response.json()
        assert "trading_pipeline" in data
        assert "data_pipeline" in data
    
    @pytest.mark.asyncio
    async def test_list_policies(self, client: AsyncClient):
        """Test listing policies."""
        response = await client.get("/workflows/policies")
        assert response.status_code == 200
        data = response.json()
        assert "concurrency_policies" in data
        assert "retry_strategies" in data
    
    @pytest.mark.asyncio
    async def test_get_workflow_stats(self, client: AsyncClient):
        """Test workflow statistics."""
        response = await client.get("/workflows/stats")
        assert response.status_code == 200
        data = response.json()
        assert "total_workflows" in data
    
    @pytest.mark.asyncio
    async def test_create_workflow(self, client: AsyncClient, sample_workflow):
        """Test creating a workflow."""
        response = await client.post("/workflows", json=sample_workflow)
        assert response.status_code == 201
        data = response.json()
        assert data["name"] == sample_workflow["name"]
        assert data["workflow_type"] == sample_workflow["workflow_type"]
    
    @pytest.mark.asyncio
    async def test_create_workflow_invalid_type(self, client: AsyncClient, sample_workflow):
        """Test creating workflow with invalid type."""
        sample_workflow["workflow_type"] = "invalid_type"
        response = await client.post("/workflows", json=sample_workflow)
        assert response.status_code == 400


# =============================================================================
# Task Endpoint Tests
# =============================================================================

class TestTaskEndpoints:
    """Test task definition endpoints."""
    
    @pytest.mark.asyncio
    async def test_list_tasks(self, client: AsyncClient):
        """Test listing tasks."""
        response = await client.get("/tasks")
        assert response.status_code == 200
        assert isinstance(response.json(), list)
    
    @pytest.mark.asyncio
    async def test_list_task_types(self, client: AsyncClient):
        """Test listing task types."""
        response = await client.get("/tasks/types")
        assert response.status_code == 200
        data = response.json()
        assert "data_fetch" in data
        assert "signal_generation" in data
    
    @pytest.mark.asyncio
    async def test_list_executor_types(self, client: AsyncClient):
        """Test listing executor types."""
        response = await client.get("/tasks/executors")
        assert response.status_code == 200
        data = response.json()
        assert "python" in data
        assert "http" in data
        assert "agent" in data
    
    @pytest.mark.asyncio
    async def test_get_task_stats(self, client: AsyncClient):
        """Test task statistics."""
        response = await client.get("/tasks/stats")
        assert response.status_code == 200
        data = response.json()
        assert "total_tasks" in data


# =============================================================================
# Run Endpoint Tests
# =============================================================================

class TestRunEndpoints:
    """Test workflow run endpoints."""
    
    @pytest.mark.asyncio
    async def test_list_runs(self, client: AsyncClient):
        """Test listing workflow runs."""
        response = await client.get("/runs")
        assert response.status_code == 200
        assert isinstance(response.json(), list)
    
    @pytest.mark.asyncio
    async def test_list_run_statuses(self, client: AsyncClient):
        """Test listing run statuses."""
        response = await client.get("/runs/statuses")
        assert response.status_code == 200
        data = response.json()
        assert "pending" in data
        assert "running" in data
        assert "completed" in data
    
    @pytest.mark.asyncio
    async def test_list_task_statuses(self, client: AsyncClient):
        """Test listing task statuses."""
        response = await client.get("/runs/task-statuses")
        assert response.status_code == 200
        data = response.json()
        assert "pending" in data
        assert "running" in data
    
    @pytest.mark.asyncio
    async def test_list_priorities(self, client: AsyncClient):
        """Test listing priorities."""
        response = await client.get("/runs/priorities")
        assert response.status_code == 200
        data = response.json()
        assert "critical" in data
        assert "high" in data
    
    @pytest.mark.asyncio
    async def test_get_run_stats(self, client: AsyncClient):
        """Test run statistics."""
        response = await client.get("/runs/stats")
        assert response.status_code == 200
        data = response.json()
        assert "total_runs" in data
        assert "by_status" in data
    
    @pytest.mark.asyncio
    async def test_get_active_runs(self, client: AsyncClient):
        """Test getting active runs."""
        response = await client.get("/runs/active")
        assert response.status_code == 200
        assert isinstance(response.json(), list)


# =============================================================================
# Schedule Endpoint Tests
# =============================================================================

class TestScheduleEndpoints:
    """Test schedule endpoints."""
    
    @pytest.mark.asyncio
    async def test_list_schedules(self, client: AsyncClient):
        """Test listing schedules."""
        response = await client.get("/schedules")
        assert response.status_code == 200
        assert isinstance(response.json(), list)
    
    @pytest.mark.asyncio
    async def test_list_upcoming_runs(self, client: AsyncClient):
        """Test listing upcoming scheduled runs."""
        response = await client.get("/schedules/upcoming")
        assert response.status_code == 200
        assert isinstance(response.json(), list)
    
    @pytest.mark.asyncio
    async def test_get_schedule_stats(self, client: AsyncClient):
        """Test schedule statistics."""
        response = await client.get("/schedules/stats")
        assert response.status_code == 200
        data = response.json()
        assert "total_schedules" in data
    
    @pytest.mark.asyncio
    async def test_validate_cron_valid(self, client: AsyncClient):
        """Test validating a valid cron expression."""
        response = await client.post(
            "/schedules/validate-cron",
            params={"cron_expression": "0 * * * *"}
        )
        assert response.status_code == 200
        data = response.json()
        assert data["valid"] == True
    
    @pytest.mark.asyncio
    async def test_validate_cron_invalid(self, client: AsyncClient):
        """Test validating an invalid cron expression."""
        response = await client.post(
            "/schedules/validate-cron",
            params={"cron_expression": "invalid"}
        )
        assert response.status_code == 200
        data = response.json()
        assert data["valid"] == False


# =============================================================================
# Trigger Endpoint Tests
# =============================================================================

class TestTriggerEndpoints:
    """Test trigger endpoints."""
    
    @pytest.mark.asyncio
    async def test_list_triggers(self, client: AsyncClient):
        """Test listing triggers."""
        response = await client.get("/triggers")
        assert response.status_code == 200
        assert isinstance(response.json(), list)
    
    @pytest.mark.asyncio
    async def test_list_trigger_types(self, client: AsyncClient):
        """Test listing trigger types."""
        response = await client.get("/triggers/types")
        assert response.status_code == 200
        data = response.json()
        assert "manual" in data
        assert "schedule" in data
        assert "webhook" in data
    
    @pytest.mark.asyncio
    async def test_get_trigger_stats(self, client: AsyncClient):
        """Test trigger statistics."""
        response = await client.get("/triggers/stats")
        assert response.status_code == 200
        data = response.json()
        assert "total_triggers" in data


# =============================================================================
# Event Endpoint Tests
# =============================================================================

class TestEventEndpoints:
    """Test event endpoints."""
    
    @pytest.mark.asyncio
    async def test_list_events(self, client: AsyncClient):
        """Test listing events."""
        response = await client.get("/events")
        assert response.status_code == 200
        assert isinstance(response.json(), list)
    
    @pytest.mark.asyncio
    async def test_list_event_types(self, client: AsyncClient):
        """Test listing event types."""
        response = await client.get("/events/types")
        assert response.status_code == 200
        data = response.json()
        assert "event_types" in data
    
    @pytest.mark.asyncio
    async def test_get_event_stats(self, client: AsyncClient):
        """Test event statistics."""
        response = await client.get("/events/stats")
        assert response.status_code == 200
        data = response.json()
        assert "total_events" in data


# =============================================================================
# Artifact Endpoint Tests
# =============================================================================

class TestArtifactEndpoints:
    """Test artifact endpoints."""
    
    @pytest.mark.asyncio
    async def test_list_artifacts(self, client: AsyncClient):
        """Test listing artifacts."""
        response = await client.get("/artifacts")
        assert response.status_code == 200
        assert isinstance(response.json(), list)
    
    @pytest.mark.asyncio
    async def test_list_artifact_types(self, client: AsyncClient):
        """Test listing artifact types."""
        response = await client.get("/artifacts/types")
        assert response.status_code == 200
        data = response.json()
        assert "artifact_types" in data
    
    @pytest.mark.asyncio
    async def test_get_artifact_stats(self, client: AsyncClient):
        """Test artifact statistics."""
        response = await client.get("/artifacts/stats")
        assert response.status_code == 200
        data = response.json()
        assert "total_artifacts" in data


# =============================================================================
# Queue Endpoint Tests
# =============================================================================

class TestQueueEndpoints:
    """Test queue endpoints."""
    
    @pytest.mark.asyncio
    async def test_list_queue_items(self, client: AsyncClient):
        """Test listing queue items."""
        response = await client.get("/queues")
        assert response.status_code == 200
        assert isinstance(response.json(), list)
    
    @pytest.mark.asyncio
    async def test_list_queue_names(self, client: AsyncClient):
        """Test listing queue names."""
        response = await client.get("/queues/names")
        assert response.status_code == 200
        data = response.json()
        assert "queues" in data
    
    @pytest.mark.asyncio
    async def test_get_queue_stats(self, client: AsyncClient):
        """Test queue statistics."""
        response = await client.get("/queues/stats")
        assert response.status_code == 200
        data = response.json()
        assert "total_items" in data
    
    @pytest.mark.asyncio
    async def test_get_queue_depth(self, client: AsyncClient):
        """Test getting queue depth."""
        response = await client.get("/queues/depth")
        assert response.status_code == 200
        data = response.json()
        assert "queue_depths" in data


# =============================================================================
# Metrics Endpoint Tests
# =============================================================================

class TestMetricsEndpoints:
    """Test metrics endpoints."""
    
    @pytest.mark.asyncio
    async def test_list_metrics(self, client: AsyncClient):
        """Test listing metrics."""
        response = await client.get("/metrics")
        assert response.status_code == 200
        assert isinstance(response.json(), list)
    
    @pytest.mark.asyncio
    async def test_list_metric_names(self, client: AsyncClient):
        """Test listing metric names."""
        response = await client.get("/metrics/names")
        assert response.status_code == 200
        data = response.json()
        assert "metric_names" in data
    
    @pytest.mark.asyncio
    async def test_get_metrics_summary(self, client: AsyncClient):
        """Test metrics summary."""
        response = await client.get("/metrics/summary")
        assert response.status_code == 200
        data = response.json()
        assert "period_hours" in data
        assert "metrics" in data
    
    @pytest.mark.asyncio
    async def test_get_system_metrics(self, client: AsyncClient):
        """Test system metrics."""
        response = await client.get("/metrics/system")
        assert response.status_code == 200
        data = response.json()
        assert "active_workflows" in data
        assert "runs_today" in data


# =============================================================================
# Root Endpoint Tests
# =============================================================================

class TestRootEndpoints:
    """Test root endpoints."""
    
    @pytest.mark.asyncio
    async def test_root(self, client: AsyncClient):
        """Test root endpoint."""
        response = await client.get("/")
        assert response.status_code == 200
        data = response.json()
        assert data["service"] == "workflow-orchestration-service"
        assert "endpoints" in data
    
    @pytest.mark.asyncio
    async def test_info(self, client: AsyncClient):
        """Test info endpoint."""
        response = await client.get("/info")
        assert response.status_code == 200
        data = response.json()
        assert "version" in data
        assert "workflow_types" in data
        assert "task_types" in data
    
    @pytest.mark.asyncio
    async def test_prometheus_metrics(self, client: AsyncClient):
        """Test Prometheus metrics endpoint."""
        response = await client.get("/prometheus")
        assert response.status_code == 200
