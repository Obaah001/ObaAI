"""
Shared Memory Layer - PostgreSQL + pgvector + Redis
Handles all data persistence, retrieval, and caching
"""

import asyncio
import logging
import json
from typing import Dict, Any, List, Optional, Tuple
from datetime import datetime, timedelta
import hashlib

import asyncpg
import redis.asyncio as redis
import numpy as np

logger = logging.getLogger(__name__)


class SharedMemoryLayer:
    """
    Unified memory system combining:
    - PostgreSQL: Structured data, ACID transactions
    - pgvector: Vector embeddings for semantic search
    - Redis: High-speed cache and pub/sub
    """
    
    def __init__(self, config):
        self.config = config
        self.postgres_pool: Optional[asyncpg.Pool] = None
        self.redis_client: Optional[redis.Redis] = None
        self.connected = False
        
    async def connect(self):
        """Establish connections to PostgreSQL and Redis"""
        try:
            # Connect to PostgreSQL
            self.postgres_pool = await asyncpg.create_pool(
                host=self.config.postgres_host,
                port=self.config.postgres_port,
                database=self.config.postgres_db,
                user=self.config.postgres_user,
                password=self.config.postgres_password,
                min_size=5,
                max_size=20,
                command_timeout=60
            )
            logger.info("Connected to PostgreSQL")
            
            # Connect to Redis
            self.redis_client = redis.Redis(
                host=self.config.redis_host,
                port=self.config.redis_port,
                db=self.config.redis_db,
                decode_responses=True,
                socket_keepalive=True,
                socket_connect_timeout=5
            )
            await self.redis_client.ping()
            logger.info("Connected to Redis")
            
            # Initialize database schema
            await self._initialize_schema()
            
            self.connected = True
            
        except Exception as e:
            logger.error(f"Failed to connect to data stores: {e}")
            raise
    
    async def _initialize_schema(self):
        """Create database schema if not exists"""
        async with self.postgres_pool.acquire() as conn:
            # Enable pgvector extension
            await conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
            
            # Core tables
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS contexts (
                    id UUID PRIMARY KEY,
                    task_id UUID NOT NULL,
                    project_id UUID,
                    context_type VARCHAR(50) NOT NULL,
                    context_data JSONB NOT NULL,
                    embedding vector(1536),
                    created_at TIMESTAMPTZ DEFAULT NOW(),
                    updated_at TIMESTAMPTZ DEFAULT NOW(),
                    metadata JSONB DEFAULT '{}'::jsonb
                )
            """)
            
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS tasks (
                    id UUID PRIMARY KEY,
                    task_type VARCHAR(100) NOT NULL,
                    status VARCHAR(50) NOT NULL,
                    priority INTEGER DEFAULT 0,
                    task_data JSONB NOT NULL,
                    assigned_node VARCHAR(100),
                    result JSONB,
                    created_at TIMESTAMPTZ DEFAULT NOW(),
                    updated_at TIMESTAMPTZ DEFAULT NOW(),
                    completed_at TIMESTAMPTZ,
                    metadata JSONB DEFAULT '{}'::jsonb
                )
            """)
            
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS nodes (
                    id VARCHAR(100) PRIMARY KEY,
                    node_type VARCHAR(50) NOT NULL,
                    status VARCHAR(50) NOT NULL,
                    capabilities JSONB DEFAULT '[]'::jsonb,
                    metadata JSONB NOT NULL,
                    registered_at TIMESTAMPTZ DEFAULT NOW(),
                    last_heartbeat TIMESTAMPTZ DEFAULT NOW()
                )
            """)
            
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS knowledge_base (
                    id UUID PRIMARY KEY,
                    domain VARCHAR(100) NOT NULL,
                    content TEXT NOT NULL,
                    embedding vector(1536),
                    source VARCHAR(500),
                    metadata JSONB DEFAULT '{}'::jsonb,
                    created_at TIMESTAMPTZ DEFAULT NOW()
                )
            """)
            
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS events (
                    id UUID PRIMARY KEY,
                    event_type VARCHAR(100) NOT NULL,
                    event_data JSONB NOT NULL,
                    source VARCHAR(100),
                    created_at TIMESTAMPTZ DEFAULT NOW()
                )
            """)
            
            # Indexes for performance
            await conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_contexts_task_id 
                ON contexts(task_id)
            """)
            
            await conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_contexts_embedding 
                ON contexts USING ivfflat (embedding vector_cosine_ops)
                WITH (lists = 100)
            """)
            
            await conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_tasks_status 
                ON tasks(status)
            """)
            
            await conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_knowledge_embedding 
                ON knowledge_base USING ivfflat (embedding vector_cosine_ops)
                WITH (lists = 100)
            """)
            
            await conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_events_created_at 
                ON events(created_at DESC)
            """)
            
            logger.info("Database schema initialized")
    
    # ==================== Context Management ====================
    
    async def store_context(
        self, 
        task_id: str, 
        context_data: Dict[str, Any],
        context_type: str = "general",
        project_id: Optional[str] = None,
        embedding: Optional[List[float]] = None
    ) -> str:
        """Store context for a task"""
        context_id = self._generate_id()
        
        async with self.postgres_pool.acquire() as conn:
            await conn.execute("""
                INSERT INTO contexts 
                (id, task_id, project_id, context_type, context_data, embedding)
                VALUES ($1, $2, $3, $4, $5, $6)
            """, context_id, task_id, project_id, context_type, 
                json.dumps(context_data), embedding)
        
        # Cache in Redis
        cache_key = f"context:{task_id}"
        await self.redis_client.setex(
            cache_key,
            self.config.cache_ttl_seconds,
            json.dumps(context_data)
        )
        
        return context_id
    
    async def get_context(
        self, 
        task_id: str,
        include_related: bool = False
    ) -> Optional[Dict[str, Any]]:
        """Retrieve context for a task"""
        # Try cache first
        cache_key = f"context:{task_id}"
        cached = await self.redis_client.get(cache_key)
        if cached:
            return json.loads(cached)
        
        # Query database
        async with self.postgres_pool.acquire() as conn:
            row = await conn.fetchrow("""
                SELECT context_data, metadata
                FROM contexts
                WHERE task_id = $1
                ORDER BY created_at DESC
                LIMIT 1
            """, task_id)
            
            if row:
                context = row['context_data']
                
                # Cache for future use
                await self.redis_client.setex(
                    cache_key,
                    self.config.cache_ttl_seconds,
                    json.dumps(context)
                )
                
                return context
        
        return None
    
    async def search_context_semantic(
        self,
        query_embedding: List[float],
        limit: int = 10,
        threshold: float = 0.7
    ) -> List[Dict[str, Any]]:
        """Semantic search using vector similarity"""
        async with self.postgres_pool.acquire() as conn:
            rows = await conn.fetch("""
                SELECT 
                    id,
                    task_id,
                    context_data,
                    1 - (embedding <=> $1) as similarity
                FROM contexts
                WHERE embedding IS NOT NULL
                AND 1 - (embedding <=> $1) > $2
                ORDER BY embedding <=> $1
                LIMIT $3
            """, query_embedding, threshold, limit)
            
            return [dict(row) for row in rows]
    
    # ==================== Task Management ====================
    
    async def store_task(self, task_id: str, task_data: Dict[str, Any]):
        """Store task information"""
        async with self.postgres_pool.acquire() as conn:
            await conn.execute("""
                INSERT INTO tasks (id, task_type, status, priority, task_data)
                VALUES ($1, $2, $3, $4, $5)
                ON CONFLICT (id) DO UPDATE
                SET 
                    status = EXCLUDED.status,
                    task_data = EXCLUDED.task_data,
                    updated_at = NOW()
            """, 
                task_id,
                task_data.get('task_type', 'unknown'),
                task_data.get('status', 'pending'),
                task_data.get('priority', 0),
                json.dumps(task_data)
            )
    
    async def get_task(self, task_id: str) -> Optional[Dict[str, Any]]:
        """Retrieve task by ID"""
        # Try cache
        cache_key = f"task:{task_id}"
        cached = await self.redis_client.get(cache_key)
        if cached:
            return json.loads(cached)
        
        # Query database
        async with self.postgres_pool.acquire() as conn:
            row = await conn.fetchrow("""
                SELECT * FROM tasks WHERE id = $1
            """, task_id)
            
            if row:
                task = dict(row)
                task['task_data'] = row['task_data']
                
                # Cache
                await self.redis_client.setex(
                    cache_key,
                    300,  # 5 minutes
                    json.dumps(task, default=str)
                )
                
                return task
        
        return None
    
    async def update_task_status(
        self,
        task_id: str,
        status: str,
        result: Optional[Dict[str, Any]] = None
    ):
        """Update task status"""
        async with self.postgres_pool.acquire() as conn:
            if result:
                await conn.execute("""
                    UPDATE tasks
                    SET status = $1, result = $2, updated_at = NOW(),
                        completed_at = CASE WHEN $1 IN ('completed', 'failed') 
                                       THEN NOW() ELSE completed_at END
                    WHERE id = $3
                """, status, json.dumps(result), task_id)
            else:
                await conn.execute("""
                    UPDATE tasks
                    SET status = $1, updated_at = NOW()
                    WHERE id = $2
                """, status, task_id)
        
        # Invalidate cache
        await self.redis_client.delete(f"task:{task_id}")
    
    # ==================== Knowledge Base (RAG) ====================
    
    async def store_knowledge(
        self,
        domain: str,
        content: str,
        embedding: List[float],
        source: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> str:
        """Store knowledge for RAG"""
        knowledge_id = self._generate_id()
        
        async with self.postgres_pool.acquire() as conn:
            await conn.execute("""
                INSERT INTO knowledge_base 
                (id, domain, content, embedding, source, metadata)
                VALUES ($1, $2, $3, $4, $5, $6)
            """, 
                knowledge_id,
                domain,
                content,
                embedding,
                source,
                json.dumps(metadata or {})
            )
        
        return knowledge_id
    
    async def search_knowledge(
        self,
        query_embedding: List[float],
        domain: Optional[str] = None,
        limit: int = 10
    ) -> List[Dict[str, Any]]:
        """Search knowledge base using semantic similarity"""
        async with self.postgres_pool.acquire() as conn:
            if domain:
                rows = await conn.fetch("""
                    SELECT 
                        id, domain, content, source, metadata,
                        1 - (embedding <=> $1) as similarity
                    FROM knowledge_base
                    WHERE domain = $2
                    ORDER BY embedding <=> $1
                    LIMIT $3
                """, query_embedding, domain, limit)
            else:
                rows = await conn.fetch("""
                    SELECT 
                        id, domain, content, source, metadata,
                        1 - (embedding <=> $1) as similarity
                    FROM knowledge_base
                    ORDER BY embedding <=> $1
                    LIMIT $2
                """, query_embedding, limit)
            
            return [dict(row) for row in rows]
    
    # ==================== Node Management ====================
    
    async def store_node_metadata(self, node_id: str, metadata: Dict[str, Any]):
        """Store node metadata"""
        async with self.postgres_pool.acquire() as conn:
            await conn.execute("""
                INSERT INTO nodes (id, node_type, status, metadata)
                VALUES ($1, $2, $3, $4)
                ON CONFLICT (id) DO UPDATE
                SET 
                    metadata = EXCLUDED.metadata,
                    last_heartbeat = NOW()
            """,
                node_id,
                metadata.get('type', 'unknown'),
                'healthy',
                json.dumps(metadata)
            )
    
    async def get_node_metadata(self, node_id: str) -> Optional[Dict[str, Any]]:
        """Get node metadata"""
        async with self.postgres_pool.acquire() as conn:
            row = await conn.fetchrow("""
                SELECT * FROM nodes WHERE id = $1
            """, node_id)
            
            return dict(row) if row else None
    
    async def list_active_nodes(self) -> List[Dict[str, Any]]:
        """List all active nodes"""
        async with self.postgres_pool.acquire() as conn:
            rows = await conn.fetch("""
                SELECT * FROM nodes
                WHERE last_heartbeat > NOW() - INTERVAL '5 minutes'
                ORDER BY node_type, id
            """)
            
            return [dict(row) for row in rows]
    
    # ==================== Event Logging ====================
    
    async def log_event(
        self,
        event_type: str,
        event_data: Dict[str, Any],
        source: Optional[str] = None
    ):
        """Log an event"""
        event_id = self._generate_id()
        
        async with self.postgres_pool.acquire() as conn:
            await conn.execute("""
                INSERT INTO events (id, event_type, event_data, source)
                VALUES ($1, $2, $3, $4)
            """, event_id, event_type, json.dumps(event_data), source)
    
    async def get_events(
        self,
        event_type: Optional[str] = None,
        since: Optional[datetime] = None,
        limit: int = 100
    ) -> List[Dict[str, Any]]:
        """Retrieve events"""
        async with self.postgres_pool.acquire() as conn:
            if event_type and since:
                rows = await conn.fetch("""
                    SELECT * FROM events
                    WHERE event_type = $1 AND created_at > $2
                    ORDER BY created_at DESC
                    LIMIT $3
                """, event_type, since, limit)
            elif event_type:
                rows = await conn.fetch("""
                    SELECT * FROM events
                    WHERE event_type = $1
                    ORDER BY created_at DESC
                    LIMIT $2
                """, event_type, limit)
            elif since:
                rows = await conn.fetch("""
                    SELECT * FROM events
                    WHERE created_at > $1
                    ORDER BY created_at DESC
                    LIMIT $2
                """, since, limit)
            else:
                rows = await conn.fetch("""
                    SELECT * FROM events
                    ORDER BY created_at DESC
                    LIMIT $1
                """, limit)
            
            return [dict(row) for row in rows]
    
    # ==================== Cache Operations ====================
    
    async def cache_set(self, key: str, value: Any, ttl: int = 300):
        """Set cache value"""
        await self.redis_client.setex(key, ttl, json.dumps(value))
    
    async def cache_get(self, key: str) -> Optional[Any]:
        """Get cache value"""
        value = await self.redis_client.get(key)
        return json.loads(value) if value else None
    
    async def cache_delete(self, key: str):
        """Delete cache value"""
        await self.redis_client.delete(key)
    
    # ==================== Utility Methods ====================
    
    def _generate_id(self) -> str:
        """Generate unique ID"""
        import uuid
        return str(uuid.uuid4())
    
    async def health_check(self):
        """Check health of memory layer"""
        from environment_core import ComponentStatus
        
        try:
            # Check PostgreSQL
            async with self.postgres_pool.acquire() as conn:
                await conn.fetchval("SELECT 1")
            
            # Check Redis
            await self.redis_client.ping()
            
            return ComponentStatus.HEALTHY
        except Exception as e:
            logger.error(f"Health check failed: {e}")
            return ComponentStatus.FAILED
    
    async def disconnect(self):
        """Close all connections"""
        if self.postgres_pool:
            await self.postgres_pool.close()
        if self.redis_client:
            await self.redis_client.close()
        
        self.connected = False
        logger.info("Disconnected from data stores")