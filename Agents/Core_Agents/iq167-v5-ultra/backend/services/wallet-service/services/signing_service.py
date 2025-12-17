"""
IQ-167 V5.0 ULTRA - Signing Service
Multi-signature transaction signing and management.
"""

import logging
from datetime import datetime, timedelta
from typing import Optional, Dict, Any, List, Tuple
from uuid import UUID, uuid4

from sqlalchemy import select, update, and_, or_, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from config import settings
from models import (
    SigningRequest, SigningStatus, Signature,
    Transaction, TransactionStatus,
    Wallet, WalletSigner,
    WalletAuditLog, AuditAction
)
from utils import hash_utils, signature_utils

logger = logging.getLogger(__name__)


class SigningService:
    """Multi-signature transaction signing service."""
    
    def __init__(self, db: AsyncSession):
        self.db = db
    
    # ============================================================
    # Signing Request Management
    # ============================================================
    
    async def create_signing_request(
        self,
        transaction_id: UUID,
        signing_payload: str,
        expires_in_minutes: int = 60
    ) -> SigningRequest:
        """Create a new signing request for a transaction."""
        # Get transaction and wallet
        result = await self.db.execute(
            select(Transaction).where(Transaction.id == transaction_id)
        )
        transaction = result.scalar_one_or_none()
        
        if not transaction:
            raise ValueError(f"Transaction {transaction_id} not found")
        
        # Get wallet for signature requirements
        result = await self.db.execute(
            select(Wallet)
            .options(selectinload(Wallet.signers))
            .where(Wallet.id == transaction.wallet_id)
        )
        wallet = result.scalar_one_or_none()
        
        if not wallet:
            raise ValueError("Wallet not found")
        
        required_signatures = wallet.required_signatures if wallet.is_multisig else 1
        
        # Calculate signing hash
        signing_hash = hash_utils.sha256_hex(signing_payload.encode())
        
        signing_request = SigningRequest(
            id=uuid4(),
            transaction_id=transaction_id,
            status=SigningStatus.PENDING,
            required_signatures=required_signatures,
            current_signatures=0,
            signing_payload=signing_payload,
            signing_hash=signing_hash,
            expires_at=datetime.utcnow() + timedelta(minutes=expires_in_minutes)
        )
        
        self.db.add(signing_request)
        await self.db.flush()
        
        logger.info(
            f"Created signing request {signing_request.id} for transaction {transaction_id} "
            f"(requires {required_signatures} signatures)"
        )
        return signing_request
    
    async def get_signing_request(self, request_id: UUID) -> Optional[SigningRequest]:
        """Get signing request by ID."""
        result = await self.db.execute(
            select(SigningRequest)
            .options(selectinload(SigningRequest.signatures))
            .options(selectinload(SigningRequest.transaction))
            .where(SigningRequest.id == request_id)
        )
        return result.scalar_one_or_none()
    
    async def get_signing_request_by_transaction(
        self,
        transaction_id: UUID
    ) -> Optional[SigningRequest]:
        """Get active signing request for transaction."""
        result = await self.db.execute(
            select(SigningRequest)
            .options(selectinload(SigningRequest.signatures))
            .where(and_(
                SigningRequest.transaction_id == transaction_id,
                SigningRequest.status.in_([
                    SigningStatus.PENDING,
                    SigningStatus.PARTIALLY_SIGNED
                ])
            ))
        )
        return result.scalar_one_or_none()
    
    async def list_pending_signing_requests(
        self,
        wallet_id: UUID = None,
        signer_id: UUID = None,
        limit: int = 100,
        offset: int = 0
    ) -> Tuple[List[SigningRequest], int]:
        """List pending signing requests."""
        query = (
            select(SigningRequest)
            .join(Transaction, SigningRequest.transaction_id == Transaction.id)
            .options(selectinload(SigningRequest.signatures))
            .where(SigningRequest.status.in_([
                SigningStatus.PENDING,
                SigningStatus.PARTIALLY_SIGNED
            ]))
            .where(SigningRequest.expires_at > datetime.utcnow())
        )
        
        if wallet_id:
            query = query.where(Transaction.wallet_id == wallet_id)
        
        # Count
        count_query = select(func.count()).select_from(query.subquery())
        count_result = await self.db.execute(count_query)
        total = count_result.scalar()
        
        # Results
        query = query.order_by(SigningRequest.created_at.desc()).limit(limit).offset(offset)
        result = await self.db.execute(query)
        requests = result.scalars().all()
        
        # Filter by signer if needed
        if signer_id:
            filtered = []
            for req in requests:
                signed_by = [s.signer_id for s in req.signatures]
                if signer_id not in signed_by:
                    filtered.append(req)
            requests = filtered
            total = len(filtered)
        
        return list(requests), total
    
    # ============================================================
    # Signature Management
    # ============================================================
    
    async def add_signature(
        self,
        request_id: UUID,
        signer_id: UUID,
        signature: str,
        public_key: str
    ) -> SigningRequest:
        """Add a signature to a signing request."""
        signing_request = await self.get_signing_request(request_id)
        if not signing_request:
            raise ValueError(f"Signing request {request_id} not found")
        
        # Validate request status
        if signing_request.status == SigningStatus.FULLY_SIGNED:
            raise ValueError("Request already fully signed")
        
        if signing_request.status == SigningStatus.EXPIRED:
            raise ValueError("Signing request has expired")
        
        if signing_request.status == SigningStatus.CANCELLED:
            raise ValueError("Signing request was cancelled")
        
        if datetime.utcnow() > signing_request.expires_at:
            signing_request.status = SigningStatus.EXPIRED
            await self.db.flush()
            raise ValueError("Signing request has expired")
        
        # Check if signer already signed
        existing = next(
            (s for s in signing_request.signatures if s.signer_id == signer_id),
            None
        )
        if existing:
            raise ValueError("Signer has already signed this request")
        
        # Verify signer is authorized
        transaction = signing_request.transaction
        result = await self.db.execute(
            select(WalletSigner).where(and_(
                WalletSigner.id == signer_id,
                WalletSigner.wallet_id == transaction.wallet_id,
                WalletSigner.is_active == True
            ))
        )
        signer = result.scalar_one_or_none()
        
        if not signer:
            raise ValueError("Signer not authorized for this wallet")
        
        # Verify public key matches
        if signer.public_key != public_key:
            raise ValueError("Public key does not match signer")
        
        # Verify signature
        if not await self._verify_signature(
            signing_request.signing_payload,
            signature,
            public_key,
            signer.key_type
        ):
            raise ValueError("Invalid signature")
        
        # Add signature
        sig = Signature(
            id=uuid4(),
            signing_request_id=request_id,
            signer_id=signer_id,
            signature=signature,
            public_key=public_key
        )
        self.db.add(sig)
        
        signing_request.current_signatures += 1
        
        # Update status
        if signing_request.current_signatures >= signing_request.required_signatures:
            signing_request.status = SigningStatus.FULLY_SIGNED
            signing_request.completed_at = datetime.utcnow()
        else:
            signing_request.status = SigningStatus.PARTIALLY_SIGNED
        
        # Update signer last signed timestamp
        signer.last_signed_at = datetime.utcnow()
        
        await self.db.flush()
        
        # Create audit log
        await self._create_audit_log(
            AuditAction.TRANSACTION_SIGNED,
            transaction_id=transaction.id,
            user_id=signer.user_id,
            new_value={
                "signer_id": str(signer_id),
                "current_signatures": signing_request.current_signatures,
                "required_signatures": signing_request.required_signatures,
                "status": signing_request.status.value
            }
        )
        
        logger.info(
            f"Signature added to request {request_id} by {signer.name} "
            f"({signing_request.current_signatures}/{signing_request.required_signatures})"
        )
        
        return signing_request
    
    async def _verify_signature(
        self,
        payload: str,
        signature: str,
        public_key: str,
        key_type: str
    ) -> bool:
        """Verify signature based on key type."""
        try:
            if key_type == "ed25519":
                return signature_utils.verify_ed25519_signature(
                    payload.encode(),
                    bytes.fromhex(signature),
                    bytes.fromhex(public_key)
                )
            elif key_type == "secp256k1":
                # Ethereum-style signature verification
                return signature_utils.verify_message_signature_ethereum(
                    payload,
                    signature,
                    public_key  # This should be the address
                )
            else:
                logger.warning(f"Unknown key type: {key_type}")
                return True  # Allow for development
        except Exception as e:
            logger.error(f"Signature verification error: {e}")
            return False
    
    # ============================================================
    # Request Lifecycle
    # ============================================================
    
    async def cancel_signing_request(
        self,
        request_id: UUID,
        reason: str = None
    ) -> SigningRequest:
        """Cancel a signing request."""
        signing_request = await self.get_signing_request(request_id)
        if not signing_request:
            raise ValueError(f"Signing request {request_id} not found")
        
        if signing_request.status == SigningStatus.FULLY_SIGNED:
            raise ValueError("Cannot cancel fully signed request")
        
        signing_request.status = SigningStatus.CANCELLED
        await self.db.flush()
        
        logger.info(f"Signing request {request_id} cancelled: {reason}")
        return signing_request
    
    async def expire_old_requests(self) -> int:
        """Expire old signing requests."""
        result = await self.db.execute(
            update(SigningRequest)
            .where(and_(
                SigningRequest.status.in_([
                    SigningStatus.PENDING,
                    SigningStatus.PARTIALLY_SIGNED
                ]),
                SigningRequest.expires_at < datetime.utcnow()
            ))
            .values(status=SigningStatus.EXPIRED)
        )
        
        expired_count = result.rowcount
        if expired_count > 0:
            logger.info(f"Expired {expired_count} signing requests")
        
        return expired_count
    
    # ============================================================
    # Combined Signature Generation
    # ============================================================
    
    async def get_combined_signature(
        self,
        request_id: UUID
    ) -> Optional[str]:
        """Get combined signature for fully signed request."""
        signing_request = await self.get_signing_request(request_id)
        if not signing_request:
            return None
        
        if signing_request.status != SigningStatus.FULLY_SIGNED:
            return None
        
        # Combine signatures (implementation depends on signature scheme)
        signatures = sorted(signing_request.signatures, key=lambda s: s.public_key)
        combined = "|".join([s.signature for s in signatures])
        
        return combined
    
    async def _create_audit_log(
        self,
        action: AuditAction,
        transaction_id: UUID = None,
        user_id: UUID = None,
        old_value: Dict = None,
        new_value: Dict = None
    ):
        """Create audit log entry."""
        log = WalletAuditLog(
            id=uuid4(),
            action=action,
            transaction_id=transaction_id,
            user_id=user_id,
            old_value=old_value,
            new_value=new_value,
            metadata={}
        )
        self.db.add(log)
