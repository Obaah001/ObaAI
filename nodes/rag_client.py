"""
RAG Client - Retrieval Augmented Generation System
Uses ChromaDB for local vector storage (free, embedded)
"""

import logging
from typing import List, Dict, Any, Optional
import chromadb
from chromadb.config import Settings
from sentence_transformers import SentenceTransformer
import uuid

logger = logging.getLogger(__name__)


class RAGClient:
    """
    RAG system using ChromaDB (local, free, embedded).
    
    Stores and retrieves knowledge for research tasks using
    semantic similarity search with vector embeddings.
    """
    
    def __init__(self, config):
        self.config = config
        
        # ChromaDB configuration (local, persistent)
        chroma_db_path = config.get('chroma_db_path', './data/chroma_db')
        
        # NEW API
        self.client = chromadb.PersistentClient(path=chroma_db_path)
        
        # Get or create collection
        self.collection_name = config.get('collection_name', 'research_knowledge')
        self.collection = self.client.get_or_create_collection(
            name=self.collection_name,
            metadata={"description": "Research knowledge base"}
    )
    
        # Embedding model (free, local)
        model_name = config.get('embedding_model', 'all-MiniLM-L6-v2')
        self.embedder = SentenceTransformer(model_name)
        
        logger.info(f"RAG client initialized with collection: {self.collection_name}")
        logger.info(f"Embedding model: {model_name}")
            
            # Get or create collection
        self.collection_name = config.get('collection_name', 'research_knowledge')
        self.collection = self.client.get_or_create_collection(
                 name=self.collection_name,
                metadata={"description": "Research knowledge base"}
                )
            
            # Embedding model (free, local)
        model_name = config.get('embedding_model', 'all-MiniLM-L6-v2')
        self.embedder = SentenceTransformer(model_name)
            
        logger.info(f"RAG client initialized with collection: {self.collection_name}")
        logger.info(f"Embedding model: {model_name}")
    
    async def add_document(
        self,
        content: str,
        metadata: Optional[Dict[str, Any]] = None,
        doc_id: Optional[str] = None
    ) -> str:
        """
        Add document to knowledge base.
        
        Args:
            content: Document text
            metadata: Optional metadata (source, date, etc.)
            doc_id: Optional custom ID
            
        Returns:
            Document ID
        """
        if not doc_id:
            doc_id = str(uuid.uuid4())
        
        # Generate embedding
        embedding = self.embedder.encode(content).tolist()
        
        # Add to ChromaDB
        self.collection.add(
            ids=[doc_id],
            embeddings=[embedding],
            documents=[content],
            metadatas=[metadata or {}]
        )
        
        logger.info(f"Added document: {doc_id}")
        return doc_id
    
    async def add_documents_batch(
        self,
        documents: List[Dict[str, Any]]
    ) -> List[str]:
        """
        Add multiple documents efficiently.
        
        Args:
            documents: List of dicts with 'content' and optional 'metadata'
            
        Returns:
            List of document IDs
        """
        ids = []
        embeddings = []
        contents = []
        metadatas = []
        
        for doc in documents:
            doc_id = doc.get('id', str(uuid.uuid4()))
            content = doc['content']
            metadata = doc.get('metadata', {})
            
            ids.append(doc_id)
            contents.append(content)
            metadatas.append(metadata)
            
            # Generate embedding
            embedding = self.embedder.encode(content).tolist()
            embeddings.append(embedding)
        
        # Batch add
        self.collection.add(
            ids=ids,
            embeddings=embeddings,
            documents=contents,
            metadatas=metadatas
        )
        
        logger.info(f"Added {len(ids)} documents in batch")
        return ids
    
    async def search(
        self,
        query: str,
        top_k: int = 5,
        filter_metadata: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        """
        Search for relevant documents.
        
        Args:
            query: Search query
            top_k: Number of results to return
            filter_metadata: Optional metadata filters
            
        Returns:
            List of matching documents with scores
        """
        # Generate query embedding
        query_embedding = self.embedder.encode(query).tolist()
        
        # Search ChromaDB
        results = self.collection.query(
            query_embeddings=[query_embedding],
            n_results=top_k,
            where=filter_metadata
        )
        
        # Format results
        formatted_results = []
        if results['ids'] and results['ids'][0]:
            for i in range(len(results['ids'][0])):
                formatted_results.append({
                    'id': results['ids'][0][i],
                    'content': results['documents'][0][i],
                    'metadata': results['metadatas'][0][i] if results['metadatas'] else {},
                    'distance': results['distances'][0][i] if results['distances'] else 0,
                    'similarity': 1 - results['distances'][0][i] if results['distances'] else 1.0
                })
        
        logger.info(f"Search returned {len(formatted_results)} results for query: {query[:50]}...")
        return formatted_results
    
    async def delete_document(self, doc_id: str) -> bool:
        """Delete document from knowledge base"""
        try:
            self.collection.delete(ids=[doc_id])
            logger.info(f"Deleted document: {doc_id}")
            return True
        except Exception as e:
            logger.error(f"Failed to delete document {doc_id}: {e}")
            return False
    
    def get_collection_stats(self) -> Dict[str, Any]:
        """Get statistics about the knowledge base"""
        count = self.collection.count()
        
        return {
            'collection_name': self.collection_name,
            'document_count': count,
            'embedding_model': self.embedder.get_sentence_embedding_dimension()
        }
    
    async def seed_initial_knowledge(self):
        """Seed knowledge base with initial data"""
        logger.info("Seeding initial knowledge base...")
        
        # Sample documents to get started
        initial_docs = [
            {
                'content': '''Market Research Best Practices:
                1. Define clear research objectives
                2. Identify target audience demographics
                3. Use multiple data sources (primary and secondary)
                4. Analyze competitors thoroughly
                5. Validate findings with stakeholders
                6. Document methodology and limitations''',
                'metadata': {'type': 'methodology', 'domain': 'market_research'}
            },
            {
                'content': '''Competitor Analysis Framework:
                1. Identify direct and indirect competitors
                2. Analyze their products/services
                3. Review pricing strategies
                4. Assess marketing approaches
                5. Evaluate strengths and weaknesses
                6. Identify market gaps and opportunities''',
                'metadata': {'type': 'framework', 'domain': 'competitive_analysis'}
            },
            {
                'content': '''Financial Viability Assessment:
                1. Calculate Total Addressable Market (TAM)
                2. Estimate customer acquisition costs
                3. Project revenue streams
                4. Analyze cost structure
                5. Determine break-even point
                6. Model different scenarios''',
                'metadata': {'type': 'methodology', 'domain': 'financial_analysis'}
            },
            {
                'content': '''Regulatory Compliance Checklist:
                1. Identify applicable laws and regulations
                2. Determine licensing requirements
                3. Review data privacy laws (GDPR, CCPA, etc.)
                4. Assess industry-specific regulations
                5. Check intellectual property considerations
                6. Verify tax and legal entity requirements''',
                'metadata': {'type': 'checklist', 'domain': 'regulatory'}
            },
            {
                'content': '''Technical Feasibility Analysis:
                1. Define technical requirements
                2. Evaluate available technologies
                3. Assess team capabilities
                4. Identify technical risks
                5. Estimate development timeline
                6. Consider scalability requirements''',
                'metadata': {'type': 'methodology', 'domain': 'technical'}
            }
        ]
        
        await self.add_documents_batch(initial_docs)
        logger.info(f"Seeded {len(initial_docs)} initial documents")
    
    def clear_collection(self):
        """Clear all documents (use with caution)"""
        self.client.delete_collection(self.collection_name)
        self.collection = self.client.get_or_create_collection(
            name=self.collection_name
        )
        logger.warning("Collection cleared")