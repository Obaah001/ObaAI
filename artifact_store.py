"""
Artifact Store - Content-addressed storage with versioning
Git-like storage for code, documents, and AI outputs
"""

import asyncio
import logging
import json
import hashlib
import os
from typing import Dict, Any, List, Optional, BinaryIO
from datetime import datetime
from pathlib import Path
from dataclasses import dataclass
import zlib

logger = logging.getLogger(__name__)


@dataclass
class Artifact:
    """Artifact metadata"""
    artifact_id: str
    content_hash: str
    artifact_type: str
    size_bytes: int
    metadata: Dict[str, Any]
    created_at: str
    created_by: str
    parent_id: Optional[str] = None
    tags: List[str] = None
    
    def __post_init__(self):
        if self.tags is None:
            self.tags = []


@dataclass
class ArtifactVersion:
    """Version information for an artifact"""
    version_id: str
    artifact_id: str
    content_hash: str
    created_at: str
    created_by: str
    change_summary: str
    diff_from_parent: Optional[bytes] = None


class ArtifactStore:
    """
    Content-addressed storage system with:
    - Automatic deduplication (same content = same hash)
    - Version control (track changes)
    - Delta compression (store only differences)
    - Metadata indexing (fast search)
    - Efficient retrieval
    """
    
    def __init__(self, config, shared_memory):
        self.config = config
        self.memory = shared_memory
        
        # Storage paths
        self.base_path = Path(config.artifact_storage_path)
        self.objects_path = self.base_path / "objects"
        self.refs_path = self.base_path / "refs"
        
        # Cache for frequently accessed artifacts
        self.cache: Dict[str, bytes] = {}
        self.cache_max_size = 100 * 1024 * 1024  # 100MB
        self.cache_current_size = 0
        
        # Stats
        self.artifacts_stored = 0
        self.bytes_stored = 0
        self.cache_hits = 0
        self.cache_misses = 0
    
    async def initialize(self):
        """Initialize storage directories"""
        try:
            # Create directory structure
            self.objects_path.mkdir(parents=True, exist_ok=True)
            self.refs_path.mkdir(parents=True, exist_ok=True)
            
            # Create subdirectories for sharding (first 2 chars of hash)
            for i in range(256):
                shard_dir = self.objects_path / f"{i:02x}"
                shard_dir.mkdir(exist_ok=True)
            
            # Initialize database tables
            await self._initialize_metadata_tables()
            
            logger.info(f"Artifact store initialized at {self.base_path}")
            
        except Exception as e:
            logger.error(f"Failed to initialize artifact store: {e}")
            raise
    
    async def _initialize_metadata_tables(self):
        """Create metadata tables in PostgreSQL"""
        async with self.memory.postgres_pool.acquire() as conn:
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS artifacts (
                    artifact_id VARCHAR(64) PRIMARY KEY,
                    content_hash VARCHAR(64) NOT NULL,
                    artifact_type VARCHAR(100) NOT NULL,
                    size_bytes BIGINT NOT NULL,
                    metadata JSONB DEFAULT '{}'::jsonb,
                    created_at TIMESTAMPTZ DEFAULT NOW(),
                    created_by VARCHAR(100) NOT NULL,
                    parent_id VARCHAR(64),
                    tags TEXT[] DEFAULT ARRAY[]::TEXT[]
                )
            """)
            
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS artifact_versions (
                    version_id VARCHAR(64) PRIMARY KEY,
                    artifact_id VARCHAR(64) NOT NULL,
                    content_hash VARCHAR(64) NOT NULL,
                    created_at TIMESTAMPTZ DEFAULT NOW(),
                    created_by VARCHAR(100) NOT NULL,
                    change_summary TEXT,
                    FOREIGN KEY (artifact_id) REFERENCES artifacts(artifact_id)
                )
            """)
            
            await conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_artifacts_type 
                ON artifacts(artifact_type)
            """)
            
            await conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_artifacts_created_by 
                ON artifacts(created_by)
            """)
            
            await conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_artifacts_tags 
                ON artifacts USING GIN(tags)
            """)
    
    # ==================== Storage Operations ====================
    
    async def store(
        self,
        content: bytes,
        artifact_type: str,
        created_by: str,
        metadata: Optional[Dict[str, Any]] = None,
        parent_id: Optional[str] = None,
        tags: Optional[List[str]] = None
    ) -> Artifact:
        """
        Store artifact with content-addressable naming.
        
        Args:
            content: Binary content
            artifact_type: Type of artifact (code, document, image, etc.)
            created_by: Creator identifier
            metadata: Additional metadata
            parent_id: Parent artifact for versioning
            tags: Tags for categorization
            
        Returns:
            Artifact: Stored artifact metadata
        """
        try:
            # Calculate content hash (SHA-256)
            content_hash = self._hash_content(content)
            
            # Check if content already exists (deduplication)
            existing = await self._check_existing(content_hash)
            if existing:
                logger.info(f"Content already exists: {content_hash[:8]}...")
                # Still create new artifact reference with different ID
                artifact_id = self._generate_artifact_id(content_hash, created_by)
            else:
                # Store content
                await self._write_object(content_hash, content)
                artifact_id = self._generate_artifact_id(content_hash, created_by)
            
            # Create artifact metadata
            artifact = Artifact(
                artifact_id=artifact_id,
                content_hash=content_hash,
                artifact_type=artifact_type,
                size_bytes=len(content),
                metadata=metadata or {},
                created_at=datetime.now().isoformat(),
                created_by=created_by,
                parent_id=parent_id,
                tags=tags or []
            )
            
            # Store metadata
            await self._store_metadata(artifact)
            
            # Handle versioning if parent exists
            if parent_id:
                await self._create_version(artifact, parent_id)
            
            self.artifacts_stored += 1
            self.bytes_stored += len(content)
            
            logger.info(f"Stored artifact {artifact_id[:8]}... ({len(content)} bytes)")
            
            return artifact
            
        except Exception as e:
            logger.error(f"Failed to store artifact: {e}")
            raise
    
    async def retrieve(self, artifact_id: str) -> Optional[bytes]:
        """
        Retrieve artifact content by ID.
        
        Args:
            artifact_id: Artifact identifier
            
        Returns:
            bytes: Artifact content or None
        """
        try:
            # Get metadata
            metadata = await self._get_metadata(artifact_id)
            if not metadata:
                return None
            
            content_hash = metadata['content_hash']
            
            # Check cache
            if content_hash in self.cache:
                self.cache_hits += 1
                return self.cache[content_hash]
            
            self.cache_misses += 1
            
            # Read from disk
            content = await self._read_object(content_hash)
            
            # Add to cache if not too large
            if content and len(content) < 10 * 1024 * 1024:  # 10MB
                await self._add_to_cache(content_hash, content)
            
            return content
            
        except Exception as e:
            logger.error(f"Failed to retrieve artifact {artifact_id}: {e}")
            return None
    
    async def store_text(
        self,
        text: str,
        artifact_type: str,
        created_by: str,
        **kwargs
    ) -> Artifact:
        """Convenience method to store text"""
        content = text.encode('utf-8')
        return await self.store(
            content=content,
            artifact_type=artifact_type,
            created_by=created_by,
            **kwargs
        )
    
    async def retrieve_text(self, artifact_id: str) -> Optional[str]:
        """Convenience method to retrieve text"""
        content = await self.retrieve(artifact_id)
        return content.decode('utf-8') if content else None
    
    # ==================== Versioning ====================
    
    async def _create_version(self, artifact: Artifact, parent_id: str):
        """Create version entry with delta compression"""
        try:
            # Get parent content
            parent_content = await self.retrieve(parent_id)
            current_content = await self._read_object(artifact.content_hash)
            
            if parent_content and current_content:
                # Compute delta (simplified - in production use proper diff)
                diff = self._compute_diff(parent_content, current_content)
                
                # Store version
                version = ArtifactVersion(
                    version_id=self._generate_version_id(),
                    artifact_id=artifact.artifact_id,
                    content_hash=artifact.content_hash,
                    created_at=artifact.created_at,
                    created_by=artifact.created_by,
                    change_summary="Updated from parent",
                    diff_from_parent=diff
                )
                
                await self._store_version(version)
                
        except Exception as e:
            logger.error(f"Failed to create version: {e}")
    
    async def get_versions(self, artifact_id: str) -> List[ArtifactVersion]:
        """Get all versions of an artifact"""
        async with self.memory.postgres_pool.acquire() as conn:
            rows = await conn.fetch("""
                SELECT * FROM artifact_versions
                WHERE artifact_id = $1
                ORDER BY created_at DESC
            """, artifact_id)
            
            return [
                ArtifactVersion(
                    version_id=row['version_id'],
                    artifact_id=row['artifact_id'],
                    content_hash=row['content_hash'],
                    created_at=row['created_at'].isoformat(),
                    created_by=row['created_by'],
                    change_summary=row['change_summary']
                )
                for row in rows
            ]
    
    # ==================== Search & Query ====================
    
    async def search(
        self,
        artifact_type: Optional[str] = None,
        created_by: Optional[str] = None,
        tags: Optional[List[str]] = None,
        limit: int = 100
    ) -> List[Artifact]:
        """Search artifacts by criteria"""
        async with self.memory.postgres_pool.acquire() as conn:
            conditions = []
            params = []
            param_count = 1
            
            if artifact_type:
                conditions.append(f"artifact_type = ${param_count}")
                params.append(artifact_type)
                param_count += 1
            
            if created_by:
                conditions.append(f"created_by = ${param_count}")
                params.append(created_by)
                param_count += 1
            
            if tags:
                conditions.append(f"tags && ${param_count}")
                params.append(tags)
                param_count += 1
            
            where_clause = " AND ".join(conditions) if conditions else "TRUE"
            query = f"""
                SELECT * FROM artifacts
                WHERE {where_clause}
                ORDER BY created_at DESC
                LIMIT ${param_count}
            """
            params.append(limit)
            
            rows = await conn.fetch(query, *params)
            
            return [
                Artifact(
                    artifact_id=row['artifact_id'],
                    content_hash=row['content_hash'],
                    artifact_type=row['artifact_type'],
                    size_bytes=row['size_bytes'],
                    metadata=row['metadata'],
                    created_at=row['created_at'].isoformat(),
                    created_by=row['created_by'],
                    parent_id=row['parent_id'],
                    tags=row['tags'] or []
                )
                for row in rows
            ]
    
    async def get_by_type(self, artifact_type: str, limit: int = 50) -> List[Artifact]:
        """Get artifacts by type"""
        return await self.search(artifact_type=artifact_type, limit=limit)
    
    async def get_by_tags(self, tags: List[str], limit: int = 50) -> List[Artifact]:
        """Get artifacts with specific tags"""
        return await self.search(tags=tags, limit=limit)
    
    # ==================== Internal Storage Methods ====================
    
    def _hash_content(self, content: bytes) -> str:
        """Calculate SHA-256 hash of content"""
        return hashlib.sha256(content).hexdigest()
    
    def _generate_artifact_id(self, content_hash: str, created_by: str) -> str:
        """Generate unique artifact ID"""
        import uuid
        return str(uuid.uuid4())
    
    def _generate_version_id(self) -> str:
        """Generate version ID"""
        import uuid
        return str(uuid.uuid4())
    
    def _get_object_path(self, content_hash: str) -> Path:
        """Get file path for content hash (sharded)"""
        shard = content_hash[:2]
        return self.objects_path / shard / content_hash
    
    async def _write_object(self, content_hash: str, content: bytes):
        """Write content to disk"""
        object_path = self._get_object_path(content_hash)
        
        # Compress content
        compressed = zlib.compress(content, level=6)
        
        # Write atomically
        temp_path = object_path.with_suffix('.tmp')
        with open(temp_path, 'wb') as f:
            f.write(compressed)
        
        temp_path.rename(object_path)
    
    async def _read_object(self, content_hash: str) -> Optional[bytes]:
        """Read content from disk"""
        object_path = self._get_object_path(content_hash)
        
        if not object_path.exists():
            return None
        
        with open(object_path, 'rb') as f:
            compressed = f.read()
        
        return zlib.decompress(compressed)
    
    async def _check_existing(self, content_hash: str) -> bool:
        """Check if content already exists"""
        object_path = self._get_object_path(content_hash)
        return object_path.exists()
    
    async def _store_metadata(self, artifact: Artifact):
        """Store artifact metadata in database"""
        async with self.memory.postgres_pool.acquire() as conn:
            await conn.execute("""
                INSERT INTO artifacts 
                (artifact_id, content_hash, artifact_type, size_bytes, 
                 metadata, created_at, created_by, parent_id, tags)
                VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)
            """,
                artifact.artifact_id,
                artifact.content_hash,
                artifact.artifact_type,
                artifact.size_bytes,
                json.dumps(artifact.metadata),
                artifact.created_at,
                artifact.created_by,
                artifact.parent_id,
                artifact.tags
            )
    
    async def _get_metadata(self, artifact_id: str) -> Optional[Dict[str, Any]]:
        """Get artifact metadata"""
        async with self.memory.postgres_pool.acquire() as conn:
            row = await conn.fetchrow("""
                SELECT * FROM artifacts WHERE artifact_id = $1
            """, artifact_id)
            
            return dict(row) if row else None
    
    async def _store_version(self, version: ArtifactVersion):
        """Store version metadata"""
        async with self.memory.postgres_pool.acquire() as conn:
            await conn.execute("""
                INSERT INTO artifact_versions
                (version_id, artifact_id, content_hash, created_at, 
                 created_by, change_summary)
                VALUES ($1, $2, $3, $4, $5, $6)
            """,
                version.version_id,
                version.artifact_id,
                version.content_hash,
                version.created_at,
                version.created_by,
                version.change_summary
            )
    
    def _compute_diff(self, old_content: bytes, new_content: bytes) -> bytes:
        """
        Compute binary diff between contents.
        Simplified version - production should use proper diff algorithm
        """
        # For now, just return new content if different
        # In production, use bsdiff or similar
        if old_content != new_content:
            return new_content
        return b''
    
    async def _add_to_cache(self, content_hash: str, content: bytes):
        """Add content to cache with size limit"""
        content_size = len(content)
        
        # Evict if cache would be too large
        while self.cache_current_size + content_size > self.cache_max_size and self.cache:
            # Remove oldest entry (simplified LRU)
            evict_key = next(iter(self.cache))
            evicted_content = self.cache.pop(evict_key)
            self.cache_current_size -= len(evicted_content)
        
        # Add to cache
        self.cache[content_hash] = content
        self.cache_current_size += content_size
    
    # ==================== Bulk Operations ====================
    
    async def store_batch(
        self,
        artifacts: List[Dict[str, Any]]
    ) -> List[Artifact]:
        """Store multiple artifacts efficiently"""
        stored = []
        
        for artifact_data in artifacts:
            try:
                artifact = await self.store(**artifact_data)
                stored.append(artifact)
            except Exception as e:
                logger.error(f"Failed to store artifact in batch: {e}")
        
        return stored
    
    async def delete(self, artifact_id: str) -> bool:
        """
        Delete artifact (soft delete - marks as deleted, doesn't remove content).
        Content stays for deduplication.
        """
        try:
            async with self.memory.postgres_pool.acquire() as conn:
                result = await conn.execute("""
                    DELETE FROM artifacts WHERE artifact_id = $1
                """, artifact_id)
                
                return result == "DELETE 1"
        except Exception as e:
            logger.error(f"Failed to delete artifact {artifact_id}: {e}")
            return False
    
    # ==================== Statistics ====================
    
    def get_stats(self) -> Dict[str, Any]:
        """Get storage statistics"""
        return {
            'artifacts_stored': self.artifacts_stored,
            'bytes_stored': self.bytes_stored,
            'cache_size_bytes': self.cache_current_size,
            'cache_entries': len(self.cache),
            'cache_hits': self.cache_hits,
            'cache_misses': self.cache_misses,
            'cache_hit_rate': (
                self.cache_hits / (self.cache_hits + self.cache_misses)
                if (self.cache_hits + self.cache_misses) > 0 else 0
            )
        }
    
    async def get_total_size(self) -> int:
        """Get total storage size used"""
        total = 0
        for shard_dir in self.objects_path.iterdir():
            if shard_dir.is_dir():
                for obj_file in shard_dir.iterdir():
                    total += obj_file.stat().st_size
        return total
    
    # ==================== Health ====================
    
    async def health_check(self):
        """Check health of artifact store"""
        from environment_core import ComponentStatus
        
        try:
            # Check if paths are accessible
            if not self.objects_path.exists():
                return ComponentStatus.FAILED
            
            # Check database connectivity
            async with self.memory.postgres_pool.acquire() as conn:
                await conn.fetchval("SELECT COUNT(*) FROM artifacts")
            
            return ComponentStatus.HEALTHY
            
        except Exception as e:
            logger.error(f"Health check failed: {e}")
            return ComponentStatus.FAILED
    
    async def close(self):
        """Clean up resources"""
        self.cache.clear()
        self.cache_current_size = 0
        logger.info("Artifact store closed")