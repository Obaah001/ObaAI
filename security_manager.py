"""
Security Manager System
Handles authentication, authorization, encryption, and observability
"""

import asyncio
import logging
from typing import Dict, Any, List, Optional, Set
from datetime import datetime, timedelta
from enum import Enum
import hashlib
import secrets

logger = logging.getLogger(__name__)


# ==================== Security Manager ====================

class Permission(Enum):
    """System permissions"""
    READ = "read"
    WRITE = "write"
    EXECUTE = "execute"
    ADMIN = "admin"


class SecurityManager:
    """
    Handles all security concerns:
    - Authentication
    - Authorization (RBAC)
    - Audit logging
    - Encryption
    """
    
    def __init__(self, config):
        self.config = config
        
        # Access control
        self.roles: Dict[str, Set[Permission]] = {}
        self.user_roles: Dict[str, str] = {}
        
        # API keys
        self.api_keys: Dict[str, Dict[str, Any]] = {}
        
        # Audit log
        self.audit_enabled = config.audit_logging_enabled
        
        # Rate limiting
        self.rate_limits: Dict[str, List[float]] = {}
    
    async def initialize(self):
        """Initialize security system"""
        try:
            # Define default roles
            self.roles['admin'] = {
                Permission.READ,
                Permission.WRITE,
                Permission.EXECUTE,
                Permission.ADMIN
            }
            self.roles['node'] = {
                Permission.READ,
                Permission.WRITE,
                Permission.EXECUTE
            }
            self.roles['viewer'] = {
                Permission.READ
            }
            
            logger.info("Security manager initialized")
            
        except Exception as e:
            logger.error(f"Failed to initialize security: {e}")
            raise
    
    # ==================== Authentication ====================
    
    def generate_api_key(
        self,
        owner: str,
        role: str = 'node',
        expires_days: Optional[int] = None
    ) -> str:
        """Generate new API key"""
        api_key = f"sk_{secrets.token_urlsafe(32)}"
        
        expires_at = None
        if expires_days:
            expires_at = (datetime.now() + timedelta(days=expires_days)).isoformat()
        
        self.api_keys[api_key] = {
            'owner': owner,
            'role': role,
            'created_at': datetime.now().isoformat(),
            'expires_at': expires_at,
            'active': True
        }
        
        logger.info(f"Generated API key for {owner} with role {role}")
        return api_key
    
    def validate_api_key(self, api_key: str) -> Optional[Dict[str, Any]]:
        """Validate API key and return metadata"""
        if api_key not in self.api_keys:
            return None
        
        key_data = self.api_keys[api_key]
        
        # Check if active
        if not key_data['active']:
            return None
        
        # Check expiration
        if key_data['expires_at']:
            expires = datetime.fromisoformat(key_data['expires_at'])
            if datetime.now() > expires:
                return None
        
        return key_data
    
    def revoke_api_key(self, api_key: str) -> bool:
        """Revoke API key"""
        if api_key in self.api_keys:
            self.api_keys[api_key]['active'] = False
            logger.info(f"Revoked API key: {api_key[:12]}...")
            return True
        return False
    
    # ==================== Authorization ====================
    
    def check_permission(
        self,
        user_or_key: str,
        permission: Permission
    ) -> bool:
        """Check if user/key has permission"""
        # Get role
        if user_or_key.startswith('sk_'):
            # API key
            key_data = self.validate_api_key(user_or_key)
            if not key_data:
                return False
            role = key_data['role']
        else:
            # User
            role = self.user_roles.get(user_or_key)
        
        if not role:
            return False
        
        # Check if role has permission
        role_permissions = self.roles.get(role, set())
        return permission in role_permissions
    
    def assign_role(self, user: str, role: str):
        """Assign role to user"""
        if role not in self.roles:
            raise ValueError(f"Unknown role: {role}")
        
        self.user_roles[user] = role
        logger.info(f"Assigned role {role} to {user}")
    
    # ==================== Rate Limiting ====================
    
    def check_rate_limit(
        self,
        identifier: str,
        max_requests: int = 100,
        window_seconds: int = 60
    ) -> bool:
        """Check if identifier exceeds rate limit"""
        now = datetime.now().timestamp()
        
        # Get request history
        if identifier not in self.rate_limits:
            self.rate_limits[identifier] = []
        
        requests = self.rate_limits[identifier]
        
        # Remove old requests
        cutoff = now - window_seconds
        requests = [ts for ts in requests if ts > cutoff]
        self.rate_limits[identifier] = requests
        
        # Check limit
        if len(requests) >= max_requests:
            return False
        
        # Add current request
        requests.append(now)
        return True
    
    # ==================== Audit Logging ====================
    
    async def audit_log(
        self,
        action: str,
        actor: str,
        resource: str,
        details: Optional[Dict[str, Any]] = None
    ):
        """Log security-relevant action"""
        if not self.audit_enabled:
            return
        
        log_entry = {
            'timestamp': datetime.now().isoformat(),
            'action': action,
            'actor': actor,
            'resource': resource,
            'details': details or {}
        }
        
        # In production, write to secure audit log storage
        logger.info(f"AUDIT: {action} by {actor} on {resource}")
    
    # ==================== Encryption ====================
    
    def hash_data(self, data: str) -> str:
        """Hash sensitive data"""
        return hashlib.sha256(data.encode()).hexdigest()
    
    # ==================== Health ====================
    
    async def health_check(self):
        """Check security system health"""
        from environment_core import ComponentStatus
        return ComponentStatus.HEALTHY
    
    async def shutdown(self):
        """Cleanup security resources"""
        logger.info("Security manager shutdown")