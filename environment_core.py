"""
AI Company Environment - Core System
Production-grade environment for AI-native organizations
"""

import asyncio
import logging
from typing import Dict, Any, Optional, List
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
import uuid

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class ComponentStatus(Enum):
    """Status of environment components"""
    INITIALIZING = "initializing"
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    FAILED = "failed"


@dataclass
class EnvironmentConfig:
    """Configuration for the environment"""
    # Database configuration
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_db: str = "ai_company"
    postgres_user: str = "postgres"
    postgres_password: str = "postgres"
    
    # Redis configuration
    redis_host: str = "localhost"
    redis_port: int = 6379
    redis_db: int = 0
    
    # Storage configuration
    artifact_storage_path: str = "./artifacts"
    
    # Performance tuning
    max_concurrent_tasks: int = 100
    task_timeout_seconds: int = 300
    cache_ttl_seconds: int = 300
    
    # Security
    encryption_enabled: bool = True
    audit_logging_enabled: bool = True
    
    # Monitoring
    metrics_enabled: bool = True
    health_check_interval_seconds: int = 30


@dataclass
class HealthStatus:
    """Health status of the environment"""
    overall_status: ComponentStatus
    components: Dict[str, ComponentStatus] = field(default_factory=dict)
    last_check: datetime = field(default_factory=datetime.now)
    errors: List[str] = field(default_factory=list)


class AICompanyEnvironment:
    """
    Core environment for AI-native organization.
    
    This is the foundation that provides:
    1. Shared memory (data persistence and retrieval)
    2. Communication infrastructure (message passing)
    3. Artifact storage (work output management)
    4. Orchestration capabilities (coordination)
    5. Security controls (access and audit)
    6. Monitoring and observability
    """
    
    def __init__(self, config: Optional[EnvironmentConfig] = None):
        self.config = config or EnvironmentConfig()
        self.environment_id = str(uuid.uuid4())
        self.started_at: Optional[datetime] = None
        self.status = ComponentStatus.INITIALIZING
        
        # Layer references (will be initialized)
        self.shared_memory = None
        self.communication_bus = None
        self.artifact_store = None
        self.orchestrator = None
        self.security_manager = None
        self.monitoring = None
        
        # Registry of nodes and components
        self.registered_nodes: Dict[str, Any] = {}
        self.active_tasks: Dict[str, Any] = {}
        
        logger.info(f"Environment initialized with ID: {self.environment_id}")
    
    async def initialize(self) -> bool:
        """
        Initialize all environment layers.
        
        Returns:
            bool: True if initialization successful
        """
        try:
            logger.info("Starting environment initialization...")
            
            # Initialize layers in dependency order
            await self._initialize_shared_memory()
            await self._initialize_communication()
            await self._initialize_artifact_store()
            await self._initialize_security()
            await self._initialize_monitoring()
            await self._initialize_orchestrator()
            
            self.started_at = datetime.now()
            self.status = ComponentStatus.HEALTHY
            
            logger.info("Environment initialization complete")
            return True
            
        except Exception as e:
            logger.error(f"Environment initialization failed: {e}")
            self.status = ComponentStatus.FAILED
            return False
    
    async def _initialize_shared_memory(self):
        """Initialize shared memory layer (PostgreSQL + Redis)"""
        logger.info("Initializing shared memory layer...")
        from shared_memory import SharedMemoryLayer
        self.shared_memory = SharedMemoryLayer(self.config)
        await self.shared_memory.connect()
        logger.info("✓ Shared memory layer initialized")
    
    async def _initialize_communication(self):
        """Initialize communication layer (message bus)"""
        logger.info("Initializing communication layer...")
        from communication_bus import CommunicationBus
        self.communication_bus = CommunicationBus(self.config, self.shared_memory)
        await self.communication_bus.start()
        logger.info("✓ Communication layer initialized")
    
    async def _initialize_artifact_store(self):
        """Initialize artifact storage layer"""
        logger.info("Initializing artifact storage layer...")
        from artifact_store import ArtifactStore
        self.artifact_store = ArtifactStore(self.config, self.shared_memory)
        await self.artifact_store.initialize()
        logger.info("✓ Artifact storage layer initialized")
    
    async def _initialize_security(self):
        """Initialize security layer"""
        logger.info("Initializing security layer...")
        from security_manager import SecurityManager
        self.security_manager = SecurityManager(self.config)
        await self.security_manager.initialize()
        logger.info("✓ Security layer initialized")
    
    async def _initialize_monitoring(self):
        """Initialize monitoring layer"""
        logger.info("Initializing monitoring layer...")
        from monitoring import MonitoringSystem
        self.monitoring = MonitoringSystem(self.config)
        await self.monitoring.start()
        logger.info("✓ Monitoring layer initialized")
    
    async def _initialize_orchestrator(self):
        """Initialize orchestration layer (the brain)"""
        logger.info("Initializing orchestration layer...")
        from orchestrator import Orchestrator
        self.orchestrator = Orchestrator(
            config=self.config,
            memory=self.shared_memory,
            communication=self.communication_bus,
            artifacts=self.artifact_store,
            security=self.security_manager,
            monitoring=self.monitoring
        )
        await self.orchestrator.initialize()
        logger.info("✓ Orchestration layer initialized")
    
    async def register_node(self, node_id: str, node_type: str, node_instance: Any) -> bool:
        """Register a specialist node with the environment"""
        try:
            if node_id in self.registered_nodes:
                logger.warning(f"Node {node_id} already registered")
                return False
            
            node_instance.environment = self
            
            self.registered_nodes[node_id] = {
                'id': node_id,
                'type': node_type,
                'instance': node_instance,
                'registered_at': datetime.now(),
                'status': ComponentStatus.HEALTHY
            }
            
            await self.shared_memory.store_node_metadata(node_id, {
                'type': node_type,
                'registered_at': datetime.now().isoformat()
            })
            
            await self.communication_bus.broadcast({
                'event': 'node_registered',
                'node_id': node_id,
                'node_type': node_type
            }, channel='system')
            
            logger.info(f"Node registered: {node_id} (type: {node_type})")
            return True
            
        except Exception as e:
            logger.error(f"Failed to register node {node_id}: {e}")
            return False
    
    async def submit_task(self, task_data: Dict[str, Any]) -> str:
        """Submit a task to the environment for processing"""
        task_id = str(uuid.uuid4())
        task_data['task_id'] = task_id
        task_data['submitted_at'] = datetime.now().isoformat()
        task_data['status'] = 'pending'
        
        await self.shared_memory.store_task(task_id, task_data)
        self.active_tasks[task_id] = task_data
        await self.orchestrator.process_task(task_data)
        
        logger.info(f"Task submitted: {task_id}")
        return task_id
    
    async def get_task_status(self, task_id: str) -> Optional[Dict[str, Any]]:
        """Get current status of a task"""
        return await self.shared_memory.get_task(task_id)
    
    async def health_check(self) -> HealthStatus:
        """Perform comprehensive health check of all layers"""
        health = HealthStatus(overall_status=ComponentStatus.HEALTHY)
        
        layers = {
            'shared_memory': self.shared_memory,
            'communication': self.communication_bus,
            'artifacts': self.artifact_store,
            'security': self.security_manager,
            'monitoring': self.monitoring,
            'orchestrator': self.orchestrator
        }
        
        for name, layer in layers.items():
            try:
                if layer is None:
                    health.components[name] = ComponentStatus.FAILED
                    health.errors.append(f"{name} not initialized")
                    health.overall_status = ComponentStatus.FAILED
                elif hasattr(layer, 'health_check'):
                    layer_health = await layer.health_check()
                    health.components[name] = layer_health
                    if layer_health != ComponentStatus.HEALTHY:
                        health.overall_status = ComponentStatus.DEGRADED
                else:
                    health.components[name] = ComponentStatus.HEALTHY
            except Exception as e:
                health.components[name] = ComponentStatus.FAILED
                health.errors.append(f"{name}: {str(e)}")
                health.overall_status = ComponentStatus.FAILED
        
        health.last_check = datetime.now()
        return health
    
    async def shutdown(self):
        """Gracefully shutdown the environment"""
        logger.info("Shutting down environment...")
        
        if self.orchestrator:
            await self.orchestrator.shutdown()
        if self.monitoring:
            await self.monitoring.stop()
        if self.security_manager:
            await self.security_manager.shutdown()
        if self.artifact_store:
            await self.artifact_store.close()
        if self.communication_bus:
            await self.communication_bus.stop()
        if self.shared_memory:
            await self.shared_memory.disconnect()
        
        self.status = ComponentStatus.FAILED
        logger.info("Environment shutdown complete")
    
    def get_metrics(self) -> Dict[str, Any]:
        """Get current environment metrics"""
        return {
            'environment_id': self.environment_id,
            'status': self.status.value,
            'uptime_seconds': (datetime.now() - self.started_at).total_seconds() if self.started_at else 0,
            'registered_nodes': len(self.registered_nodes),
            'active_tasks': len(self.active_tasks),
            'config': {
                'max_concurrent_tasks': self.config.max_concurrent_tasks,
                'encryption_enabled': self.config.encryption_enabled,
                'metrics_enabled': self.config.metrics_enabled
            }
        }