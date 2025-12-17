"""
Portfolio Manager

Main orchestrator for portfolio operations.
"""

from datetime import datetime, timedelta
from decimal import Decimal
from typing import Dict, List, Optional
from uuid import UUID, uuid4

import httpx
import structlog
from sqlalchemy import and_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.config import settings
from src.core.database import PortfolioModel, PositionModel, get_session_factory
from src.core.redis import PortfolioCache
from src.core.kafka import PortfolioEventPublisher
from src.models import (
    AssetClass,
    Portfolio,
    PortfolioCreate,
    PortfolioSummary,
    PortfolioUpdate,
    PortfolioAllocation,
    AllocationItem,
    Position,
    PositionCreate,
    PositionSide,
    PositionSummary,
    Transaction,
    TransactionCreate,
    TransactionType,
    TradeRequest,
    DepositRequest,
    WithdrawalRequest,
    ClosePositionRequest,
    NAVSnapshot,
    PnLReport,
    PerformanceMetrics,
)
from src.services.position_service import PositionService
from src.services.transaction_service import TransactionService
from src.services.nav_service import NAVService
from src.services.pnl_service import PnLService

logger = structlog.get_logger()


class PortfolioManager:
    """Main portfolio management orchestrator."""
    
    def __init__(self):
        self.cache = PortfolioCache()
        self.publisher = PortfolioEventPublisher()
        self.http_client = httpx.AsyncClient(timeout=30.0)
        
        # Cash balances (in production, would be stored in DB)
        self._cash_balances: Dict[str, Decimal] = {}
    
    async def close(self):
        """Close resources."""
        await self.http_client.aclose()
    
    # =========================================================================
    # Portfolio CRUD
    # =========================================================================
    
    async def create_portfolio(
        self,
        session: AsyncSession,
        owner_id: UUID,
        data: PortfolioCreate,
    ) -> Portfolio:
        """Create a new portfolio."""
        portfolio = PortfolioModel(
            id=uuid4(),
            name=data.name,
            description=data.description,
            owner_id=owner_id,
            portfolio_type=data.portfolio_type.value,
            base_currency=data.base_currency,
            initial_capital=data.initial_capital,
            current_nav=data.initial_capital,
            high_water_mark=data.initial_capital,
            is_active=True,
            is_paper=data.is_paper,
            management_fee_pct=data.management_fee_pct,
            performance_fee_pct=data.performance_fee_pct,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow(),
        )
        
        session.add(portfolio)
        await session.flush()
        
        # Initialize cash balance
        self._cash_balances[str(portfolio.id)] = data.initial_capital
        
        result = self._model_to_schema(portfolio)
        
        # Publish event
        await self.publisher.publish_portfolio_created(
            str(portfolio.id),
            result.model_dump(mode="json"),
        )
        
        logger.info(
            "Portfolio created",
            portfolio_id=str(portfolio.id),
            name=data.name,
            initial_capital=float(data.initial_capital),
        )
        
        return result
    
    async def get_portfolio(
        self,
        session: AsyncSession,
        portfolio_id: UUID,
    ) -> Optional[Portfolio]:
        """Get a portfolio by ID."""
        # Try cache
        cached = await self.cache.get_portfolio(str(portfolio_id))
        if cached:
            return Portfolio(**cached)
        
        query = select(PortfolioModel).where(PortfolioModel.id == portfolio_id)
        result = await session.execute(query)
        portfolio = result.scalar_one_or_none()
        
        if not portfolio:
            return None
        
        schema = self._model_to_schema(portfolio)
        
        # Cache
        await self.cache.set_portfolio(
            str(portfolio_id),
            schema.model_dump(mode="json"),
        )
        
        return schema
    
    async def get_portfolios(
        self,
        session: AsyncSession,
        owner_id: UUID,
        include_inactive: bool = False,
    ) -> List[Portfolio]:
        """Get all portfolios for an owner."""
        query = select(PortfolioModel).where(
            PortfolioModel.owner_id == owner_id
        )
        
        if not include_inactive:
            query = query.where(PortfolioModel.is_active == True)
        
        result = await session.execute(query)
        portfolios = result.scalars().all()
        
        return [self._model_to_schema(p) for p in portfolios]
    
    async def update_portfolio(
        self,
        session: AsyncSession,
        portfolio_id: UUID,
        data: PortfolioUpdate,
    ) -> Optional[Portfolio]:
        """Update a portfolio."""
        query = select(PortfolioModel).where(
            PortfolioModel.id == portfolio_id
        ).with_for_update()
        
        result = await session.execute(query)
        portfolio = result.scalar_one_or_none()
        
        if not portfolio:
            return None
        
        # Update fields
        if data.name is not None:
            portfolio.name = data.name
        if data.description is not None:
            portfolio.description = data.description
        if data.is_active is not None:
            portfolio.is_active = data.is_active
        if data.management_fee_pct is not None:
            portfolio.management_fee_pct = data.management_fee_pct
        if data.performance_fee_pct is not None:
            portfolio.performance_fee_pct = data.performance_fee_pct
        
        portfolio.updated_at = datetime.utcnow()
        await session.flush()
        
        # Invalidate cache
        await self.cache.invalidate_portfolio(str(portfolio_id))
        
        return self._model_to_schema(portfolio)
    
    async def get_portfolio_summary(
        self,
        session: AsyncSession,
        portfolio_id: UUID,
    ) -> Optional[PortfolioSummary]:
        """Get portfolio summary with key metrics."""
        portfolio = await self.get_portfolio(session, portfolio_id)
        if not portfolio:
            return None
        
        # Get positions
        position_service = PositionService(session, self.cache, self.publisher)
        positions = await position_service.get_positions(portfolio_id)
        
        # Calculate values
        positions_value = sum(p.market_value for p in positions)
        cash_balance = self._cash_balances.get(str(portfolio_id), Decimal("0"))
        total_value = positions_value + cash_balance
        
        # P&L
        unrealized_pnl = sum(p.unrealized_pnl for p in positions)
        realized_pnl = sum(p.realized_pnl for p in positions)
        total_pnl = unrealized_pnl + realized_pnl
        
        initial_capital = portfolio.initial_capital or Decimal("1")
        total_pnl_pct = (total_pnl / initial_capital * 100) if initial_capital > 0 else Decimal("0")
        
        # Get NAV service for returns
        nav_service = NAVService(session, self.cache, self.publisher)
        return_series = await nav_service.get_return_series(portfolio_id)
        
        daily_return = return_series["daily_returns"][-1] if return_series["daily_returns"] else None
        
        return PortfolioSummary(
            id=portfolio.id,
            name=portfolio.name,
            portfolio_type=portfolio.portfolio_type,
            base_currency=portfolio.base_currency,
            is_active=portfolio.is_active,
            current_nav=total_value,
            initial_capital=portfolio.initial_capital,
            high_water_mark=portfolio.high_water_mark,
            total_pnl=total_pnl,
            total_pnl_pct=total_pnl_pct,
            unrealized_pnl=unrealized_pnl,
            realized_pnl=realized_pnl,
            positions_count=len(positions),
            positions_value=positions_value,
            cash_balance=cash_balance,
            daily_return_pct=Decimal(str(daily_return)) if daily_return else None,
            updated_at=portfolio.updated_at,
        )
    
    # =========================================================================
    # Trading Operations
    # =========================================================================
    
    async def execute_trade(
        self,
        session: AsyncSession,
        portfolio_id: UUID,
        trade: TradeRequest,
    ) -> tuple[Position, Transaction]:
        """Execute a trade (buy/sell)."""
        position_service = PositionService(session, self.cache, self.publisher)
        transaction_service = TransactionService(session, self.publisher)
        
        trade_value = trade.quantity * trade.price
        cash_balance = self._cash_balances.get(str(portfolio_id), Decimal("0"))
        
        if trade.side == PositionSide.LONG:
            # Buy - check cash
            total_cost = trade_value + trade.fee
            if total_cost > cash_balance:
                raise ValueError(f"Insufficient cash. Need {total_cost}, have {cash_balance}")
            
            # Open/add to position
            position = await position_service.open_position(
                portfolio_id,
                PositionCreate(
                    symbol=trade.symbol,
                    asset_class=trade.asset_class,
                    asset_subclass=trade.asset_subclass,
                    side=PositionSide.LONG,
                    quantity=trade.quantity,
                    entry_price=trade.price,
                    exchange=trade.exchange,
                ),
            )
            
            # Deduct cash
            self._cash_balances[str(portfolio_id)] = cash_balance - total_cost
            
            # Create transaction
            transaction = await transaction_service.create_transaction(
                portfolio_id,
                TransactionCreate(
                    transaction_type=TransactionType.BUY,
                    symbol=trade.symbol,
                    side=PositionSide.LONG,
                    quantity=trade.quantity,
                    price=trade.price,
                    fee=trade.fee,
                    order_id=trade.order_id,
                    exchange=trade.exchange,
                    executed_at=trade.executed_at,
                    metadata={"asset_class": trade.asset_class.value},
                ),
                position_id=position.id,
            )
            
        else:
            # Sell - find existing position
            existing = await position_service.get_position_by_symbol(
                portfolio_id, trade.symbol, PositionSide.LONG
            )
            
            if not existing:
                raise ValueError(f"No position found for {trade.symbol}")
            
            if trade.quantity > existing.quantity:
                raise ValueError(
                    f"Cannot sell {trade.quantity}, only have {existing.quantity}"
                )
            
            # Reduce position
            position, realized_pnl = await position_service.reduce_position(
                portfolio_id,
                existing.id,
                trade.quantity,
                trade.price,
            )
            
            # Add cash (proceeds - fee)
            proceeds = trade_value - trade.fee
            self._cash_balances[str(portfolio_id)] = cash_balance + proceeds
            
            # Create transaction
            transaction = await transaction_service.create_transaction(
                portfolio_id,
                TransactionCreate(
                    transaction_type=TransactionType.SELL,
                    symbol=trade.symbol,
                    side=PositionSide.LONG,
                    quantity=trade.quantity,
                    price=trade.price,
                    fee=trade.fee,
                    order_id=trade.order_id,
                    exchange=trade.exchange,
                    executed_at=trade.executed_at,
                    metadata={"asset_class": trade.asset_class.value},
                ),
                position_id=position.id,
                realized_pnl=realized_pnl,
            )
        
        # Update portfolio NAV
        await self._update_portfolio_nav(session, portfolio_id)
        
        logger.info(
            "Trade executed",
            portfolio_id=str(portfolio_id),
            symbol=trade.symbol,
            side=trade.side.value,
            quantity=float(trade.quantity),
            price=float(trade.price),
        )
        
        return position, transaction
    
    async def close_position(
        self,
        session: AsyncSession,
        portfolio_id: UUID,
        position_id: UUID,
        request: ClosePositionRequest,
    ) -> tuple[Position, Transaction]:
        """Close a position (full or partial)."""
        position_service = PositionService(session, self.cache, self.publisher)
        
        position = await position_service.get_position(portfolio_id, position_id)
        if not position:
            raise ValueError(f"Position {position_id} not found")
        
        quantity = request.quantity or position.quantity
        
        trade = TradeRequest(
            symbol=position.symbol,
            side=PositionSide.SHORT if position.side == "long" else PositionSide.LONG,
            quantity=quantity,
            price=request.price,
            asset_class=AssetClass(position.asset_class),
            fee=request.fee,
            order_id=request.order_id,
        )
        
        # Execute as sell
        trade.side = PositionSide.LONG  # Use LONG side for sell
        return await self.execute_trade(session, portfolio_id, trade)
    
    # =========================================================================
    # Cash Operations
    # =========================================================================
    
    async def deposit(
        self,
        session: AsyncSession,
        portfolio_id: UUID,
        request: DepositRequest,
    ) -> Transaction:
        """Deposit funds to portfolio."""
        transaction_service = TransactionService(session, self.publisher)
        
        # Add to cash balance
        current = self._cash_balances.get(str(portfolio_id), Decimal("0"))
        self._cash_balances[str(portfolio_id)] = current + request.amount
        
        # Create transaction
        transaction = await transaction_service.create_deposit(
            portfolio_id,
            request.amount,
            request.currency,
            request.notes,
            request.external_id,
        )
        
        # Update NAV
        await self._update_portfolio_nav(session, portfolio_id)
        
        # Update initial capital if first deposit
        portfolio_query = select(PortfolioModel).where(
            PortfolioModel.id == portfolio_id
        )
        result = await session.execute(portfolio_query)
        portfolio = result.scalar_one()
        
        if portfolio.initial_capital == 0:
            portfolio.initial_capital = request.amount
            portfolio.high_water_mark = request.amount
            await session.flush()
        
        logger.info(
            "Deposit completed",
            portfolio_id=str(portfolio_id),
            amount=float(request.amount),
        )
        
        return transaction
    
    async def withdraw(
        self,
        session: AsyncSession,
        portfolio_id: UUID,
        request: WithdrawalRequest,
    ) -> Transaction:
        """Withdraw funds from portfolio."""
        transaction_service = TransactionService(session, self.publisher)
        
        # Check balance
        current = self._cash_balances.get(str(portfolio_id), Decimal("0"))
        if request.amount > current:
            raise ValueError(
                f"Insufficient cash. Requested {request.amount}, available {current}"
            )
        
        # Deduct from cash balance
        self._cash_balances[str(portfolio_id)] = current - request.amount
        
        # Create transaction
        transaction = await transaction_service.create_withdrawal(
            portfolio_id,
            request.amount,
            request.currency,
            request.notes,
            request.external_id,
        )
        
        # Update NAV
        await self._update_portfolio_nav(session, portfolio_id)
        
        logger.info(
            "Withdrawal completed",
            portfolio_id=str(portfolio_id),
            amount=float(request.amount),
        )
        
        return transaction
    
    def get_cash_balance(self, portfolio_id: UUID) -> Decimal:
        """Get current cash balance."""
        return self._cash_balances.get(str(portfolio_id), Decimal("0"))
    
    # =========================================================================
    # Price Updates
    # =========================================================================
    
    async def update_prices(
        self,
        session: AsyncSession,
        portfolio_id: UUID,
        prices: Optional[Dict[str, Decimal]] = None,
    ) -> List[Position]:
        """Update position prices from market data."""
        position_service = PositionService(session, self.cache, self.publisher)
        
        if prices is None:
            # Fetch from market data service
            prices = await self._fetch_prices(portfolio_id, session)
        
        # Update positions
        updated = await position_service.update_prices(portfolio_id, prices)
        
        # Update weights
        positions = await position_service.get_positions(portfolio_id)
        positions_value = sum(p.market_value for p in positions)
        cash = self._cash_balances.get(str(portfolio_id), Decimal("0"))
        total_value = positions_value + cash
        
        await position_service.calculate_weights(portfolio_id, total_value)
        
        # Update NAV
        await self._update_portfolio_nav(session, portfolio_id)
        
        return updated
    
    async def _fetch_prices(
        self,
        portfolio_id: UUID,
        session: AsyncSession,
    ) -> Dict[str, Decimal]:
        """Fetch prices from market data service."""
        position_service = PositionService(session, self.cache, self.publisher)
        positions = await position_service.get_positions(portfolio_id)
        
        prices = {}
        for position in positions:
            # Try cache first
            cached_price = await self.cache.get_price(position.symbol)
            if cached_price:
                prices[position.symbol] = Decimal(str(cached_price))
                continue
            
            # Fetch from service
            try:
                response = await self.http_client.get(
                    f"{settings.market_data_service_url}/api/v1/prices/{position.symbol}"
                )
                if response.status_code == 200:
                    data = response.json()
                    price = Decimal(str(data.get("price", position.current_price)))
                    prices[position.symbol] = price
                    await self.cache.set_price(position.symbol, float(price))
                else:
                    prices[position.symbol] = position.current_price
            except Exception as e:
                logger.warning(
                    "Failed to fetch price",
                    symbol=position.symbol,
                    error=str(e),
                )
                prices[position.symbol] = position.current_price
        
        return prices
    
    # =========================================================================
    # Allocation
    # =========================================================================
    
    async def get_allocation(
        self,
        session: AsyncSession,
        portfolio_id: UUID,
    ) -> PortfolioAllocation:
        """Get portfolio allocation breakdown."""
        position_service = PositionService(session, self.cache, self.publisher)
        positions = await position_service.get_positions(portfolio_id)
        
        positions_value = sum(p.market_value for p in positions)
        cash = self._cash_balances.get(str(portfolio_id), Decimal("0"))
        total_value = positions_value + cash
        
        # By asset class
        asset_class_data: Dict[str, Dict] = {}
        for p in positions:
            ac = p.asset_class
            if ac not in asset_class_data:
                asset_class_data[ac] = {"value": Decimal("0"), "pnl": Decimal("0")}
            asset_class_data[ac]["value"] += p.market_value
            asset_class_data[ac]["pnl"] += p.unrealized_pnl
        
        by_asset_class = [
            AllocationItem(
                category=ac,
                value=data["value"],
                weight_pct=(data["value"] / total_value * 100) if total_value > 0 else Decimal("0"),
                pnl=data["pnl"],
                pnl_pct=(data["pnl"] / data["value"] * 100) if data["value"] > 0 else Decimal("0"),
            )
            for ac, data in asset_class_data.items()
        ]
        
        # By sector
        sector_data: Dict[str, Dict] = {}
        for p in positions:
            sector = p.sector or "unknown"
            if sector not in sector_data:
                sector_data[sector] = {"value": Decimal("0"), "pnl": Decimal("0")}
            sector_data[sector]["value"] += p.market_value
            sector_data[sector]["pnl"] += p.unrealized_pnl
        
        by_sector = [
            AllocationItem(
                category=sector,
                value=data["value"],
                weight_pct=(data["value"] / total_value * 100) if total_value > 0 else Decimal("0"),
                pnl=data["pnl"],
                pnl_pct=(data["pnl"] / data["value"] * 100) if data["value"] > 0 else Decimal("0"),
            )
            for sector, data in sector_data.items()
        ]
        
        # By exchange
        exchange_data: Dict[str, Dict] = {}
        for p in positions:
            exchange = p.exchange or "unknown"
            if exchange not in exchange_data:
                exchange_data[exchange] = {"value": Decimal("0"), "pnl": Decimal("0")}
            exchange_data[exchange]["value"] += p.market_value
            exchange_data[exchange]["pnl"] += p.unrealized_pnl
        
        by_exchange = [
            AllocationItem(
                category=ex,
                value=data["value"],
                weight_pct=(data["value"] / total_value * 100) if total_value > 0 else Decimal("0"),
                pnl=data["pnl"],
                pnl_pct=(data["pnl"] / data["value"] * 100) if data["value"] > 0 else Decimal("0"),
            )
            for ex, data in exchange_data.items()
        ]
        
        # Top positions
        sorted_positions = sorted(positions, key=lambda x: x.market_value, reverse=True)
        top_positions = [
            PositionSummary(
                id=p.id,
                symbol=p.symbol,
                asset_class=p.asset_class,
                side=p.side,
                quantity=p.quantity,
                current_price=p.current_price,
                market_value=p.market_value,
                unrealized_pnl=p.unrealized_pnl,
                unrealized_pnl_pct=p.unrealized_pnl_pct,
                weight_pct=p.weight_pct,
            )
            for p in sorted_positions[:10]
        ]
        
        return PortfolioAllocation(
            portfolio_id=portfolio_id,
            total_value=total_value,
            by_asset_class=by_asset_class,
            by_sector=by_sector,
            by_exchange=by_exchange,
            by_custodian=[],  # Similar implementation
            top_positions=top_positions,
            calculated_at=datetime.utcnow(),
        )
    
    # =========================================================================
    # Helper Methods
    # =========================================================================
    
    async def _update_portfolio_nav(
        self,
        session: AsyncSession,
        portfolio_id: UUID,
    ) -> None:
        """Update portfolio NAV."""
        nav_service = NAVService(session, self.cache, self.publisher)
        cash = self._cash_balances.get(str(portfolio_id), Decimal("0"))
        await nav_service.record_nav(portfolio_id, cash)
    
    def _model_to_schema(self, model: PortfolioModel) -> Portfolio:
        """Convert database model to Pydantic schema."""
        return Portfolio(
            id=model.id,
            name=model.name,
            description=model.description,
            owner_id=model.owner_id,
            portfolio_type=model.portfolio_type,
            base_currency=model.base_currency,
            is_active=model.is_active,
            is_paper=model.is_paper,
            initial_capital=model.initial_capital,
            current_nav=model.current_nav,
            high_water_mark=model.high_water_mark,
            management_fee_pct=model.management_fee_pct,
            performance_fee_pct=model.performance_fee_pct,
            created_at=model.created_at,
            updated_at=model.updated_at,
        )
