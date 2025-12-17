"""
IQ-167 V5.0 ULTRA - Experiment Tracking Service
Service Layer Tests.
"""

import pytest
from uuid import uuid4
from sqlalchemy.ext.asyncio import AsyncSession

from services.experiment_service import ExperimentService
from services.run_service import RunService
from services.study_service import StudyService
from models import Project


class TestExperimentService:
    """Test ExperimentService."""
    
    @pytest.mark.asyncio
    async def test_create_experiment(self, db_session: AsyncSession, sample_experiment_data):
        # Create project first
        project = Project(
            id=uuid4(),
            name=f"test-project-{uuid4().hex[:8]}",
            description="Test project",
            owner="test-user",
            is_active=True,
            experiment_count=0,
            run_count=0
        )
        db_session.add(project)
        await db_session.commit()
        
        service = ExperimentService(db_session)
        experiment = await service.create_experiment(
            project_id=project.id,
            name=sample_experiment_data["name"],
            experiment_type=sample_experiment_data["experiment_type"],
            description=sample_experiment_data["description"],
            objective_metric=sample_experiment_data["objective_metric"],
            objective_direction=sample_experiment_data["objective_direction"],
            owner=sample_experiment_data["owner"]
        )
        
        assert experiment is not None
        assert experiment.name == sample_experiment_data["name"]
        assert experiment.experiment_type == "training"
    
    @pytest.mark.asyncio
    async def test_get_experiment(self, db_session: AsyncSession, sample_experiment_data):
        # Create project and experiment
        project = Project(
            id=uuid4(),
            name=f"test-project-{uuid4().hex[:8]}",
            is_active=True,
            experiment_count=0,
            run_count=0
        )
        db_session.add(project)
        await db_session.commit()
        
        service = ExperimentService(db_session)
        created = await service.create_experiment(
            project_id=project.id,
            name=sample_experiment_data["name"],
            experiment_type="training"
        )
        
        fetched = await service.get_experiment(created.id)
        assert fetched is not None
        assert fetched.id == created.id
    
    @pytest.mark.asyncio
    async def test_list_experiments(self, db_session: AsyncSession):
        service = ExperimentService(db_session)
        experiments = await service.list_experiments()
        assert isinstance(experiments, list)
    
    @pytest.mark.asyncio
    async def test_invalid_experiment_type(self, db_session: AsyncSession):
        project = Project(
            id=uuid4(),
            name=f"test-project-{uuid4().hex[:8]}",
            is_active=True,
            experiment_count=0,
            run_count=0
        )
        db_session.add(project)
        await db_session.commit()
        
        service = ExperimentService(db_session)
        with pytest.raises(ValueError, match="Invalid experiment type"):
            await service.create_experiment(
                project_id=project.id,
                name="test",
                experiment_type="invalid_type"
            )


class TestRunService:
    """Test RunService."""
    
    @pytest.mark.asyncio
    async def test_create_run(self, db_session: AsyncSession):
        from models import Experiment
        
        # Create project and experiment
        project = Project(
            id=uuid4(),
            name=f"test-project-{uuid4().hex[:8]}",
            is_active=True,
            experiment_count=1,
            run_count=0
        )
        db_session.add(project)
        
        experiment = Experiment(
            id=uuid4(),
            project_id=project.id,
            name="test-experiment",
            experiment_type="training",
            status="active",
            is_archived=False,
            run_count=0,
            completed_runs=0
        )
        db_session.add(experiment)
        await db_session.commit()
        
        service = RunService(db_session)
        run = await service.create_run(
            experiment_id=experiment.id,
            run_name="test-run",
            user_id="test-user"
        )
        
        assert run is not None
        assert run.run_number == 1
        assert run.status == "scheduled"
    
    @pytest.mark.asyncio
    async def test_start_and_end_run(self, db_session: AsyncSession):
        from models import Experiment
        
        project = Project(
            id=uuid4(),
            name=f"test-project-{uuid4().hex[:8]}",
            is_active=True,
            experiment_count=1,
            run_count=0
        )
        db_session.add(project)
        
        experiment = Experiment(
            id=uuid4(),
            project_id=project.id,
            name="test-experiment",
            experiment_type="training",
            status="active",
            is_archived=False,
            run_count=0,
            completed_runs=0
        )
        db_session.add(experiment)
        await db_session.commit()
        
        service = RunService(db_session)
        run = await service.create_run(experiment_id=experiment.id)
        
        # Start run
        started = await service.start_run(run.id)
        assert started.status == "running"
        assert started.start_time is not None
        
        # End run
        ended = await service.end_run(run.id, status="completed")
        assert ended.status == "completed"
        assert ended.end_time is not None
        assert ended.duration_seconds is not None


class TestStudyService:
    """Test StudyService."""
    
    @pytest.mark.asyncio
    async def test_create_study(self, db_session: AsyncSession, sample_study_data):
        from models import Experiment
        
        project = Project(
            id=uuid4(),
            name=f"test-project-{uuid4().hex[:8]}",
            is_active=True,
            experiment_count=1,
            run_count=0
        )
        db_session.add(project)
        
        experiment = Experiment(
            id=uuid4(),
            project_id=project.id,
            name="test-experiment",
            experiment_type="hyperparameter_tuning",
            status="active",
            is_archived=False,
            run_count=0,
            completed_runs=0
        )
        db_session.add(experiment)
        await db_session.commit()
        
        service = StudyService(db_session)
        study = await service.create_study(
            experiment_id=experiment.id,
            name=sample_study_data["name"],
            objective_metric=sample_study_data["objective_metric"],
            search_space=sample_study_data["search_space"],
            direction=sample_study_data["direction"],
            search_algorithm=sample_study_data["search_algorithm"]
        )
        
        assert study is not None
        assert study.status == "created"
    
    @pytest.mark.asyncio
    async def test_suggest_params(self, db_session: AsyncSession, sample_study_data):
        from models import Experiment
        
        project = Project(
            id=uuid4(),
            name=f"test-project-{uuid4().hex[:8]}",
            is_active=True,
            experiment_count=1,
            run_count=0
        )
        db_session.add(project)
        
        experiment = Experiment(
            id=uuid4(),
            project_id=project.id,
            name="test-experiment",
            experiment_type="hyperparameter_tuning",
            status="active",
            is_archived=False,
            run_count=0,
            completed_runs=0
        )
        db_session.add(experiment)
        await db_session.commit()
        
        service = StudyService(db_session)
        study = await service.create_study(
            experiment_id=experiment.id,
            name=sample_study_data["name"],
            objective_metric=sample_study_data["objective_metric"],
            search_space=sample_study_data["search_space"]
        )
        
        # Start study
        await service.start_study(study.id)
        
        # Get suggested params
        params = await service.suggest_params(study.id)
        
        assert "learning_rate" in params
        assert "batch_size" in params
        assert params["batch_size"] in [16, 32, 64, 128]
    
    @pytest.mark.asyncio
    async def test_invalid_search_algorithm(self, db_session: AsyncSession):
        from models import Experiment
        
        project = Project(
            id=uuid4(),
            name=f"test-project-{uuid4().hex[:8]}",
            is_active=True,
            experiment_count=1,
            run_count=0
        )
        db_session.add(project)
        
        experiment = Experiment(
            id=uuid4(),
            project_id=project.id,
            name="test-experiment",
            experiment_type="hyperparameter_tuning",
            status="active",
            is_archived=False,
            run_count=0,
            completed_runs=0
        )
        db_session.add(experiment)
        await db_session.commit()
        
        service = StudyService(db_session)
        with pytest.raises(ValueError, match="Invalid search algorithm"):
            await service.create_study(
                experiment_id=experiment.id,
                name="test-study",
                objective_metric="loss",
                search_space={},
                search_algorithm="invalid_algorithm"
            )
