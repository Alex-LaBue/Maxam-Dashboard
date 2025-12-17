"""
IQ-167 V5.0 ULTRA - Custody Provider Integrations
Support for Fireblocks, BitGo, Ledger Vault, and internal custody.
"""

import logging
import hashlib
import time
import jwt
from abc import ABC, abstractmethod
from datetime import datetime
from decimal import Decimal
from typing import Optional, Dict, Any, List, Tuple
from uuid import UUID

import httpx

from config import settings

logger = logging.getLogger(__name__)


class CustodyProvider(ABC):
    """Abstract base class for custody providers."""
    
    @abstractmethod
    async def create_vault(self, name: str, **kwargs) -> Dict[str, Any]:
        """Create a new vault/wallet."""
        pass
    
    @abstractmethod
    async def get_vault(self, vault_id: str) -> Optional[Dict[str, Any]]:
        """Get vault details."""
        pass
    
    @abstractmethod
    async def create_address(self, vault_id: str, asset_id: str) -> Dict[str, Any]:
        """Create deposit address."""
        pass
    
    @abstractmethod
    async def get_balance(self, vault_id: str, asset_id: str) -> Dict[str, Any]:
        """Get asset balance."""
        pass
    
    @abstractmethod
    async def create_transaction(
        self,
        source_vault: str,
        destination: str,
        asset_id: str,
        amount: str,
        **kwargs
    ) -> Dict[str, Any]:
        """Create a new transaction."""
        pass
    
    @abstractmethod
    async def get_transaction(self, tx_id: str) -> Optional[Dict[str, Any]]:
        """Get transaction status."""
        pass
    
    @abstractmethod
    async def list_supported_assets(self) -> List[Dict[str, Any]]:
        """List supported assets."""
        pass


class FireblocksProvider(CustodyProvider):
    """Fireblocks custody provider integration."""
    
    def __init__(self):
        self.api_key = settings.FIREBLOCKS_API_KEY
        self.api_secret_path = settings.FIREBLOCKS_API_SECRET_PATH
        self.base_url = settings.FIREBLOCKS_BASE_URL
        self.client = httpx.AsyncClient(timeout=30.0)
        self._private_key = None
    
    def _load_private_key(self):
        """Load private key for API authentication."""
        if not self._private_key and self.api_secret_path:
            try:
                with open(self.api_secret_path, "r") as f:
                    self._private_key = f.read()
            except Exception as e:
                logger.error(f"Failed to load Fireblocks private key: {e}")
        return self._private_key
    
    def _sign_request(self, path: str, body: str = "") -> Dict[str, str]:
        """Sign API request with JWT."""
        private_key = self._load_private_key()
        if not private_key:
            raise ValueError("Fireblocks private key not configured")
        
        timestamp = int(time.time())
        nonce = hashlib.sha256(f"{timestamp}".encode()).hexdigest()
        
        # Create JWT token
        payload = {
            "uri": path,
            "nonce": nonce,
            "iat": timestamp,
            "exp": timestamp + 30,
            "sub": self.api_key,
            "bodyHash": hashlib.sha256(body.encode() if body else b"").hexdigest()
        }
        
        token = jwt.encode(payload, private_key, algorithm="RS256")
        
        return {
            "Authorization": f"Bearer {token}",
            "X-API-Key": self.api_key,
            "Content-Type": "application/json"
        }
    
    async def _request(
        self,
        method: str,
        path: str,
        body: Dict = None
    ) -> Dict[str, Any]:
        """Make authenticated request to Fireblocks API."""
        import json
        body_str = json.dumps(body) if body else ""
        headers = self._sign_request(path, body_str)
        
        url = f"{self.base_url}{path}"
        
        if method == "GET":
            response = await self.client.get(url, headers=headers)
        elif method == "POST":
            response = await self.client.post(url, headers=headers, content=body_str)
        elif method == "PUT":
            response = await self.client.put(url, headers=headers, content=body_str)
        else:
            raise ValueError(f"Unsupported method: {method}")
        
        response.raise_for_status()
        return response.json()
    
    async def create_vault(self, name: str, **kwargs) -> Dict[str, Any]:
        """Create a new vault account."""
        body = {
            "name": name,
            "hiddenOnUI": kwargs.get("hidden", False),
            "customerRefId": kwargs.get("customer_ref_id"),
            "autoFuel": kwargs.get("auto_fuel", False)
        }
        body = {k: v for k, v in body.items() if v is not None}
        
        result = await self._request("POST", "/v1/vault/accounts", body)
        return {
            "vault_id": result.get("id"),
            "name": result.get("name"),
            "provider": "fireblocks",
            "raw_response": result
        }
    
    async def get_vault(self, vault_id: str) -> Optional[Dict[str, Any]]:
        """Get vault account details."""
        try:
            result = await self._request("GET", f"/v1/vault/accounts/{vault_id}")
            return {
                "vault_id": result.get("id"),
                "name": result.get("name"),
                "assets": result.get("assets", []),
                "provider": "fireblocks",
                "raw_response": result
            }
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 404:
                return None
            raise
    
    async def create_address(self, vault_id: str, asset_id: str) -> Dict[str, Any]:
        """Create deposit address for asset in vault."""
        result = await self._request(
            "POST",
            f"/v1/vault/accounts/{vault_id}/{asset_id}/addresses"
        )
        return {
            "address": result.get("address"),
            "legacy_address": result.get("legacyAddress"),
            "tag": result.get("tag"),
            "provider": "fireblocks",
            "raw_response": result
        }
    
    async def get_balance(self, vault_id: str, asset_id: str) -> Dict[str, Any]:
        """Get asset balance in vault."""
        result = await self._request("GET", f"/v1/vault/accounts/{vault_id}/{asset_id}")
        return {
            "asset_id": asset_id,
            "total": result.get("total", "0"),
            "available": result.get("available", "0"),
            "pending": result.get("pending", "0"),
            "locked": result.get("lockedAmount", "0"),
            "provider": "fireblocks",
            "raw_response": result
        }
    
    async def create_transaction(
        self,
        source_vault: str,
        destination: str,
        asset_id: str,
        amount: str,
        **kwargs
    ) -> Dict[str, Any]:
        """Create a new transaction."""
        body = {
            "assetId": asset_id,
            "source": {
                "type": "VAULT_ACCOUNT",
                "id": source_vault
            },
            "destination": {
                "type": kwargs.get("destination_type", "ONE_TIME_ADDRESS"),
                "oneTimeAddress": {
                    "address": destination,
                    "tag": kwargs.get("destination_tag")
                }
            },
            "amount": amount,
            "note": kwargs.get("note", ""),
            "externalTxId": kwargs.get("external_id"),
            "treatAsGrossAmount": kwargs.get("gross_amount", False)
        }
        
        if kwargs.get("destination_type") == "VAULT_ACCOUNT":
            body["destination"] = {
                "type": "VAULT_ACCOUNT",
                "id": destination
            }
        
        result = await self._request("POST", "/v1/transactions", body)
        return {
            "tx_id": result.get("id"),
            "status": result.get("status"),
            "provider": "fireblocks",
            "raw_response": result
        }
    
    async def get_transaction(self, tx_id: str) -> Optional[Dict[str, Any]]:
        """Get transaction status."""
        try:
            result = await self._request("GET", f"/v1/transactions/{tx_id}")
            return {
                "tx_id": result.get("id"),
                "status": result.get("status"),
                "sub_status": result.get("subStatus"),
                "tx_hash": result.get("txHash"),
                "asset_id": result.get("assetId"),
                "amount": result.get("amount"),
                "fee": result.get("networkFee"),
                "source": result.get("source"),
                "destination": result.get("destination"),
                "created_at": result.get("createdAt"),
                "provider": "fireblocks",
                "raw_response": result
            }
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 404:
                return None
            raise
    
    async def list_supported_assets(self) -> List[Dict[str, Any]]:
        """List supported assets."""
        result = await self._request("GET", "/v1/supported_assets")
        return result


class BitGoProvider(CustodyProvider):
    """BitGo custody provider integration."""
    
    def __init__(self):
        self.access_token = settings.BITGO_ACCESS_TOKEN
        self.enterprise_id = settings.BITGO_ENTERPRISE_ID
        self.base_url = settings.BITGO_BASE_URL
        self.client = httpx.AsyncClient(timeout=30.0)
    
    async def _request(
        self,
        method: str,
        path: str,
        body: Dict = None
    ) -> Dict[str, Any]:
        """Make authenticated request to BitGo API."""
        headers = {
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json"
        }
        
        url = f"{self.base_url}{path}"
        
        if method == "GET":
            response = await self.client.get(url, headers=headers)
        elif method == "POST":
            response = await self.client.post(url, headers=headers, json=body)
        else:
            raise ValueError(f"Unsupported method: {method}")
        
        response.raise_for_status()
        return response.json()
    
    async def create_vault(self, name: str, **kwargs) -> Dict[str, Any]:
        """Create a new wallet."""
        coin = kwargs.get("coin", "btc")
        body = {
            "label": name,
            "enterprise": self.enterprise_id,
            "passphrase": kwargs.get("passphrase"),
        }
        
        result = await self._request("POST", f"/api/v2/{coin}/wallet", body)
        return {
            "vault_id": result.get("id"),
            "name": result.get("label"),
            "provider": "bitgo",
            "raw_response": result
        }
    
    async def get_vault(self, vault_id: str) -> Optional[Dict[str, Any]]:
        """Get wallet details."""
        # vault_id format: coin:wallet_id
        parts = vault_id.split(":")
        coin = parts[0] if len(parts) > 1 else "btc"
        wallet_id = parts[-1]
        
        try:
            result = await self._request("GET", f"/api/v2/{coin}/wallet/{wallet_id}")
            return {
                "vault_id": result.get("id"),
                "name": result.get("label"),
                "balance": result.get("balance"),
                "provider": "bitgo",
                "raw_response": result
            }
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 404:
                return None
            raise
    
    async def create_address(self, vault_id: str, asset_id: str) -> Dict[str, Any]:
        """Create deposit address."""
        parts = vault_id.split(":")
        coin = parts[0] if len(parts) > 1 else asset_id.lower()
        wallet_id = parts[-1]
        
        result = await self._request("POST", f"/api/v2/{coin}/wallet/{wallet_id}/address")
        return {
            "address": result.get("address"),
            "provider": "bitgo",
            "raw_response": result
        }
    
    async def get_balance(self, vault_id: str, asset_id: str) -> Dict[str, Any]:
        """Get wallet balance."""
        vault = await self.get_vault(vault_id)
        if vault:
            raw = vault.get("raw_response", {})
            return {
                "asset_id": asset_id,
                "total": str(raw.get("balance", 0)),
                "available": str(raw.get("spendableBalance", 0)),
                "pending": str(raw.get("pendingBalance", 0)),
                "provider": "bitgo"
            }
        return {"asset_id": asset_id, "total": "0", "available": "0", "provider": "bitgo"}
    
    async def create_transaction(
        self,
        source_vault: str,
        destination: str,
        asset_id: str,
        amount: str,
        **kwargs
    ) -> Dict[str, Any]:
        """Create a new transaction."""
        parts = source_vault.split(":")
        coin = parts[0] if len(parts) > 1 else asset_id.lower()
        wallet_id = parts[-1]
        
        body = {
            "recipients": [
                {
                    "address": destination,
                    "amount": amount
                }
            ],
            "walletPassphrase": kwargs.get("passphrase"),
            "comment": kwargs.get("note", "")
        }
        
        result = await self._request(
            "POST",
            f"/api/v2/{coin}/wallet/{wallet_id}/sendmany",
            body
        )
        return {
            "tx_id": result.get("txid"),
            "status": result.get("status"),
            "provider": "bitgo",
            "raw_response": result
        }
    
    async def get_transaction(self, tx_id: str) -> Optional[Dict[str, Any]]:
        """Get transaction status."""
        # Implementation depends on coin type
        return None
    
    async def list_supported_assets(self) -> List[Dict[str, Any]]:
        """List supported coins."""
        result = await self._request("GET", "/api/v2/coins")
        return result.get("coins", [])


class InternalCustodyProvider(CustodyProvider):
    """Internal custody management (self-custody)."""
    
    def __init__(self):
        from utils import encryption_manager, key_generator
        self.encryption = encryption_manager
        self.key_gen = key_generator
    
    async def create_vault(self, name: str, **kwargs) -> Dict[str, Any]:
        """Create internal vault reference."""
        from uuid import uuid4
        vault_id = str(uuid4())
        return {
            "vault_id": vault_id,
            "name": name,
            "provider": "internal",
            "created_at": datetime.utcnow().isoformat()
        }
    
    async def get_vault(self, vault_id: str) -> Optional[Dict[str, Any]]:
        """Get vault from database."""
        # This should query the database
        return {
            "vault_id": vault_id,
            "provider": "internal"
        }
    
    async def create_address(self, vault_id: str, asset_id: str) -> Dict[str, Any]:
        """Generate new address."""
        # This should use proper key derivation
        from utils import hd_wallet_utils
        
        # Generate address (simplified)
        address_data = {
            "vault_id": vault_id,
            "asset_id": asset_id,
            "provider": "internal"
        }
        
        # Chain-specific address generation would go here
        return address_data
    
    async def get_balance(self, vault_id: str, asset_id: str) -> Dict[str, Any]:
        """Get balance from blockchain."""
        # This should query the blockchain directly
        return {
            "asset_id": asset_id,
            "total": "0",
            "available": "0",
            "provider": "internal"
        }
    
    async def create_transaction(
        self,
        source_vault: str,
        destination: str,
        asset_id: str,
        amount: str,
        **kwargs
    ) -> Dict[str, Any]:
        """Create transaction for signing."""
        from uuid import uuid4
        tx_id = str(uuid4())
        
        return {
            "tx_id": tx_id,
            "status": "pending_signature",
            "source_vault": source_vault,
            "destination": destination,
            "asset_id": asset_id,
            "amount": amount,
            "provider": "internal"
        }
    
    async def get_transaction(self, tx_id: str) -> Optional[Dict[str, Any]]:
        """Get transaction from database."""
        return None
    
    async def list_supported_assets(self) -> List[Dict[str, Any]]:
        """List supported assets for internal custody."""
        return [
            {"id": "SOL", "name": "Solana", "chain": "solana"},
            {"id": "ETH", "name": "Ethereum", "chain": "ethereum"},
            {"id": "BTC", "name": "Bitcoin", "chain": "bitcoin"},
            {"id": "USDC", "name": "USD Coin", "chain": "ethereum"},
            {"id": "USDT", "name": "Tether", "chain": "ethereum"},
        ]


class CustodyProviderFactory:
    """Factory for creating custody providers."""
    
    _providers: Dict[str, CustodyProvider] = {}
    
    @classmethod
    def get_provider(cls, provider_name: str = None) -> CustodyProvider:
        """Get or create custody provider."""
        provider_name = provider_name or settings.CUSTODY_PROVIDER
        provider_name = provider_name.lower()
        
        if provider_name not in cls._providers:
            if provider_name == "fireblocks":
                cls._providers[provider_name] = FireblocksProvider()
            elif provider_name == "bitgo":
                cls._providers[provider_name] = BitGoProvider()
            elif provider_name == "internal":
                cls._providers[provider_name] = InternalCustodyProvider()
            else:
                raise ValueError(f"Unknown custody provider: {provider_name}")
        
        return cls._providers[provider_name]


# Export
custody_provider_factory = CustodyProviderFactory()
