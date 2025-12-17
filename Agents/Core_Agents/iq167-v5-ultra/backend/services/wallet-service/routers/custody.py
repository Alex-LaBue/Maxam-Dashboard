"""
IQ-167 V5.0 ULTRA - Custody Router
Custody provider integration API endpoints.
"""

from datetime import datetime
from typing import Optional, List, Dict, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db_session
from models import CustodyProvider
from providers import custody_provider_factory

router = APIRouter()


# ============================================================
# Request/Response Models
# ============================================================

class CustodyVaultRequest(BaseModel):
    """Request model for creating custody vault."""
    name: str = Field(..., min_length=1, max_length=100)
    provider: CustodyProvider = CustodyProvider.INTERNAL
    metadata: Optional[Dict[str, Any]] = None


class CustodyAddressRequest(BaseModel):
    """Request model for creating custody address."""
    vault_id: str
    asset_id: str


class CustodyTransactionRequest(BaseModel):
    """Request model for custody transaction."""
    source_vault: str
    destination: str
    asset_id: str
    amount: str
    destination_type: str = "ONE_TIME_ADDRESS"
    note: Optional[str] = None
    external_id: Optional[str] = None


# ============================================================
# Custody Endpoints
# ============================================================

@router.get("/providers")
async def list_providers():
    """List available custody providers."""
    return {
        "providers": [
            {
                "id": "internal",
                "name": "Internal Custody",
                "description": "Self-custody with local key management"
            },
            {
                "id": "fireblocks",
                "name": "Fireblocks",
                "description": "Enterprise custody solution"
            },
            {
                "id": "bitgo",
                "name": "BitGo",
                "description": "Multi-signature custody"
            },
            {
                "id": "ledger_vault",
                "name": "Ledger Vault",
                "description": "Hardware security module custody"
            }
        ]
    }


@router.get("/assets")
async def list_supported_assets(
    provider: CustodyProvider = CustodyProvider.INTERNAL
):
    """List supported assets for a custody provider."""
    try:
        custody = custody_provider_factory.get_provider(provider.value)
        assets = await custody.list_supported_assets()
        return {"provider": provider.value, "assets": assets}
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )


@router.post("/vaults")
async def create_custody_vault(
    request: CustodyVaultRequest
):
    """Create a vault in the custody provider."""
    try:
        custody = custody_provider_factory.get_provider(request.provider.value)
        result = await custody.create_vault(
            name=request.name,
            **(request.metadata or {})
        )
        return result
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )


@router.get("/vaults/{vault_id}")
async def get_custody_vault(
    vault_id: str,
    provider: CustodyProvider = CustodyProvider.INTERNAL
):
    """Get vault details from custody provider."""
    try:
        custody = custody_provider_factory.get_provider(provider.value)
        result = await custody.get_vault(vault_id)
        
        if not result:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Vault not found"
            )
        
        return result
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )


@router.post("/addresses")
async def create_custody_address(
    request: CustodyAddressRequest,
    provider: CustodyProvider = CustodyProvider.INTERNAL
):
    """Create an address in custody vault."""
    try:
        custody = custody_provider_factory.get_provider(provider.value)
        result = await custody.create_address(
            vault_id=request.vault_id,
            asset_id=request.asset_id
        )
        return result
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )


@router.get("/balances/{vault_id}/{asset_id}")
async def get_custody_balance(
    vault_id: str,
    asset_id: str,
    provider: CustodyProvider = CustodyProvider.INTERNAL
):
    """Get balance from custody provider."""
    try:
        custody = custody_provider_factory.get_provider(provider.value)
        result = await custody.get_balance(vault_id, asset_id)
        return result
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )


@router.post("/transactions")
async def create_custody_transaction(
    request: CustodyTransactionRequest,
    provider: CustodyProvider = CustodyProvider.INTERNAL
):
    """Create a transaction through custody provider."""
    try:
        custody = custody_provider_factory.get_provider(provider.value)
        result = await custody.create_transaction(
            source_vault=request.source_vault,
            destination=request.destination,
            asset_id=request.asset_id,
            amount=request.amount,
            destination_type=request.destination_type,
            note=request.note,
            external_id=request.external_id
        )
        return result
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )


@router.get("/transactions/{tx_id}")
async def get_custody_transaction(
    tx_id: str,
    provider: CustodyProvider = CustodyProvider.INTERNAL
):
    """Get transaction status from custody provider."""
    try:
        custody = custody_provider_factory.get_provider(provider.value)
        result = await custody.get_transaction(tx_id)
        
        if not result:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Transaction not found"
            )
        
        return result
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
