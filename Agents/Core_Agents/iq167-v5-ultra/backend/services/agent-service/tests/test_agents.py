"""
Agent Tests

Unit tests for all trading agents.
"""

import pytest
import pytest_asyncio

from src.models import AgentType, SignalDirection, SignalStrength


class TestSentimentAgent:
    """Tests for Sentiment Agent."""
    
    @pytest.mark.asyncio
    async def test_analyze_returns_dict(self, sentiment_agent, mock_market_data):
        """Test analyze returns analysis dictionary."""
        analysis = await sentiment_agent.analyze("SOL/USDT", mock_market_data)
        
        assert isinstance(analysis, dict)
        assert "overall_score" in analysis
        assert "social_score" in analysis
        assert "news_score" in analysis
        assert "confidence" in analysis
    
    @pytest.mark.asyncio
    async def test_generate_signal_with_high_confidence(self, sentiment_agent, mock_market_data):
        """Test signal generation with high confidence."""
        analysis = await sentiment_agent.analyze("SOL/USDT", mock_market_data)
        
        # Force high confidence for test
        analysis["confidence"] = 0.9
        analysis["overall_score"] = 70
        
        signal = await sentiment_agent.generate_signal("SOL/USDT", analysis)
        
        if signal:
            assert signal.agent_type == AgentType.SENTIMENT
            assert signal.confidence >= 0.0
            assert signal.confidence <= 1.0
    
    @pytest.mark.asyncio
    async def test_run_cycle(self, sentiment_agent, mock_market_data):
        """Test full run cycle."""
        result = await sentiment_agent.run("SOL/USDT", mock_market_data)
        
        # Result can be None or AgentSignal
        if result:
            assert result.symbol == "SOL/USDT"
            assert result.agent_type == AgentType.SENTIMENT


class TestFundamentalAgent:
    """Tests for Fundamental Agent."""
    
    @pytest.mark.asyncio
    async def test_analyze_returns_dict(self, fundamental_agent, mock_market_data):
        """Test analyze returns analysis dictionary."""
        analysis = await fundamental_agent.analyze("SOL/USDT", mock_market_data)
        
        assert isinstance(analysis, dict)
        assert "fair_value_estimate" in analysis
        assert "quality_score" in analysis
        assert "growth_score" in analysis
    
    @pytest.mark.asyncio
    async def test_run_cycle(self, fundamental_agent, mock_market_data):
        """Test full run cycle."""
        result = await fundamental_agent.run("SOL/USDT", mock_market_data)
        
        if result:
            assert result.symbol == "SOL/USDT"
            assert result.agent_type == AgentType.FUNDAMENTAL


class TestTechnicalAgent:
    """Tests for Technical Agent."""
    
    @pytest.mark.asyncio
    async def test_analyze_returns_dict(self, technical_agent, mock_market_data):
        """Test analyze returns analysis dictionary."""
        analysis = await technical_agent.analyze("SOL/USDT", mock_market_data)
        
        assert isinstance(analysis, dict)
        assert "trend" in analysis
        assert "momentum_score" in analysis
        assert "indicators" in analysis
    
    @pytest.mark.asyncio
    async def test_indicators_calculated(self, technical_agent, mock_market_data):
        """Test technical indicators are calculated."""
        analysis = await technical_agent.analyze("SOL/USDT", mock_market_data)
        indicators = analysis.get("indicators", {})
        
        assert "rsi_14" in indicators
        assert "sma_20" in indicators
        assert "macd_line" in indicators


class TestLiquidityAgent:
    """Tests for Liquidity Agent."""
    
    @pytest.mark.asyncio
    async def test_analyze_returns_dict(self, liquidity_agent, mock_market_data):
        """Test analyze returns analysis dictionary."""
        analysis = await liquidity_agent.analyze("SOL/USDT", mock_market_data)
        
        assert isinstance(analysis, dict)
        assert "bid_depth_usd" in analysis
        assert "ask_depth_usd" in analysis
        assert "liquidity_score" in analysis
    
    @pytest.mark.asyncio
    async def test_execution_strategy_recommended(self, liquidity_agent, mock_market_data):
        """Test execution strategy is recommended."""
        analysis = await liquidity_agent.analyze("SOL/USDT", mock_market_data)
        
        assert "execution_strategy" in analysis
        assert analysis["execution_strategy"] in ["MARKET", "LIMIT", "TWAP", "VWAP", "ICEBERG"]


class TestPortfolioAgent:
    """Tests for Portfolio Agent."""
    
    @pytest.mark.asyncio
    async def test_analyze_returns_dict(self, portfolio_agent, mock_market_data):
        """Test analyze returns analysis dictionary."""
        analysis = await portfolio_agent.analyze("SOL/USDT", mock_market_data)
        
        assert isinstance(analysis, dict)
        assert "current_allocation" in analysis
        assert "target_allocation" in analysis
        assert "diversification_score" in analysis


class TestRiskAgent:
    """Tests for Risk Agent."""
    
    @pytest.mark.asyncio
    async def test_analyze_returns_dict(self, risk_agent, mock_market_data):
        """Test analyze returns analysis dictionary."""
        analysis = await risk_agent.analyze("SOL/USDT", mock_market_data)
        
        assert isinstance(analysis, dict)
        assert "portfolio_var_1d" in analysis
        assert "overall_risk_level" in analysis
        assert "approved_for_trading" in analysis
    
    @pytest.mark.asyncio
    async def test_risk_alerts_generated(self, risk_agent, mock_market_data):
        """Test risk alerts are generated when needed."""
        analysis = await risk_agent.analyze("SOL/USDT", mock_market_data)
        
        assert "risk_alerts" in analysis
        assert isinstance(analysis["risk_alerts"], list)


class TestMasterIntegrationAgent:
    """Tests for Master Integration Agent."""
    
    @pytest.mark.asyncio
    async def test_synthesize_decision_with_signals(
        self,
        master_agent,
        sentiment_agent,
        technical_agent,
        mock_market_data,
    ):
        """Test decision synthesis with multiple signals."""
        # Generate signals from agents
        signals = []
        
        signal1 = await sentiment_agent.run("SOL/USDT", mock_market_data)
        if signal1:
            signals.append(signal1)
        
        signal2 = await technical_agent.run("SOL/USDT", mock_market_data)
        if signal2:
            signals.append(signal2)
        
        if len(signals) >= 2:
            decision = await master_agent.synthesize_decision(
                "SOL/USDT",
                signals,
                mock_market_data,
            )
            
            # Decision may be None if consensus not reached
            if decision:
                assert decision.symbol == "SOL/USDT"
                assert decision.action in ["BUY", "SELL", "HOLD", "CLOSE"]


class TestAgentState:
    """Tests for agent state management."""
    
    @pytest.mark.asyncio
    async def test_agent_state_tracking(self, sentiment_agent, mock_market_data):
        """Test agent state is properly tracked."""
        initial_count = sentiment_agent.signals_generated
        
        await sentiment_agent.run("SOL/USDT", mock_market_data)
        
        state = sentiment_agent.get_state()
        
        assert state.agent_type == AgentType.SENTIMENT
        assert state.last_run is not None
    
    @pytest.mark.asyncio
    async def test_agent_config_update(self, sentiment_agent):
        """Test agent configuration can be updated."""
        sentiment_agent.update_config(
            enabled=False,
            weight=0.5,
            confidence_threshold=0.7,
        )
        
        assert sentiment_agent.enabled is False
        assert sentiment_agent.weight == 0.5
        assert sentiment_agent.confidence_threshold == 0.7
