"""
IQ-167 V5.0 ULTRA - Blockchain Client Utilities
Chain-specific interaction utilities for Solana, Ethereum, Bitcoin, etc.
"""

import logging
from abc import ABC, abstractmethod
from decimal import Decimal
from typing import Optional, Dict, Any, List, Tuple
from datetime import datetime

import httpx

from config import settings

logger = logging.getLogger(__name__)


class BlockchainClient(ABC):
    """Abstract base class for blockchain clients."""
    
    @abstractmethod
    async def get_balance(self, address: str, asset: Optional[str] = None) -> Decimal:
        """Get balance for an address."""
        pass
    
    @abstractmethod
    async def get_transaction(self, tx_hash: str) -> Optional[Dict[str, Any]]:
        """Get transaction details."""
        pass
    
    @abstractmethod
    async def get_transaction_status(self, tx_hash: str) -> Tuple[str, int]:
        """Get transaction status and confirmations."""
        pass
    
    @abstractmethod
    async def estimate_fee(self, tx_params: Dict[str, Any]) -> Dict[str, Any]:
        """Estimate transaction fee."""
        pass
    
    @abstractmethod
    async def broadcast_transaction(self, signed_tx: str) -> str:
        """Broadcast signed transaction."""
        pass
    
    @abstractmethod
    async def get_nonce(self, address: str) -> int:
        """Get nonce/sequence for address."""
        pass


class SolanaClient(BlockchainClient):
    """Solana blockchain client."""
    
    def __init__(self, rpc_url: str = None):
        self.rpc_url = rpc_url or settings.SOLANA_RPC_URL
        self.client = httpx.AsyncClient(timeout=30.0)
    
    async def _rpc_call(self, method: str, params: List = None) -> Dict[str, Any]:
        """Make RPC call to Solana."""
        payload = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": method,
            "params": params or []
        }
        
        response = await self.client.post(self.rpc_url, json=payload)
        response.raise_for_status()
        result = response.json()
        
        if "error" in result:
            raise Exception(f"RPC Error: {result['error']}")
        
        return result.get("result")
    
    async def get_balance(self, address: str, asset: Optional[str] = None) -> Decimal:
        """Get SOL or SPL token balance."""
        if asset and asset.upper() != "SOL":
            # SPL Token balance
            result = await self._rpc_call(
                "getTokenAccountsByOwner",
                [
                    address,
                    {"mint": asset},
                    {"encoding": "jsonParsed"}
                ]
            )
            if result and result.get("value"):
                for account in result["value"]:
                    info = account["account"]["data"]["parsed"]["info"]
                    return Decimal(info["tokenAmount"]["uiAmountString"])
            return Decimal(0)
        else:
            # SOL balance
            result = await self._rpc_call("getBalance", [address])
            lamports = result.get("value", 0)
            return Decimal(lamports) / Decimal(10**9)
    
    async def get_transaction(self, tx_hash: str) -> Optional[Dict[str, Any]]:
        """Get transaction details."""
        result = await self._rpc_call(
            "getTransaction",
            [tx_hash, {"encoding": "jsonParsed", "maxSupportedTransactionVersion": 0}]
        )
        return result
    
    async def get_transaction_status(self, tx_hash: str) -> Tuple[str, int]:
        """Get transaction status and confirmations."""
        result = await self._rpc_call("getSignatureStatuses", [[tx_hash]])
        
        if not result or not result.get("value") or not result["value"][0]:
            return "pending", 0
        
        status = result["value"][0]
        
        if status.get("err"):
            return "failed", 0
        
        confirmations = status.get("confirmations", 0)
        confirmation_status = status.get("confirmationStatus", "")
        
        if confirmation_status == "finalized":
            return "confirmed", 32
        elif confirmation_status == "confirmed":
            return "confirming", confirmations or 1
        else:
            return "pending", 0
    
    async def estimate_fee(self, tx_params: Dict[str, Any]) -> Dict[str, Any]:
        """Estimate transaction fee."""
        # Solana has relatively fixed fees
        # Priority fee can be added for faster processing
        base_fee = 5000  # lamports (0.000005 SOL)
        priority_fee = tx_params.get("priority_fee", 0)
        
        return {
            "base_fee": base_fee,
            "priority_fee": priority_fee,
            "total_fee": base_fee + priority_fee,
            "fee_sol": (base_fee + priority_fee) / 10**9
        }
    
    async def broadcast_transaction(self, signed_tx: str) -> str:
        """Broadcast signed transaction."""
        result = await self._rpc_call(
            "sendTransaction",
            [signed_tx, {"encoding": "base64", "preflightCommitment": "confirmed"}]
        )
        return result
    
    async def get_nonce(self, address: str) -> int:
        """Solana doesn't use nonces in the same way, return 0."""
        return 0
    
    async def get_recent_blockhash(self) -> str:
        """Get recent blockhash for transaction construction."""
        result = await self._rpc_call("getLatestBlockhash", [{"commitment": "finalized"}])
        return result["value"]["blockhash"]
    
    async def get_slot(self) -> int:
        """Get current slot."""
        return await self._rpc_call("getSlot")


class EthereumClient(BlockchainClient):
    """Ethereum blockchain client."""
    
    def __init__(self, rpc_url: str = None):
        self.rpc_url = rpc_url or settings.ETHEREUM_RPC_URL
        self.client = httpx.AsyncClient(timeout=30.0)
        self._request_id = 0
    
    async def _rpc_call(self, method: str, params: List = None) -> Any:
        """Make JSON-RPC call to Ethereum node."""
        self._request_id += 1
        payload = {
            "jsonrpc": "2.0",
            "id": self._request_id,
            "method": method,
            "params": params or []
        }
        
        response = await self.client.post(self.rpc_url, json=payload)
        response.raise_for_status()
        result = response.json()
        
        if "error" in result:
            raise Exception(f"RPC Error: {result['error']}")
        
        return result.get("result")
    
    async def get_balance(self, address: str, asset: Optional[str] = None) -> Decimal:
        """Get ETH or ERC-20 token balance."""
        if asset and asset.lower() != "eth":
            # ERC-20 token balance
            # Call balanceOf(address)
            data = f"0x70a08231000000000000000000000000{address[2:].lower()}"
            result = await self._rpc_call(
                "eth_call",
                [{"to": asset, "data": data}, "latest"]
            )
            balance_wei = int(result, 16) if result else 0
            # Assume 18 decimals, should be fetched from token contract
            return Decimal(balance_wei) / Decimal(10**18)
        else:
            # ETH balance
            result = await self._rpc_call("eth_getBalance", [address, "latest"])
            balance_wei = int(result, 16) if result else 0
            return Decimal(balance_wei) / Decimal(10**18)
    
    async def get_transaction(self, tx_hash: str) -> Optional[Dict[str, Any]]:
        """Get transaction details."""
        tx = await self._rpc_call("eth_getTransactionByHash", [tx_hash])
        if tx:
            receipt = await self._rpc_call("eth_getTransactionReceipt", [tx_hash])
            tx["receipt"] = receipt
        return tx
    
    async def get_transaction_status(self, tx_hash: str) -> Tuple[str, int]:
        """Get transaction status and confirmations."""
        receipt = await self._rpc_call("eth_getTransactionReceipt", [tx_hash])
        
        if not receipt:
            return "pending", 0
        
        # Check status
        status = int(receipt.get("status", "0x0"), 16)
        if status == 0:
            return "failed", 0
        
        # Get confirmations
        tx_block = int(receipt.get("blockNumber", "0x0"), 16)
        current_block = int(await self._rpc_call("eth_blockNumber"), 16)
        confirmations = current_block - tx_block + 1
        
        if confirmations >= settings.CONFIRMATION_REQUIREMENTS.get("ethereum", 12):
            return "confirmed", confirmations
        else:
            return "confirming", confirmations
    
    async def estimate_fee(self, tx_params: Dict[str, Any]) -> Dict[str, Any]:
        """Estimate transaction fee."""
        # Get gas price
        gas_price = await self._rpc_call("eth_gasPrice")
        gas_price_wei = int(gas_price, 16)
        
        # Get base fee and priority fee for EIP-1559
        try:
            latest_block = await self._rpc_call("eth_getBlockByNumber", ["latest", False])
            base_fee = int(latest_block.get("baseFeePerGas", "0x0"), 16)
        except:
            base_fee = gas_price_wei
        
        # Estimate gas
        gas_estimate = await self._rpc_call("eth_estimateGas", [tx_params])
        gas_limit = int(int(gas_estimate, 16) * settings.GAS_PRICE_BUFFER_PCT)
        
        # Calculate fees
        max_fee = min(gas_price_wei * 2, settings.MAX_GAS_PRICE_GWEI * 10**9)
        priority_fee = min(2 * 10**9, gas_price_wei // 10)  # 2 gwei or 10% of gas price
        
        return {
            "gas_limit": gas_limit,
            "gas_price_wei": gas_price_wei,
            "gas_price_gwei": gas_price_wei / 10**9,
            "base_fee_wei": base_fee,
            "priority_fee_wei": priority_fee,
            "max_fee_wei": max_fee,
            "estimated_cost_wei": gas_limit * gas_price_wei,
            "estimated_cost_eth": (gas_limit * gas_price_wei) / 10**18
        }
    
    async def broadcast_transaction(self, signed_tx: str) -> str:
        """Broadcast signed transaction."""
        if not signed_tx.startswith("0x"):
            signed_tx = "0x" + signed_tx
        result = await self._rpc_call("eth_sendRawTransaction", [signed_tx])
        return result
    
    async def get_nonce(self, address: str) -> int:
        """Get nonce for address."""
        result = await self._rpc_call("eth_getTransactionCount", [address, "pending"])
        return int(result, 16)
    
    async def get_block_number(self) -> int:
        """Get current block number."""
        result = await self._rpc_call("eth_blockNumber")
        return int(result, 16)


class BitcoinClient(BlockchainClient):
    """Bitcoin blockchain client using public APIs."""
    
    def __init__(self, api_url: str = None):
        self.api_url = api_url or "https://blockstream.info/api"
        self.client = httpx.AsyncClient(timeout=30.0)
    
    async def _api_call(self, endpoint: str) -> Any:
        """Make API call."""
        url = f"{self.api_url}/{endpoint}"
        response = await self.client.get(url)
        response.raise_for_status()
        return response.json()
    
    async def get_balance(self, address: str, asset: Optional[str] = None) -> Decimal:
        """Get BTC balance."""
        result = await self._api_call(f"address/{address}")
        funded = result.get("chain_stats", {}).get("funded_txo_sum", 0)
        spent = result.get("chain_stats", {}).get("spent_txo_sum", 0)
        balance_sats = funded - spent
        return Decimal(balance_sats) / Decimal(10**8)
    
    async def get_transaction(self, tx_hash: str) -> Optional[Dict[str, Any]]:
        """Get transaction details."""
        return await self._api_call(f"tx/{tx_hash}")
    
    async def get_transaction_status(self, tx_hash: str) -> Tuple[str, int]:
        """Get transaction status and confirmations."""
        tx = await self._api_call(f"tx/{tx_hash}")
        
        if not tx.get("status", {}).get("confirmed"):
            return "pending", 0
        
        # Get confirmations
        tx_block = tx["status"].get("block_height", 0)
        tip_height = await self._api_call("blocks/tip/height")
        confirmations = tip_height - tx_block + 1 if tx_block else 0
        
        required = settings.CONFIRMATION_REQUIREMENTS.get("bitcoin", 6)
        if confirmations >= required:
            return "confirmed", confirmations
        else:
            return "confirming", confirmations
    
    async def estimate_fee(self, tx_params: Dict[str, Any]) -> Dict[str, Any]:
        """Estimate transaction fee."""
        # Get fee estimates
        fees = await self._api_call("fee-estimates")
        
        # Estimate transaction size (simplified)
        inputs = tx_params.get("inputs", 1)
        outputs = tx_params.get("outputs", 2)
        tx_size = 10 + (148 * inputs) + (34 * outputs)  # P2PKH estimate
        
        return {
            "tx_size_bytes": tx_size,
            "fee_rate_fast": fees.get("1", 50),  # sat/vbyte for next block
            "fee_rate_medium": fees.get("3", 25),
            "fee_rate_slow": fees.get("6", 10),
            "estimated_fee_fast_sats": tx_size * fees.get("1", 50),
            "estimated_fee_fast_btc": (tx_size * fees.get("1", 50)) / 10**8
        }
    
    async def broadcast_transaction(self, signed_tx: str) -> str:
        """Broadcast signed transaction."""
        response = await self.client.post(
            f"{self.api_url}/tx",
            content=signed_tx,
            headers={"Content-Type": "text/plain"}
        )
        response.raise_for_status()
        return response.text
    
    async def get_nonce(self, address: str) -> int:
        """Bitcoin doesn't use nonces, return 0."""
        return 0
    
    async def get_utxos(self, address: str) -> List[Dict[str, Any]]:
        """Get UTXOs for address."""
        return await self._api_call(f"address/{address}/utxo")


class ChainClientFactory:
    """Factory for creating blockchain clients."""
    
    _clients: Dict[str, BlockchainClient] = {}
    
    @classmethod
    def get_client(cls, chain: str) -> BlockchainClient:
        """Get or create blockchain client for chain."""
        chain = chain.lower()
        
        if chain not in cls._clients:
            if chain == "solana":
                cls._clients[chain] = SolanaClient()
            elif chain in ["ethereum", "polygon", "arbitrum", "optimism", "bnb"]:
                rpc_urls = {
                    "ethereum": settings.ETHEREUM_RPC_URL,
                    "polygon": settings.POLYGON_RPC_URL,
                    "arbitrum": settings.ARBITRUM_RPC_URL,
                    "optimism": settings.OPTIMISM_RPC_URL,
                    "bnb": settings.BNB_RPC_URL,
                }
                cls._clients[chain] = EthereumClient(rpc_urls.get(chain))
            elif chain == "bitcoin":
                cls._clients[chain] = BitcoinClient()
            else:
                raise ValueError(f"Unsupported chain: {chain}")
        
        return cls._clients[chain]


# Export
chain_client_factory = ChainClientFactory()
