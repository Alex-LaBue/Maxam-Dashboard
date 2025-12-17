"""
Transaction Service

Business logic for transaction management.
"""

from datetime import datetime
from decimal import Decimal
from typing import List, Optional
from uuid import UUID, uuid4

import structlog
from sqlalchemy import and_, select, func
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.database import TransactionModel
from src.core.kafka import PortfolioEventPublisher
from src.models import (
    Transaction,
    TransactionCreate,
    TransactionSummary,
    TransactionType,
)

logger = structlog.get_logger()


class TransactionService:
    """Service for transaction management."""
    
    def __init__(
        self,
        session: AsyncSession,
        publisher: Optional[PortfolioEventPublisher] = None,
    ):
        self.session = session
        self.publisher = publisher or PortfolioEventPublisher()
    
    async def get_transactions(
        self,
        portfolio_id: UUID,
        transaction_type: Optional[TransactionType] = None,
        symbol: Optional[str] = None,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> tuple[List[Transaction], int]:
        """Get transactions with filters."""
        query = select(TransactionModel).where(
            TransactionModel.portfolio_id == portfolio_id
        )
        
        if transaction_type:
            query = query.where(
                TransactionModel.transaction_type == transaction_type.value
            )
        
        if symbol:
            query = query.where(TransactionModel.symbol == symbol)
        
        if start_date:
            query = query.where(TransactionModel.executed_at >= start_date)
        
        if end_date:
            query = query.where(TransactionModel.executed_at <= end_date)
        
        # Get total count
        count_query = select(func.count()).select_from(query.subquery())
        count_result = await self.session.execute(count_query)
        total = count_result.scalar() or 0
        
        # Get paginated results
        query = query.order_by(TransactionModel.executed_at.desc())
        query = query.limit(limit).offset(offset)
        
        result = await self.session.execute(query)
        transactions = result.scalars().all()
        
        return [self._model_to_schema(t) for t in transactions], total
    
    async def get_transaction(
        self,
        portfolio_id: UUID,
        transaction_id: UUID,
    ) -> Optional[Transaction]:
        """Get a specific transaction."""
        query = select(TransactionModel).where(
            and_(
                TransactionModel.id == transaction_id,
                TransactionModel.portfolio_id == portfolio_id,
            )
        )
        
        result = await self.session.execute(query)
        transaction = result.scalar_one_or_none()
        
        return self._model_to_schema(transaction) if transaction else None
    
    async def create_transaction(
        self,
        portfolio_id: UUID,
        data: TransactionCreate,
        position_id: Optional[UUID] = None,
        realized_pnl: Decimal = Decimal("0"),
    ) -> Transaction:
        """Create a new transaction."""
        # Calculate amount if not provided
        amount = data.amount
        if amount is None:
            amount = data.quantity * data.price
        
        # Calculate net amount
        net_amount = amount - data.fee
        if data.transaction_type in [TransactionType.SELL, TransactionType.WITHDRAWAL]:
            net_amount = amount - data.fee
        
        transaction = TransactionModel(
            id=uuid4(),
            portfolio_id=portfolio_id,
            position_id=position_id,
            transaction_type=data.transaction_type.value,
            symbol=data.symbol,
            side=data.side.value if data.side else None,
            quantity=data.quantity,
            price=data.price,
            amount=amount,
            fee=data.fee,
            net_amount=net_amount,
            realized_pnl=realized_pnl,
            order_id=data.order_id,
            external_id=data.external_id,
            exchange=data.exchange,
            notes=data.notes,
            metadata=data.metadata,
            executed_at=data.executed_at or datetime.utcnow(),
            created_at=datetime.utcnow(),
        )
        
        self.session.add(transaction)
        await self.session.flush()
        
        result = self._model_to_schema(transaction)
        
        # Publish event
        await self.publisher.publish_transaction(
            str(portfolio_id),
            result.model_dump(mode="json"),
        )
        
        logger.info(
            "Transaction created",
            portfolio_id=str(portfolio_id),
            transaction_id=str(transaction.id),
            type=data.transaction_type.value,
            amount=float(net_amount),
        )
        
        return result
    
    async def create_deposit(
        self,
        portfolio_id: UUID,
        amount: Decimal,
        currency: str = "USD",
        notes: Optional[str] = None,
        external_id: Optional[str] = None,
    ) -> Transaction:
        """Create a deposit transaction."""
        return await self.create_transaction(
            portfolio_id,
            TransactionCreate(
                transaction_type=TransactionType.DEPOSIT,
                amount=amount,
                notes=notes,
                external_id=external_id,
            ),
        )
    
    async def create_withdrawal(
        self,
        portfolio_id: UUID,
        amount: Decimal,
        currency: str = "USD",
        notes: Optional[str] = None,
        external_id: Optional[str] = None,
    ) -> Transaction:
        """Create a withdrawal transaction."""
        return await self.create_transaction(
            portfolio_id,
            TransactionCreate(
                transaction_type=TransactionType.WITHDRAWAL,
                amount=amount,
                notes=notes,
                external_id=external_id,
            ),
        )
    
    async def create_fee_transaction(
        self,
        portfolio_id: UUID,
        amount: Decimal,
        fee_type: str,
        notes: Optional[str] = None,
    ) -> Transaction:
        """Create a fee transaction."""
        return await self.create_transaction(
            portfolio_id,
            TransactionCreate(
                transaction_type=TransactionType.FEE,
                amount=amount,
                notes=notes or f"{fee_type} fee",
                metadata={"fee_type": fee_type},
            ),
        )
    
    async def get_trading_summary(
        self,
        portfolio_id: UUID,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> dict:
        """Get trading summary statistics."""
        query = select(TransactionModel).where(
            and_(
                TransactionModel.portfolio_id == portfolio_id,
                TransactionModel.transaction_type.in_(["buy", "sell"]),
            )
        )
        
        if start_date:
            query = query.where(TransactionModel.executed_at >= start_date)
        if end_date:
            query = query.where(TransactionModel.executed_at <= end_date)
        
        result = await self.session.execute(query)
        transactions = result.scalars().all()
        
        # Calculate statistics
        total_trades = len(transactions)
        buy_trades = [t for t in transactions if t.transaction_type == "buy"]
        sell_trades = [t for t in transactions if t.transaction_type == "sell"]
        
        total_buy_amount = sum(t.net_amount for t in buy_trades)
        total_sell_amount = sum(t.net_amount for t in sell_trades)
        total_fees = sum(t.fee for t in transactions)
        
        realized_pnl = sum(t.realized_pnl for t in sell_trades)
        winning_trades = [t for t in sell_trades if t.realized_pnl > 0]
        losing_trades = [t for t in sell_trades if t.realized_pnl < 0]
        
        win_rate = (
            len(winning_trades) / len(sell_trades) * 100
            if sell_trades else 0
        )
        
        avg_win = (
            sum(t.realized_pnl for t in winning_trades) / len(winning_trades)
            if winning_trades else Decimal("0")
        )
        
        avg_loss = (
            abs(sum(t.realized_pnl for t in losing_trades)) / len(losing_trades)
            if losing_trades else Decimal("0")
        )
        
        profit_factor = (
            sum(t.realized_pnl for t in winning_trades) / 
            abs(sum(t.realized_pnl for t in losing_trades))
            if losing_trades and sum(t.realized_pnl for t in losing_trades) != 0
            else float("inf") if winning_trades else 0
        )
        
        return {
            "total_trades": total_trades,
            "buy_trades": len(buy_trades),
            "sell_trades": len(sell_trades),
            "total_buy_amount": total_buy_amount,
            "total_sell_amount": total_sell_amount,
            "total_fees": total_fees,
            "realized_pnl": realized_pnl,
            "winning_trades": len(winning_trades),
            "losing_trades": len(losing_trades),
            "win_rate": win_rate,
            "average_win": avg_win,
            "average_loss": avg_loss,
            "profit_factor": profit_factor,
        }
    
    async def get_transactions_by_symbol(
        self,
        portfolio_id: UUID,
        symbol: str,
    ) -> List[Transaction]:
        """Get all transactions for a symbol."""
        query = select(TransactionModel).where(
            and_(
                TransactionModel.portfolio_id == portfolio_id,
                TransactionModel.symbol == symbol,
            )
        ).order_by(TransactionModel.executed_at)
        
        result = await self.session.execute(query)
        transactions = result.scalars().all()
        
        return [self._model_to_schema(t) for t in transactions]
    
    def _model_to_schema(self, model: TransactionModel) -> Transaction:
        """Convert database model to Pydantic schema."""
        return Transaction(
            id=model.id,
            portfolio_id=model.portfolio_id,
            position_id=model.position_id,
            transaction_type=model.transaction_type,
            symbol=model.symbol,
            side=model.side,
            quantity=model.quantity,
            price=model.price,
            amount=model.amount,
            fee=model.fee,
            net_amount=model.net_amount,
            realized_pnl=model.realized_pnl,
            order_id=model.order_id,
            external_id=model.external_id,
            exchange=model.exchange,
            notes=model.notes,
            metadata=model.metadata or {},
            executed_at=model.executed_at,
            created_at=model.created_at,
        )
