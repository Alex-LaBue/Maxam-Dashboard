"""
Position Service

Business logic for position management.
"""

from datetime import datetime
from decimal import Decimal
from typing import Dict, List, Optional
from uuid import UUID, uuid4

import structlog
from sqlalchemy import and_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.config import settings
from src.core.database import PositionModel, TaxLotModel
from src.core.redis import PortfolioCache
from src.core.kafka import PortfolioEventPublisher
from src.models import (
    AssetClass,
    Position,
    PositionCreate,
    PositionSide,
    PositionSummary,
    PositionUpdate,
    PnLMethod,
    TaxLot,
)

logger = structlog.get_logger()


class PositionService:
    """Service for position management."""
    
    def __init__(
        self,
        session: AsyncSession,
        cache: Optional[PortfolioCache] = None,
        publisher: Optional[PortfolioEventPublisher] = None,
    ):
        self.session = session
        self.cache = cache or PortfolioCache()
        self.publisher = publisher or PortfolioEventPublisher()
        self.pnl_method = PnLMethod(settings.pnl_calculation_method)
    
    async def get_positions(
        self,
        portfolio_id: UUID,
        include_closed: bool = False,
    ) -> List[Position]:
        """Get all positions for a portfolio."""
        # Try cache first
        if not include_closed:
            cached = await self.cache.get_positions(str(portfolio_id))
            if cached:
                return [Position(**p) for p in cached]
        
        # Query database
        query = select(PositionModel).where(
            PositionModel.portfolio_id == portfolio_id
        )
        
        if not include_closed:
            query = query.where(PositionModel.is_open == True)
        
        result = await self.session.execute(query)
        positions = result.scalars().all()
        
        position_list = [self._model_to_schema(p) for p in positions]
        
        # Cache open positions
        if not include_closed and position_list:
            await self.cache.set_positions(
                str(portfolio_id),
                [p.model_dump(mode="json") for p in position_list],
            )
        
        return position_list
    
    async def get_position(
        self,
        portfolio_id: UUID,
        position_id: UUID,
    ) -> Optional[Position]:
        """Get a specific position."""
        query = select(PositionModel).where(
            and_(
                PositionModel.id == position_id,
                PositionModel.portfolio_id == portfolio_id,
            )
        )
        
        result = await self.session.execute(query)
        position = result.scalar_one_or_none()
        
        return self._model_to_schema(position) if position else None
    
    async def get_position_by_symbol(
        self,
        portfolio_id: UUID,
        symbol: str,
        side: PositionSide = PositionSide.LONG,
    ) -> Optional[Position]:
        """Get position by symbol and side."""
        query = select(PositionModel).where(
            and_(
                PositionModel.portfolio_id == portfolio_id,
                PositionModel.symbol == symbol,
                PositionModel.side == side.value,
                PositionModel.is_open == True,
            )
        )
        
        result = await self.session.execute(query)
        position = result.scalar_one_or_none()
        
        return self._model_to_schema(position) if position else None
    
    async def open_position(
        self,
        portfolio_id: UUID,
        data: PositionCreate,
    ) -> Position:
        """Open a new position or add to existing."""
        # Check for existing position
        existing = await self.get_position_by_symbol(
            portfolio_id, data.symbol, data.side
        )
        
        if existing:
            # Add to existing position
            return await self.add_to_position(
                portfolio_id,
                existing.id,
                data.quantity,
                data.entry_price,
            )
        
        # Create new position
        cost_basis = data.quantity * data.entry_price
        
        position = PositionModel(
            id=uuid4(),
            portfolio_id=portfolio_id,
            symbol=data.symbol,
            asset_class=data.asset_class.value,
            asset_subclass=data.asset_subclass,
            side=data.side.value,
            quantity=data.quantity,
            average_entry_price=data.entry_price,
            current_price=data.entry_price,
            market_value=cost_basis,
            cost_basis=cost_basis,
            unrealized_pnl=Decimal("0"),
            unrealized_pnl_pct=Decimal("0"),
            realized_pnl=Decimal("0"),
            sector=data.sector,
            exchange=data.exchange,
            custodian=data.custodian,
            is_open=True,
            opened_at=datetime.utcnow(),
        )
        
        self.session.add(position)
        await self.session.flush()
        
        # Create tax lot
        tax_lot = TaxLotModel(
            id=uuid4(),
            position_id=position.id,
            quantity=data.quantity,
            remaining_quantity=data.quantity,
            cost_per_unit=data.entry_price,
            total_cost=cost_basis,
            is_closed=False,
            acquired_at=datetime.utcnow(),
        )
        
        self.session.add(tax_lot)
        await self.session.flush()
        
        # Invalidate cache
        await self.cache.invalidate_portfolio(str(portfolio_id))
        
        # Publish event
        result = self._model_to_schema(position)
        await self.publisher.publish_position_update(
            str(portfolio_id),
            result.model_dump(mode="json"),
        )
        
        logger.info(
            "Position opened",
            portfolio_id=str(portfolio_id),
            symbol=data.symbol,
            quantity=float(data.quantity),
        )
        
        return result
    
    async def add_to_position(
        self,
        portfolio_id: UUID,
        position_id: UUID,
        quantity: Decimal,
        price: Decimal,
    ) -> Position:
        """Add to existing position (average in)."""
        query = select(PositionModel).where(
            and_(
                PositionModel.id == position_id,
                PositionModel.portfolio_id == portfolio_id,
            )
        ).with_for_update()
        
        result = await self.session.execute(query)
        position = result.scalar_one_or_none()
        
        if not position:
            raise ValueError(f"Position {position_id} not found")
        
        if not position.is_open:
            raise ValueError("Cannot add to closed position")
        
        # Calculate new average price
        old_value = position.quantity * position.average_entry_price
        new_value = quantity * price
        new_quantity = position.quantity + quantity
        new_avg_price = (old_value + new_value) / new_quantity
        
        # Update position
        position.quantity = new_quantity
        position.average_entry_price = new_avg_price
        position.cost_basis = new_quantity * new_avg_price
        position.market_value = new_quantity * position.current_price
        position.unrealized_pnl = position.market_value - position.cost_basis
        position.unrealized_pnl_pct = (
            (position.unrealized_pnl / position.cost_basis * 100)
            if position.cost_basis > 0 else Decimal("0")
        )
        position.updated_at = datetime.utcnow()
        
        # Create new tax lot
        tax_lot = TaxLotModel(
            id=uuid4(),
            position_id=position.id,
            quantity=quantity,
            remaining_quantity=quantity,
            cost_per_unit=price,
            total_cost=quantity * price,
            is_closed=False,
            acquired_at=datetime.utcnow(),
        )
        
        self.session.add(tax_lot)
        await self.session.flush()
        
        # Invalidate cache
        await self.cache.invalidate_portfolio(str(portfolio_id))
        
        result = self._model_to_schema(position)
        await self.publisher.publish_position_update(
            str(portfolio_id),
            result.model_dump(mode="json"),
        )
        
        logger.info(
            "Position increased",
            portfolio_id=str(portfolio_id),
            position_id=str(position_id),
            quantity_added=float(quantity),
            new_quantity=float(new_quantity),
        )
        
        return result
    
    async def reduce_position(
        self,
        portfolio_id: UUID,
        position_id: UUID,
        quantity: Decimal,
        price: Decimal,
    ) -> tuple[Position, Decimal]:
        """Reduce position and calculate realized P&L."""
        query = select(PositionModel).where(
            and_(
                PositionModel.id == position_id,
                PositionModel.portfolio_id == portfolio_id,
            )
        ).with_for_update()
        
        result = await self.session.execute(query)
        position = result.scalar_one_or_none()
        
        if not position:
            raise ValueError(f"Position {position_id} not found")
        
        if quantity > position.quantity:
            raise ValueError("Cannot reduce by more than position quantity")
        
        # Calculate realized P&L based on method
        realized_pnl = await self._calculate_realized_pnl(
            position_id, quantity, price
        )
        
        # Update position
        new_quantity = position.quantity - quantity
        
        if new_quantity == 0:
            # Close position
            position.quantity = Decimal("0")
            position.market_value = Decimal("0")
            position.unrealized_pnl = Decimal("0")
            position.unrealized_pnl_pct = Decimal("0")
            position.realized_pnl += realized_pnl
            position.is_open = False
            position.closed_at = datetime.utcnow()
        else:
            # Partial close
            position.quantity = new_quantity
            position.cost_basis = new_quantity * position.average_entry_price
            position.market_value = new_quantity * position.current_price
            position.unrealized_pnl = position.market_value - position.cost_basis
            position.unrealized_pnl_pct = (
                (position.unrealized_pnl / position.cost_basis * 100)
                if position.cost_basis > 0 else Decimal("0")
            )
            position.realized_pnl += realized_pnl
        
        position.updated_at = datetime.utcnow()
        await self.session.flush()
        
        # Invalidate cache
        await self.cache.invalidate_portfolio(str(portfolio_id))
        
        result = self._model_to_schema(position)
        await self.publisher.publish_position_update(
            str(portfolio_id),
            result.model_dump(mode="json"),
        )
        
        logger.info(
            "Position reduced",
            portfolio_id=str(portfolio_id),
            position_id=str(position_id),
            quantity_sold=float(quantity),
            realized_pnl=float(realized_pnl),
        )
        
        return result, realized_pnl
    
    async def close_position(
        self,
        portfolio_id: UUID,
        position_id: UUID,
        price: Decimal,
    ) -> tuple[Position, Decimal]:
        """Close entire position."""
        position = await self.get_position(portfolio_id, position_id)
        
        if not position:
            raise ValueError(f"Position {position_id} not found")
        
        return await self.reduce_position(
            portfolio_id, position_id, position.quantity, price
        )
    
    async def update_prices(
        self,
        portfolio_id: UUID,
        prices: Dict[str, Decimal],
    ) -> List[Position]:
        """Update current prices for all positions."""
        positions = await self.get_positions(portfolio_id)
        updated = []
        
        for position in positions:
            if position.symbol in prices:
                new_price = prices[position.symbol]
                
                await self.session.execute(
                    update(PositionModel)
                    .where(PositionModel.id == position.id)
                    .values(
                        current_price=new_price,
                        market_value=position.quantity * new_price,
                        unrealized_pnl=(
                            position.quantity * new_price - position.cost_basis
                        ),
                        unrealized_pnl_pct=(
                            ((position.quantity * new_price - position.cost_basis) 
                             / position.cost_basis * 100)
                            if position.cost_basis > 0 else Decimal("0")
                        ),
                        updated_at=datetime.utcnow(),
                    )
                )
                
                # Update position object
                position.current_price = new_price
                position.market_value = position.quantity * new_price
                position.unrealized_pnl = position.market_value - position.cost_basis
                updated.append(position)
        
        await self.session.flush()
        
        # Invalidate cache
        await self.cache.invalidate_portfolio(str(portfolio_id))
        
        return updated
    
    async def calculate_weights(
        self,
        portfolio_id: UUID,
        total_value: Decimal,
    ) -> None:
        """Calculate and update position weights."""
        positions = await self.get_positions(portfolio_id)
        
        for position in positions:
            weight = (
                (position.market_value / total_value * 100)
                if total_value > 0 else Decimal("0")
            )
            
            await self.session.execute(
                update(PositionModel)
                .where(PositionModel.id == position.id)
                .values(weight_pct=weight, updated_at=datetime.utcnow())
            )
        
        await self.session.flush()
        await self.cache.invalidate_portfolio(str(portfolio_id))
    
    async def get_tax_lots(
        self,
        position_id: UUID,
        include_closed: bool = False,
    ) -> List[TaxLot]:
        """Get tax lots for a position."""
        query = select(TaxLotModel).where(
            TaxLotModel.position_id == position_id
        )
        
        if not include_closed:
            query = query.where(TaxLotModel.is_closed == False)
        
        query = query.order_by(TaxLotModel.acquired_at)
        
        result = await self.session.execute(query)
        lots = result.scalars().all()
        
        return [
            TaxLot(
                id=lot.id,
                position_id=lot.position_id,
                quantity=lot.quantity,
                remaining_quantity=lot.remaining_quantity,
                cost_per_unit=lot.cost_per_unit,
                total_cost=lot.total_cost,
                is_closed=lot.is_closed,
                acquired_at=lot.acquired_at,
                closed_at=lot.closed_at,
                realized_pnl=lot.realized_pnl,
            )
            for lot in lots
        ]
    
    async def _calculate_realized_pnl(
        self,
        position_id: UUID,
        quantity: Decimal,
        sell_price: Decimal,
    ) -> Decimal:
        """Calculate realized P&L using configured method."""
        lots = await self.get_tax_lots(position_id)
        
        if not lots:
            return Decimal("0")
        
        # Sort based on method
        if self.pnl_method == PnLMethod.LIFO:
            lots = sorted(lots, key=lambda x: x.acquired_at, reverse=True)
        # FIFO is default order (oldest first)
        
        remaining_to_sell = quantity
        total_cost_basis = Decimal("0")
        
        for lot in lots:
            if remaining_to_sell <= 0:
                break
            
            lot_model = await self.session.get(TaxLotModel, lot.id)
            if not lot_model:
                continue
            
            sell_from_lot = min(remaining_to_sell, lot_model.remaining_quantity)
            
            if sell_from_lot > 0:
                total_cost_basis += sell_from_lot * lot_model.cost_per_unit
                lot_model.remaining_quantity -= sell_from_lot
                remaining_to_sell -= sell_from_lot
                
                if lot_model.remaining_quantity == 0:
                    lot_model.is_closed = True
                    lot_model.closed_at = datetime.utcnow()
                
                # Calculate P&L for this lot portion
                lot_pnl = sell_from_lot * (sell_price - lot_model.cost_per_unit)
                lot_model.realized_pnl += lot_pnl
        
        await self.session.flush()
        
        # Total realized P&L
        proceeds = quantity * sell_price
        realized_pnl = proceeds - total_cost_basis
        
        return realized_pnl
    
    def _model_to_schema(self, model: PositionModel) -> Position:
        """Convert database model to Pydantic schema."""
        return Position(
            id=model.id,
            portfolio_id=model.portfolio_id,
            symbol=model.symbol,
            asset_class=model.asset_class,
            asset_subclass=model.asset_subclass,
            side=model.side,
            quantity=model.quantity,
            average_entry_price=model.average_entry_price,
            current_price=model.current_price,
            market_value=model.market_value,
            cost_basis=model.cost_basis,
            unrealized_pnl=model.unrealized_pnl,
            unrealized_pnl_pct=model.unrealized_pnl_pct,
            realized_pnl=model.realized_pnl,
            weight_pct=model.weight_pct,
            sector=model.sector,
            exchange=model.exchange,
            custodian=model.custodian,
            is_open=model.is_open,
            opened_at=model.opened_at,
            closed_at=model.closed_at,
            updated_at=model.updated_at,
        )
