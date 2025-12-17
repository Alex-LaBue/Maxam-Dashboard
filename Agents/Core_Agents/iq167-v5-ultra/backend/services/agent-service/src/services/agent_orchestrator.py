"""
Agent Orchestrator

Coordinates all trading agents, manages execution cycles,
and handles signal aggregation and decision dispatch.
"""

import asyncio
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional
from uuid import uuid4

import httpx
import structlog

from src.agents import (
    BaseAgent,
    SentimentAgent,
    FundamentalAgent,
    TechnicalAgent,
    LiquidityAgent,
    PortfolioAgent,
    RiskAgent,
    MasterIntegrationAgent,
)
from src.models import (
    AgentSignal,
    AgentState,
    AgentType,
    OrchestratorState,
    TradingDecision,
)
from src.core.config import settings
from src.core.kafka import KafkaEventPublisher

logger = structlog.get_logger(__name__)


class AgentOrchestrator:
    """
    Orchestrates all trading agents in coordinated cycles.
    
    Responsibilities:
    - Initialize and manage all agents
    - Coordinate analysis cycles
    - Aggregate signals and generate decisions
    - Dispatch decisions to execution
    - Monitor agent health
    """
    
    def __init__(self):
        self.orchestrator_id = f"orchestrator_{uuid4().hex[:8]}"
        self.status = "initializing"
        self.start_time = datetime.utcnow()
        
        # Agents
        self.agents: Dict[AgentType, BaseAgent] = {}
        self.master_agent: Optional[MasterIntegrationAgent] = None
        
        # State
        self.active_symbols: List[str] = []
        self.pending_decisions: List[TradingDecision] = []
        self.decisions_today = 0
        self.signals_today = 0
        self.last_cycle: Optional[datetime] = None
        self.next_cycle: Optional[datetime] = None
        
        # Configuration
        self.cycle_interval = settings.agent_cycle_interval_secs
        self.http_client = httpx.AsyncClient(timeout=30.0)
        self.event_publisher = KafkaEventPublisher()
        
        # Control
        self._running = False
        self._cycle_task: Optional[asyncio.Task] = None
    
    @property
    def agent_count(self) -> int:
        """Get number of active agents."""
        return len(self.agents) + (1 if self.master_agent else 0)
    
    async def initialize(self) -> None:
        """Initialize all agents."""
        logger.info("Initializing agent orchestrator", orchestrator_id=self.orchestrator_id)
        
        # Initialize specialized agents
        self.agents = {
            AgentType.SENTIMENT: SentimentAgent(),
            AgentType.FUNDAMENTAL: FundamentalAgent(),
            AgentType.TECHNICAL: TechnicalAgent(),
            AgentType.LIQUIDITY: LiquidityAgent(),
            AgentType.PORTFOLIO: PortfolioAgent(),
            AgentType.RISK: RiskAgent(),
        }
        
        # Initialize master agent
        self.master_agent = MasterIntegrationAgent()
        
        # Load active symbols
        self.active_symbols = await self._load_active_symbols()
        
        self.status = "ready"
        logger.info(
            "Agent orchestrator initialized",
            agents=len(self.agents),
            symbols=len(self.active_symbols),
        )
    
    async def run(self) -> None:
        """Run the orchestrator main loop."""
        self._running = True
        self.status = "running"
        
        logger.info("Starting orchestrator main loop")
        
        while self._running:
            try:
                cycle_start = datetime.utcnow()
                self.last_cycle = cycle_start
                self.next_cycle = cycle_start + timedelta(seconds=self.cycle_interval)
                
                # Run analysis cycle for all symbols
                await self._run_cycle()
                
                # Calculate sleep time
                elapsed = (datetime.utcnow() - cycle_start).total_seconds()
                sleep_time = max(0, self.cycle_interval - elapsed)
                
                if sleep_time > 0:
                    await asyncio.sleep(sleep_time)
                    
            except asyncio.CancelledError:
                logger.info("Orchestrator loop cancelled")
                break
            except Exception as e:
                logger.error("Error in orchestrator loop", error=str(e), exc_info=True)
                await asyncio.sleep(5)  # Brief pause before retry
        
        self.status = "stopped"
    
    async def shutdown(self) -> None:
        """Shutdown the orchestrator."""
        logger.info("Shutting down orchestrator")
        self._running = False
        
        if self._cycle_task:
            self._cycle_task.cancel()
        
        await self.http_client.aclose()
        self.status = "shutdown"
    
    async def _run_cycle(self) -> None:
        """Run one analysis cycle for all active symbols."""
        logger.debug("Starting analysis cycle", symbols=len(self.active_symbols))
        
        for symbol in self.active_symbols:
            try:
                # Fetch market data
                market_data = await self._fetch_market_data(symbol)
                
                # Run all agents in parallel
                signals = await self._run_agents(symbol, market_data)
                
                if signals:
                    self.signals_today += len(signals)
                    
                    # Generate decision via master agent
                    decision = await self.master_agent.synthesize_decision(
                        symbol, signals, market_data
                    )
                    
                    if decision:
                        self.decisions_today += 1
                        await self._handle_decision(decision)
                
            except Exception as e:
                logger.error(
                    "Error processing symbol",
                    symbol=symbol,
                    error=str(e),
                    exc_info=True,
                )
    
    async def _run_agents(
        self,
        symbol: str,
        market_data: Dict[str, Any],
    ) -> List[AgentSignal]:
        """Run all agents for a symbol and collect signals."""
        
        tasks = [
            agent.run(symbol, market_data)
            for agent in self.agents.values()
            if agent.enabled
        ]
        
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        signals = []
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                agent_type = list(self.agents.keys())[i]
                logger.error(
                    "Agent failed",
                    agent_type=agent_type.value,
                    symbol=symbol,
                    error=str(result),
                )
            elif result is not None:
                signals.append(result)
        
        return signals
    
    async def _handle_decision(self, decision: TradingDecision) -> None:
        """Handle a trading decision."""
        
        # Publish to Kafka
        await self.event_publisher.publish_decision(decision.model_dump(mode="json"))
        
        # Add to pending if approved
        if decision.approved:
            self.pending_decisions.append(decision)
            
            # Send to trading service
            await self._dispatch_to_trading(decision)
        
        logger.info(
            "Decision processed",
            symbol=decision.symbol,
            action=decision.action,
            approved=decision.approved,
        )
    
    async def _dispatch_to_trading(self, decision: TradingDecision) -> None:
        """Dispatch decision to trading service."""
        try:
            response = await self.http_client.post(
                f"{settings.trading_service_url}/api/v1/orders",
                json={
                    "symbol": decision.symbol,
                    "side": "BUY" if decision.action == "BUY" else "SELL",
                    "order_type": decision.execution_strategy,
                    "quantity": str(decision.position_size_pct),
                    "stop_loss": str(decision.stop_loss) if decision.stop_loss else None,
                    "take_profit": str(decision.take_profit) if decision.take_profit else None,
                    "metadata": {
                        "decision_id": str(decision.id),
                        "confidence": decision.confidence,
                        "urgency": decision.urgency,
                    },
                },
            )
            
            if response.status_code == 200:
                logger.info("Order dispatched successfully", symbol=decision.symbol)
            else:
                logger.warning(
                    "Order dispatch failed",
                    symbol=decision.symbol,
                    status=response.status_code,
                )
                
        except Exception as e:
            logger.error(
                "Failed to dispatch order",
                symbol=decision.symbol,
                error=str(e),
            )
    
    async def _fetch_market_data(self, symbol: str) -> Dict[str, Any]:
        """Fetch market data for a symbol."""
        try:
            response = await self.http_client.get(
                f"{settings.market_data_service_url}/api/v1/prices/{symbol}"
            )
            
            if response.status_code == 200:
                return response.json()
            
        except Exception as e:
            logger.warning(
                "Failed to fetch market data",
                symbol=symbol,
                error=str(e),
            )
        
        # Return mock data if fetch fails
        import random
        return {
            "symbol": symbol,
            "price": random.uniform(10, 1000),
            "price_change_24h_pct": random.uniform(-10, 10),
            "volume_24h": random.uniform(1e6, 1e9),
        }
    
    async def _load_active_symbols(self) -> List[str]:
        """Load active trading symbols."""
        # In production, fetch from database or configuration
        return [
            "SOL/USDT",
            "BTC/USDT",
            "ETH/USDT",
            "BNB/USDT",
            "XRP/USDT",
            "ADA/USDT",
        ]
    
    # ==========================================================================
    # Public API Methods
    # ==========================================================================
    
    def get_state(self) -> OrchestratorState:
        """Get current orchestrator state."""
        agent_states = [
            agent.get_state()
            for agent in self.agents.values()
        ]
        
        if self.master_agent:
            agent_states.append(self.master_agent.get_state())
        
        uptime = int((datetime.utcnow() - self.start_time).total_seconds())
        
        return OrchestratorState(
            status=self.status,
            agents=agent_states,
            active_symbols=self.active_symbols,
            pending_decisions=len(self.pending_decisions),
            decisions_today=self.decisions_today,
            signals_today=self.signals_today,
            last_cycle=self.last_cycle,
            next_cycle=self.next_cycle,
            uptime_secs=uptime,
        )
    
    def get_agent(self, agent_type: AgentType) -> Optional[BaseAgent]:
        """Get agent by type."""
        if agent_type == AgentType.MASTER:
            return self.master_agent
        return self.agents.get(agent_type)
    
    def get_all_agents(self) -> List[BaseAgent]:
        """Get all agents."""
        agents = list(self.agents.values())
        if self.master_agent:
            agents.append(self.master_agent)
        return agents
    
    async def run_single_symbol(
        self,
        symbol: str,
        force: bool = False,
    ) -> Optional[TradingDecision]:
        """Run analysis for a single symbol on demand."""
        market_data = await self._fetch_market_data(symbol)
        signals = await self._run_agents(symbol, market_data)
        
        if signals and self.master_agent:
            return await self.master_agent.synthesize_decision(
                symbol, signals, market_data
            )
        
        return None
    
    async def run_specific_agents(
        self,
        symbol: str,
        agent_types: List[AgentType],
    ) -> List[AgentSignal]:
        """Run specific agents for a symbol."""
        market_data = await self._fetch_market_data(symbol)
        
        signals = []
        for agent_type in agent_types:
            agent = self.get_agent(agent_type)
            if agent and agent.enabled:
                signal = await agent.run(symbol, market_data)
                if signal:
                    signals.append(signal)
        
        return signals
    
    def update_agent_config(
        self,
        agent_type: AgentType,
        enabled: Optional[bool] = None,
        weight: Optional[float] = None,
        confidence_threshold: Optional[float] = None,
        parameters: Optional[Dict[str, Any]] = None,
    ) -> bool:
        """Update agent configuration."""
        agent = self.get_agent(agent_type)
        if not agent:
            return False
        
        agent.update_config(
            enabled=enabled,
            weight=weight,
            confidence_threshold=confidence_threshold,
            parameters=parameters,
        )
        
        return True
    
    def add_symbol(self, symbol: str) -> bool:
        """Add symbol to active list."""
        if symbol not in self.active_symbols:
            self.active_symbols.append(symbol)
            logger.info("Symbol added", symbol=symbol)
            return True
        return False
    
    def remove_symbol(self, symbol: str) -> bool:
        """Remove symbol from active list."""
        if symbol in self.active_symbols:
            self.active_symbols.remove(symbol)
            logger.info("Symbol removed", symbol=symbol)
            return True
        return False
    
    def get_pending_decisions(self) -> List[TradingDecision]:
        """Get pending decisions."""
        return self.pending_decisions.copy()
    
    def clear_pending_decisions(self) -> int:
        """Clear pending decisions."""
        count = len(self.pending_decisions)
        self.pending_decisions.clear()
        return count
    
    def reset_daily_stats(self) -> None:
        """Reset daily statistics."""
        self.decisions_today = 0
        self.signals_today = 0
        logger.info("Daily stats reset")
