"""
IQ-167 V5.0 ULTRA - ML Training Service
Evaluation Router - Model evaluation, backtesting, and validation
"""

import logging
from datetime import datetime
from typing import List, Optional, Dict, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, BackgroundTasks
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from services.evaluation_service import evaluation_service

logger = logging.getLogger(__name__)
router = APIRouter()


# ============================================================
# Schemas
# ============================================================

class EvaluationConfig(BaseModel):
    """Evaluation configuration."""
    metrics: List[str] = Field(
        default=["accuracy", "precision", "recall", "f1", "auc"],
        description="Metrics to calculate"
    )
    split_method: str = Field(default="time_series", description="Split: time_series, random, stratified")
    test_size: float = Field(default=0.2, ge=0.05, le=0.5, description="Test split ratio")
    cross_validation: bool = Field(default=False, description="Use cross-validation")
    cv_folds: int = Field(default=5, ge=2, le=20, description="Number of CV folds")
    save_predictions: bool = Field(default=True, description="Save predictions")
    generate_report: bool = Field(default=True, description="Generate evaluation report")


class EvaluationCreate(BaseModel):
    """Create model evaluation."""
    model_version_id: UUID = Field(..., description="Model version to evaluate")
    dataset_id: UUID = Field(..., description="Dataset for evaluation")
    name: str = Field(..., min_length=1, max_length=255, description="Evaluation name")
    config: EvaluationConfig = Field(default_factory=EvaluationConfig)
    description: Optional[str] = None


class BacktestConfig(BaseModel):
    """Backtesting configuration."""
    start_date: datetime = Field(..., description="Backtest start date")
    end_date: datetime = Field(..., description="Backtest end date")
    initial_capital: float = Field(default=1000000, gt=0, description="Initial capital USD")
    trading_costs_bps: float = Field(default=10, ge=0, le=100, description="Trading costs in bps")
    slippage_bps: float = Field(default=5, ge=0, le=100, description="Slippage in bps")
    max_position_size: float = Field(default=0.1, gt=0, le=1, description="Max position as % of portfolio")
    benchmark: str = Field(default="btc", description="Benchmark to compare: btc, eth, spy")
    rebalance_frequency: str = Field(default="1h", description="Rebalance: 1m, 5m, 15m, 1h, 4h, 1d")
    use_signals: bool = Field(default=True, description="Use model signals or predictions")


class BacktestCreate(BaseModel):
    """Create backtest."""
    model_version_id: UUID = Field(..., description="Model version to backtest")
    name: str = Field(..., min_length=1, max_length=255, description="Backtest name")
    config: BacktestConfig = Field(...)
    description: Optional[str] = None


class StressTestConfig(BaseModel):
    """Stress test configuration."""
    scenarios: List[str] = Field(
        default=["2020_covid", "2022_terra", "flash_crash"],
        description="Historical scenarios to test"
    )
    custom_shocks: Optional[Dict[str, float]] = Field(
        None, description="Custom asset shocks as {asset: % change}"
    )
    correlation_stress: bool = Field(default=True, description="Test correlation breakdown")
    liquidity_stress: bool = Field(default=True, description="Test liquidity crisis")


class EvaluationResponse(BaseModel):
    """Evaluation response."""
    id: UUID
    name: str
    model_version_id: UUID
    model_name: str
    dataset_id: UUID
    dataset_name: str
    status: str
    config: Dict[str, Any]
    metrics: Optional[Dict[str, float]]
    confusion_matrix: Optional[List[List[int]]]
    classification_report: Optional[Dict[str, Any]]
    feature_importance: Optional[Dict[str, float]]
    error_analysis: Optional[Dict[str, Any]]
    started_at: Optional[datetime]
    completed_at: Optional[datetime]
    duration_seconds: Optional[float]
    report_url: Optional[str]
    created_at: datetime


class BacktestResponse(BaseModel):
    """Backtest response."""
    id: UUID
    name: str
    model_version_id: UUID
    model_name: str
    status: str
    config: Dict[str, Any]
    performance: Optional[Dict[str, float]]
    trades_summary: Optional[Dict[str, Any]]
    risk_metrics: Optional[Dict[str, float]]
    benchmark_comparison: Optional[Dict[str, float]]
    monthly_returns: Optional[List[Dict[str, Any]]]
    drawdown_analysis: Optional[Dict[str, Any]]
    started_at: Optional[datetime]
    completed_at: Optional[datetime]
    report_url: Optional[str]
    created_at: datetime


class StressTestResponse(BaseModel):
    """Stress test response."""
    id: UUID
    model_version_id: UUID
    scenarios_tested: List[str]
    results: Dict[str, Dict[str, float]]
    risk_assessment: str
    recommendations: List[str]
    completed_at: datetime


# ============================================================
# Model Evaluation Endpoints
# ============================================================

@router.post("/evaluate", response_model=EvaluationResponse, status_code=201)
async def create_evaluation(
    evaluation: EvaluationCreate,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db)
):
    """Create a new model evaluation."""
    try:
        result = await evaluation_service.create_evaluation(
            db=db,
            model_version_id=evaluation.model_version_id,
            dataset_id=evaluation.dataset_id,
            name=evaluation.name,
            config=evaluation.config.dict(),
            description=evaluation.description
        )
        
        # Run evaluation in background
        background_tasks.add_task(
            evaluation_service.run_evaluation,
            db,
            result["id"]
        )
        
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Failed to create evaluation: {e}")
        raise HTTPException(status_code=500, detail="Failed to create evaluation")


@router.get("/evaluate", response_model=List[EvaluationResponse])
async def list_evaluations(
    model_version_id: Optional[UUID] = Query(None),
    status: Optional[str] = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    db: AsyncSession = Depends(get_db)
):
    """List model evaluations."""
    evaluations = await evaluation_service.list_evaluations(
        db=db,
        model_version_id=model_version_id,
        status=status,
        skip=skip,
        limit=limit
    )
    return evaluations


@router.get("/evaluate/{evaluation_id}", response_model=EvaluationResponse)
async def get_evaluation(
    evaluation_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Get evaluation by ID."""
    evaluation = await evaluation_service.get_evaluation(db, evaluation_id)
    if not evaluation:
        raise HTTPException(status_code=404, detail="Evaluation not found")
    return evaluation


@router.get("/evaluate/{evaluation_id}/predictions")
async def get_evaluation_predictions(
    evaluation_id: UUID,
    skip: int = Query(0, ge=0),
    limit: int = Query(1000, ge=1, le=10000),
    db: AsyncSession = Depends(get_db)
):
    """Get predictions from evaluation."""
    predictions = await evaluation_service.get_predictions(
        db, evaluation_id, skip, limit
    )
    if predictions is None:
        raise HTTPException(status_code=404, detail="Evaluation not found")
    return predictions


@router.get("/evaluate/{evaluation_id}/report")
async def get_evaluation_report(
    evaluation_id: UUID,
    format: str = Query("html", description="Format: html, pdf, json"),
    db: AsyncSession = Depends(get_db)
):
    """Get evaluation report."""
    report = await evaluation_service.get_report(db, evaluation_id, format)
    if not report:
        raise HTTPException(status_code=404, detail="Evaluation not found or report not ready")
    return report


@router.delete("/evaluate/{evaluation_id}", status_code=204)
async def delete_evaluation(
    evaluation_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Delete an evaluation."""
    success = await evaluation_service.delete_evaluation(db, evaluation_id)
    if not success:
        raise HTTPException(status_code=404, detail="Evaluation not found")


# ============================================================
# Backtesting Endpoints
# ============================================================

@router.post("/backtest", response_model=BacktestResponse, status_code=201)
async def create_backtest(
    backtest: BacktestCreate,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db)
):
    """Create a new backtest."""
    try:
        result = await evaluation_service.create_backtest(
            db=db,
            model_version_id=backtest.model_version_id,
            name=backtest.name,
            config=backtest.config.dict(),
            description=backtest.description
        )
        
        # Run backtest in background
        background_tasks.add_task(
            evaluation_service.run_backtest,
            db,
            result["id"]
        )
        
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/backtest", response_model=List[BacktestResponse])
async def list_backtests(
    model_version_id: Optional[UUID] = Query(None),
    status: Optional[str] = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    db: AsyncSession = Depends(get_db)
):
    """List backtests."""
    backtests = await evaluation_service.list_backtests(
        db=db,
        model_version_id=model_version_id,
        status=status,
        skip=skip,
        limit=limit
    )
    return backtests


@router.get("/backtest/{backtest_id}", response_model=BacktestResponse)
async def get_backtest(
    backtest_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Get backtest by ID."""
    backtest = await evaluation_service.get_backtest(db, backtest_id)
    if not backtest:
        raise HTTPException(status_code=404, detail="Backtest not found")
    return backtest


@router.get("/backtest/{backtest_id}/trades")
async def get_backtest_trades(
    backtest_id: UUID,
    skip: int = Query(0, ge=0),
    limit: int = Query(1000, ge=1, le=10000),
    db: AsyncSession = Depends(get_db)
):
    """Get trades from backtest."""
    trades = await evaluation_service.get_backtest_trades(
        db, backtest_id, skip, limit
    )
    if trades is None:
        raise HTTPException(status_code=404, detail="Backtest not found")
    return trades


@router.get("/backtest/{backtest_id}/equity-curve")
async def get_equity_curve(
    backtest_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Get equity curve data."""
    curve = await evaluation_service.get_equity_curve(db, backtest_id)
    if not curve:
        raise HTTPException(status_code=404, detail="Backtest not found")
    return curve


@router.get("/backtest/{backtest_id}/drawdown")
async def get_drawdown_analysis(
    backtest_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Get drawdown analysis."""
    analysis = await evaluation_service.get_drawdown_analysis(db, backtest_id)
    if not analysis:
        raise HTTPException(status_code=404, detail="Backtest not found")
    return analysis


@router.get("/backtest/{backtest_id}/report")
async def get_backtest_report(
    backtest_id: UUID,
    format: str = Query("html", description="Format: html, pdf, json"),
    db: AsyncSession = Depends(get_db)
):
    """Get backtest report."""
    report = await evaluation_service.get_backtest_report(db, backtest_id, format)
    if not report:
        raise HTTPException(status_code=404, detail="Backtest not found or report not ready")
    return report


@router.post("/backtest/compare")
async def compare_backtests(
    backtest_ids: List[UUID] = Query(..., min_items=2, max_items=10),
    db: AsyncSession = Depends(get_db)
):
    """Compare multiple backtests."""
    comparison = await evaluation_service.compare_backtests(db, backtest_ids)
    return comparison


# ============================================================
# Stress Testing Endpoints
# ============================================================

@router.post("/stress-test", response_model=StressTestResponse)
async def run_stress_test(
    model_version_id: UUID = Query(..., description="Model to stress test"),
    config: StressTestConfig = None,
    background_tasks: BackgroundTasks = None,
    db: AsyncSession = Depends(get_db)
):
    """Run stress test on a model."""
    if config is None:
        config = StressTestConfig()
    
    try:
        result = await evaluation_service.run_stress_test(
            db=db,
            model_version_id=model_version_id,
            scenarios=config.scenarios,
            custom_shocks=config.custom_shocks,
            correlation_stress=config.correlation_stress,
            liquidity_stress=config.liquidity_stress
        )
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/stress-test/scenarios")
async def list_stress_scenarios():
    """List available stress test scenarios."""
    scenarios = {
        "2008_financial_crisis": {
            "description": "2008 Global Financial Crisis",
            "period": "2008-09-01 to 2009-03-31",
            "market_shock": -50,
            "volatility_spike": 300
        },
        "2020_covid": {
            "description": "COVID-19 March 2020 crash",
            "period": "2020-02-20 to 2020-03-23",
            "market_shock": -35,
            "volatility_spike": 400
        },
        "2022_terra": {
            "description": "Terra/Luna collapse",
            "period": "2022-05-07 to 2022-05-13",
            "market_shock": -40,
            "stablecoin_depeg": True
        },
        "flash_crash": {
            "description": "Flash crash scenario",
            "duration": "1 hour",
            "market_shock": -20,
            "recovery": True
        },
        "liquidity_crisis": {
            "description": "Severe liquidity withdrawal",
            "slippage_increase": 10,
            "spread_increase": 5
        },
        "correlation_breakdown": {
            "description": "Asset correlations spike to 1",
            "correlation_shock": 1.0
        },
        "fed_rate_shock": {
            "description": "Unexpected rate hike",
            "rate_change_bps": 100
        },
        "exchange_failure": {
            "description": "Major exchange failure/hack",
            "exchange_shock": -30,
            "contagion": True
        }
    }
    return scenarios


# ============================================================
# Cross-Validation Endpoints
# ============================================================

@router.post("/cross-validate")
async def run_cross_validation(
    model_version_id: UUID = Query(..., description="Model to evaluate"),
    dataset_id: UUID = Query(..., description="Dataset for CV"),
    n_folds: int = Query(5, ge=2, le=20),
    stratified: bool = Query(False),
    shuffle: bool = Query(True),
    background_tasks: BackgroundTasks = None,
    db: AsyncSession = Depends(get_db)
):
    """Run k-fold cross-validation."""
    try:
        result = await evaluation_service.run_cross_validation(
            db=db,
            model_version_id=model_version_id,
            dataset_id=dataset_id,
            n_folds=n_folds,
            stratified=stratified,
            shuffle=shuffle
        )
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/cross-validate/{cv_id}")
async def get_cross_validation_results(
    cv_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Get cross-validation results."""
    results = await evaluation_service.get_cv_results(db, cv_id)
    if not results:
        raise HTTPException(status_code=404, detail="CV run not found")
    return results


# ============================================================
# Walk-Forward Validation
# ============================================================

@router.post("/walk-forward")
async def run_walk_forward_validation(
    model_version_id: UUID = Query(...),
    dataset_id: UUID = Query(...),
    n_splits: int = Query(10, ge=3, le=50),
    train_size: int = Query(..., gt=0, description="Training window size"),
    test_size: int = Query(..., gt=0, description="Test window size"),
    gap: int = Query(0, ge=0, description="Gap between train and test"),
    background_tasks: BackgroundTasks = None,
    db: AsyncSession = Depends(get_db)
):
    """Run walk-forward validation for time series."""
    try:
        result = await evaluation_service.run_walk_forward(
            db=db,
            model_version_id=model_version_id,
            dataset_id=dataset_id,
            n_splits=n_splits,
            train_size=train_size,
            test_size=test_size,
            gap=gap
        )
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


# ============================================================
# Model Comparison
# ============================================================

@router.post("/compare-models")
async def compare_models(
    model_version_ids: List[UUID] = Query(..., min_items=2, max_items=10),
    dataset_id: UUID = Query(...),
    metrics: List[str] = Query(["accuracy", "f1", "sharpe_ratio"]),
    db: AsyncSession = Depends(get_db)
):
    """Compare multiple models on same dataset."""
    comparison = await evaluation_service.compare_models(
        db=db,
        model_version_ids=model_version_ids,
        dataset_id=dataset_id,
        metrics=metrics
    )
    return comparison


@router.get("/leaderboard/{agent_type}")
async def get_model_leaderboard(
    agent_type: str,
    metric: str = Query("sharpe_ratio", description="Metric to rank by"),
    limit: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db)
):
    """Get model leaderboard for an agent type."""
    leaderboard = await evaluation_service.get_leaderboard(
        db=db,
        agent_type=agent_type,
        metric=metric,
        limit=limit
    )
    return leaderboard


# ============================================================
# A/B Test Evaluation
# ============================================================

@router.post("/ab-test-analysis")
async def analyze_ab_test(
    control_model_id: UUID = Query(..., description="Control model"),
    treatment_model_id: UUID = Query(..., description="Treatment model"),
    metric: str = Query("returns", description="Metric to compare"),
    confidence_level: float = Query(0.95, ge=0.9, le=0.99),
    db: AsyncSession = Depends(get_db)
):
    """Analyze A/B test results with statistical significance."""
    analysis = await evaluation_service.analyze_ab_test(
        db=db,
        control_model_id=control_model_id,
        treatment_model_id=treatment_model_id,
        metric=metric,
        confidence_level=confidence_level
    )
    return analysis


# ============================================================
# Evaluation Templates
# ============================================================

@router.get("/templates")
async def list_evaluation_templates():
    """List available evaluation templates."""
    templates = {
        "sentiment_agent": {
            "metrics": ["accuracy", "f1", "auc", "precision", "recall"],
            "backtest_config": {
                "trading_costs_bps": 10,
                "rebalance_frequency": "1h"
            }
        },
        "technical_agent": {
            "metrics": ["directional_accuracy", "sharpe_ratio", "sortino_ratio", "max_drawdown"],
            "backtest_config": {
                "trading_costs_bps": 15,
                "rebalance_frequency": "15m"
            }
        },
        "fundamental_agent": {
            "metrics": ["mae", "mse", "r2", "ic", "rank_ic"],
            "backtest_config": {
                "trading_costs_bps": 10,
                "rebalance_frequency": "1d"
            }
        },
        "risk_agent": {
            "metrics": ["var_accuracy", "coverage_ratio", "kupiec_test", "christoffersen_test"],
            "stress_test_scenarios": ["2020_covid", "2022_terra", "liquidity_crisis"]
        },
        "portfolio_agent": {
            "metrics": ["sharpe_ratio", "sortino_ratio", "calmar_ratio", "max_drawdown", "turnover"],
            "backtest_config": {
                "trading_costs_bps": 20,
                "rebalance_frequency": "1d"
            }
        },
        "liquidity_agent": {
            "metrics": ["slippage_prediction_error", "fill_rate", "impact_accuracy"],
            "backtest_config": {
                "trading_costs_bps": 5,
                "rebalance_frequency": "5m"
            }
        },
        "master_agent": {
            "metrics": ["ensemble_accuracy", "signal_correlation", "conflict_resolution_score"],
            "backtest_config": {
                "trading_costs_bps": 15,
                "rebalance_frequency": "1h"
            }
        }
    }
    return templates
