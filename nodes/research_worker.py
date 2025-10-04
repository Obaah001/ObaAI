"""
Research Worker - Executes research subtasks
Uses Groq API + RAG + web search to gather information
"""

import logging
from typing import Dict, Any, List, Optional
import json
from datetime import datetime
import asyncio
import aiohttp
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)


class ResearchWorker:
    """
    Executes research subtasks by:
    1. Searching RAG knowledge base
    2. Performing web searches if needed
    3. Calling LLM to synthesize findings
    4. Extracting and citing sources
    """
    
    def __init__(self, config):
        self.config = config
        
        # Groq API configuration
        self.groq_api_key = config.get('groq_api_key', '')
        self.groq_model = config.get('groq_model', 'llama-3.1-70b-versatile')
        self.groq_api_url = 'https://api.groq.com/openai/v1/chat/completions'
        
        # RAG client (will be injected)
        self.rag = None
        
        # Web search configuration
        self.enable_web_search = config.get('enable_web_search', True)
        self.max_web_results = config.get('max_web_results', 5)
        
        # Quality thresholds
        self.min_confidence = config.get('min_confidence', 0.6)
        self.min_sources = config.get('min_sources', 2)
    
    def set_rag_client(self, rag_client):
        """Inject RAG client"""
        self.rag = rag_client
    
    async def perform(self, subtask: Dict[str, Any]) -> Dict[str, Any]:
        """
        Execute a research subtask.
        
        Args:
            subtask: Subtask specification with queries
            
        Returns:
            Result dict with findings, sources, confidence
        """
        logger.info(f"Executing subtask: {subtask['name']}")
        
        try:
            # Step 1: Search RAG knowledge base
            rag_results = await self._search_rag(subtask['queries'])
            
            # Step 2: Perform web search if needed
            web_results = []
            if self.enable_web_search and len(rag_results) < 3:
                web_results = await self._web_search(subtask['queries'])
            
            # Step 3: Combine context
            context = self._combine_context(rag_results, web_results)
            
            # Step 4: Call LLM to synthesize
            synthesis = await self._synthesize_findings(
                subtask=subtask,
                context=context
            )
            
            # Step 5: Extract sources and calculate confidence
            sources = self._extract_sources(rag_results, web_results)
            confidence = self._calculate_confidence(synthesis, sources)
            
            # Step 6: Check if escalation needed
            needs_escalation, escalation_reason = self._check_escalation(
                confidence=confidence,
                sources=sources,
                synthesis=synthesis
            )
            
            result = {
                'subtask_id': subtask['id'],
                'subtask_name': subtask['name'],
                'summary': synthesis.get('summary', ''),
                'key_points': synthesis.get('key_points', []),
                'recommendations': synthesis.get('recommendations', []),
                'sources': sources,
                'confidence': confidence,
                'rag_sources_count': len(rag_results),
                'web_sources_count': len(web_results),
                'completed_at': datetime.now().isoformat(),
                'needs_escalation': needs_escalation,
                'escalation_reason': escalation_reason if needs_escalation else None,
                'escalation_details': synthesis.get('concerns', '') if needs_escalation else None
            }
            
            logger.info(f"Subtask complete: {subtask['name']} (confidence: {confidence:.2f})")
            
            return result
            
        except Exception as e:
            logger.error(f"Subtask execution failed: {e}")
            return {
                'subtask_id': subtask['id'],
                'subtask_name': subtask['name'],
                'error': str(e),
                'needs_escalation': True,
                'escalation_reason': 'technical_block',
                'escalation_details': f"Failed to execute research: {str(e)}"
            }
    
    async def _search_rag(self, queries: List[str]) -> List[Dict]:
        """Search RAG knowledge base"""
        if not self.rag:
            logger.warning("RAG client not available")
            return []
        
        try:
            results = []
            for query in queries:
                # Search vector database
                rag_hits = await self.rag.search(query, top_k=3)
                results.extend(rag_hits)
            
            logger.info(f"RAG search returned {len(results)} results")
            return results
            
        except Exception as e:
            logger.error(f"RAG search failed: {e}")
            return []
    
    async def _web_search(self, queries: List[str]) -> List[Dict]:
        """Perform web searches"""
        results = []
        
        try:
            async with aiohttp.ClientSession() as session:
                for query in queries[:3]:  # Limit to first 3 queries
                    # Use DuckDuckGo HTML (free, no API key needed)
                    search_results = await self._duckduckgo_search(session, query)
                    results.extend(search_results)
                    
                    # Rate limiting
                    await asyncio.sleep(2)
            
            logger.info(f"Web search returned {len(results)} results")
            return results[:self.max_web_results]
            
        except Exception as e:
            logger.error(f"Web search failed: {e}")
            return []
    
    async def _duckduckgo_search(
        self,
        session: aiohttp.ClientSession,
        query: str
    ) -> List[Dict]:
        """Search DuckDuckGo"""
        try:
            url = f"https://html.duckduckgo.com/html/?q={query}"
            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
            }
            
            async with session.get(url, headers=headers, timeout=10) as response:
                if response.status != 200:
                    return []
                
                html = await response.text()
                soup = BeautifulSoup(html, 'html.parser')
                
                results = []
                for result_div in soup.find_all('div', class_='result')[:5]:
                    title_tag = result_div.find('a', class_='result__a')
                    snippet_tag = result_div.find('a', class_='result__snippet')
                    
                    if title_tag and snippet_tag:
                        results.append({
                            'title': title_tag.get_text(strip=True),
                            'url': title_tag.get('href', ''),
                            'snippet': snippet_tag.get_text(strip=True),
                            'source': 'web'
                        })
                
                return results
                
        except Exception as e:
            logger.error(f"DuckDuckGo search failed: {e}")
            return []
    
    def _combine_context(
        self,
        rag_results: List[Dict],
        web_results: List[Dict]
    ) -> str:
        """Combine RAG and web results into context string"""
        context_parts = []
        
        # Add RAG results
        if rag_results:
            context_parts.append("=== Knowledge Base Results ===\n")
            for i, result in enumerate(rag_results, 1):
                context_parts.append(f"\n[Source {i}]")
                context_parts.append(f"Content: {result.get('content', '')}")
                if 'metadata' in result:
                    context_parts.append(f"Metadata: {result['metadata']}")
        
        # Add web results
        if web_results:
            context_parts.append("\n\n=== Web Search Results ===\n")
            for i, result in enumerate(web_results, 1):
                context_parts.append(f"\n[Web Source {i}]")
                context_parts.append(f"Title: {result.get('title', '')}")
                context_parts.append(f"URL: {result.get('url', '')}")
                context_parts.append(f"Snippet: {result.get('snippet', '')}")
        
        return "\n".join(context_parts)
    
    async def _synthesize_findings(
        self,
        subtask: Dict,
        context: str
    ) -> Dict[str, Any]:
        """Use LLM to synthesize findings from context"""
        
        system_prompt = """You are an expert research analyst. Your task is to synthesize research findings from provided sources.

CRITICAL RULES:
1. Only use information from the provided sources
2. Cite specific sources for each claim
3. If sources conflict, note the discrepancy
4. If information is insufficient, clearly state what's missing
5. Indicate confidence level for each finding
6. Flag any legal, regulatory, or ethical concerns

Output must be valid JSON with this structure:
{
    "summary": "2-3 paragraph executive summary",
    "key_points": ["point 1", "point 2", "..."],
    "recommendations": ["recommendation 1", "..."],
    "concerns": "any legal/ethical/regulatory concerns",
    "confidence_factors": ["what increases confidence", "what decreases it"],
    "missing_information": ["what information is lacking"]
}"""
        
        user_prompt = f"""Research Task: {subtask['name']}

Questions to answer:
{json.dumps(subtask['queries'], indent=2)}

Available Information:
{context}

Directive Context: {subtask.get('directive_context', '')}

Synthesize the findings and provide structured output."""
        
        try:
            synthesis_text = await self.llm_call(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                temperature=0.1  # Low temperature for factual output
            )
            
            # Parse JSON response
            synthesis = json.loads(synthesis_text)
            return synthesis
            
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse LLM JSON output: {e}")
            # Fallback: return raw text in summary
            return {
                'summary': synthesis_text,
                'key_points': [],
                'recommendations': [],
                'concerns': '',
                'confidence_factors': [],
                'missing_information': []
            }
    
    async def llm_call(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.7
    ) -> str:
        """Call Groq API"""
        
        if not self.groq_api_key:
            raise Exception("Groq API key not configured")
        
        headers = {
            'Authorization': f'Bearer {self.groq_api_key}',
            'Content-Type': 'application/json'
        }
        
        payload = {
            'model': self.groq_model,
            'messages': [
                {'role': 'system', 'content': system_prompt},
                {'role': 'user', 'content': user_prompt}
            ],
            'temperature': temperature,
            'max_tokens': 2048
        }
        
        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    self.groq_api_url,
                    headers=headers,
                    json=payload,
                    timeout=60
                ) as response:
                    if response.status != 200:
                        error_text = await response.text()
                        raise Exception(f"Groq API error: {error_text}")
                    
                    data = await response.json()
                    return data['choices'][0]['message']['content']
                    
        except Exception as e:
            logger.error(f"LLM call failed: {e}")
            raise
    
    def _extract_sources(
        self,
        rag_results: List[Dict],
        web_results: List[Dict]
    ) -> List[str]:
        """Extract source citations"""
        sources = []
        
        # RAG sources
        for result in rag_results:
            if 'metadata' in result and 'source' in result['metadata']:
                sources.append(result['metadata']['source'])
            elif 'source' in result:
                sources.append(result['source'])
        
        # Web sources
        for result in web_results:
            if 'url' in result and result['url']:
                sources.append(f"{result.get('title', 'Web Source')}: {result['url']}")
        
        return list(set(sources))  # Remove duplicates
    
    def _calculate_confidence(
        self,
        synthesis: Dict,
        sources: List[str]
    ) -> float:
        """Calculate confidence score (0.0 - 1.0)"""
        confidence = 0.5  # Base confidence
        
        # Increase confidence based on sources
        if len(sources) >= self.min_sources:
            confidence += 0.2
        
        if len(sources) >= 5:
            confidence += 0.1
        
        # Decrease confidence if missing information noted
        if synthesis.get('missing_information'):
            confidence -= 0.2
        
        # Decrease confidence if concerns noted
        if synthesis.get('concerns'):
            confidence -= 0.1
        
        # Check confidence factors from LLM
        if synthesis.get('confidence_factors'):
            # Simple heuristic based on count
            positive_factors = len([f for f in synthesis['confidence_factors'] 
                                   if 'increase' in f.lower() or 'high' in f.lower()])
            if positive_factors > 0:
                confidence += 0.1
        
        # Clamp between 0 and 1
        return max(0.0, min(1.0, confidence))
    
    def _check_escalation(
        self,
        confidence: float,
        sources: List[str],
        synthesis: Dict
    ) -> tuple[bool, Optional[str]]:
        """Determine if escalation to CEO needed"""
        
        # Check confidence threshold
        if confidence < self.min_confidence:
            return True, f"low_confidence (score: {confidence:.2f})"
        
        # Check minimum sources
        if len(sources) < self.min_sources:
            return True, f"insufficient_sources (found: {len(sources)})"
        
        # Check for legal/regulatory concerns
        concerns = synthesis.get('concerns', '').lower()
        if any(keyword in concerns for keyword in ['legal', 'regulatory', 'compliance', 'law']):
            return True, "legal_risk"
        
        # Check for ethical concerns
        if any(keyword in concerns for keyword in ['ethical', 'ethics', 'privacy', 'security risk']):
            return True, "ethical_concern"
        
        return False, None