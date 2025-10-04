"""
Autonomous Research Node - ObaAI's First Specialist
Runs independently, researches topics, reports back to CEO
"""

import asyncio
import logging
from typing import Dict, Any, Optional, List
from datetime import datetime
from enum import Enum
import uuid

from nodes.research_planner import ResearchPlanner
from nodes.research_worker import ResearchWorker
from nodes.research_critic import ResearchCritic
from nodes.rag_client import RAGClient

logger = logging.getLogger(__name__)


class NodeState(Enum):
    """Research node operational states"""
    IDLE = "idle"
    PLANNING = "planning"
    WORKING = "working"
    VERIFYING = "verifying"
    BLOCKED = "blocked"
    REPORTING = "reporting"


class EscalationReason(Enum):
    """Reasons for CEO escalation"""
    LOW_CONFIDENCE = "low_confidence"
    LEGAL_RISK = "legal_risk"
    BUDGET_EXCEEDED = "budget_exceeded"
    TECHNICAL_BLOCK = "technical_block"
    ETHICAL_CONCERN = "ethical_concern"


class ResearchNode:
    """
    Autonomous Research Specialist
    
    Capabilities:
    - Market research and analysis
    - Competitor analysis
    - Technical feasibility assessment
    - Regulatory research
    - Trend analysis
    
    Operates autonomously but escalates to CEO when:
    - Confidence < threshold
    - Legal/regulatory concerns
    - Budget constraints
    - Ethical issues
    """
    
    def __init__(self, config, environment):
        self.config = config
        self.environment = environment
        self.node_id = "research_node_01"
        self.node_type = "research"
        
        # Initialize components
        self.planner = ResearchPlanner(config)
        self.worker = ResearchWorker(config)
        self.critic = ResearchCritic(config)
        self.rag = RAGClient(config)
        
        # State management
        self.state = NodeState.IDLE
        self.current_directive = None
        self.current_subtasks = []
        self.completed_subtasks = []
        self.escalations = []
        
        # Metrics
        self.directives_processed = 0
        self.directives_completed = 0
        self.directives_escalated = 0
        self.total_processing_time = 0
        
        # Escalation thresholds (from config)
        self.confidence_threshold = config.get('confidence_threshold', 0.6)
        self.max_retries = config.get('max_retries', 3)
        
        logger.info(f"Research Node {self.node_id} initialized")
    
    async def start(self):
        """Start the autonomous loop"""
        logger.info(f"Research Node {self.node_id} starting autonomous operation")
        
        # Register with environment
        await self.environment.register_node(
            node_id=self.node_id,
            node_type=self.node_type,
            node_instance=self
        )
        
        # Start autonomous loop
        asyncio.create_task(self.autonomous_loop())
    
    async def autonomous_loop(self):
        """
        Main autonomous operation loop
        
        Continuously:
        1. Check for new directives
        2. Process directives independently
        3. Escalate when needed
        4. Report results
        """
        logger.info("Autonomous loop started")
        
        while True:
            try:
                if self.state == NodeState.IDLE:
                    await self._check_for_directives()
                
                elif self.state == NodeState.PLANNING:
                    await self._plan_research()
                
                elif self.state == NodeState.WORKING:
                    await self._execute_research()
                
                elif self.state == NodeState.VERIFYING:
                    await self._verify_results()
                
                elif self.state == NodeState.BLOCKED:
                    await self._handle_blocked_state()
                
                elif self.state == NodeState.REPORTING:
                    await self._generate_report()
                
                await asyncio.sleep(5)  # Check every 5 seconds
                
            except Exception as e:
                logger.error(f"Error in autonomous loop: {e}")
                await self._handle_error(e)
                await asyncio.sleep(10)
    
    async def _check_for_directives(self):
        """Check for new CEO directives"""
        try:
            # Query database for pending directives assigned to research
            directive = await self.environment.shared_memory.postgres_pool.fetchrow("""
                SELECT * FROM directives 
                WHERE status = 'pending' 
                AND assigned_to = $1
                ORDER BY priority DESC, created_at ASC
                LIMIT 1
            """, self.node_type)
            
            if directive:
                self.current_directive = dict(directive)
                self.state = NodeState.PLANNING
                
                logger.info(f"New directive received: {directive['id']}")
                logger.info(f"Directive: {directive['description']}")
                
                # Update directive status
                await self.environment.shared_memory.postgres_pool.execute("""
                    UPDATE directives 
                    SET status = 'in_progress', 
                        started_at = NOW(),
                        assigned_node = $1
                    WHERE id = $2
                """, self.node_id, directive['id'])
                
                self.directives_processed += 1
                
        except Exception as e:
            logger.error(f"Error checking for directives: {e}")
    
    async def _plan_research(self):
        """Break down directive into subtasks"""
        logger.info("Planning research approach...")
        
        try:
            directive = self.current_directive
            
            # Use planner to decompose directive
            subtasks = await self.planner.decompose(
                directive_text=directive['description'],
                directive_type=directive.get('directive_type', 'general_research')
            )
            
            self.current_subtasks = subtasks
            
            logger.info(f"Research plan created: {len(subtasks)} subtasks")
            for i, task in enumerate(subtasks, 1):
                logger.info(f"  {i}. {task['name']} (priority: {task['priority']})")
            
            # Store plan
            await self._store_research_plan(subtasks)
            
            # Move to execution
            self.state = NodeState.WORKING
            
        except Exception as e:
            logger.error(f"Planning failed: {e}")
            await self._escalate(
                reason=EscalationReason.TECHNICAL_BLOCK,
                details=f"Failed to create research plan: {str(e)}"
            )
    
    async def _execute_research(self):
        """Execute research subtasks"""
        logger.info("Executing research...")
        
        try:
            # Process each subtask
            for subtask in self.current_subtasks:
                if subtask['id'] in [t['id'] for t in self.completed_subtasks]:
                    continue  # Skip already completed
                
                logger.info(f"Working on: {subtask['name']}")
                
                # Execute subtask
                result = await self.worker.perform(subtask)
                
                # Check if escalation needed
                if result.get('needs_escalation'):
                    await self._escalate(
                        reason=result['escalation_reason'],
                        details=result['escalation_details'],
                        subtask=subtask
                    )
                    return
                
                # Store result
                subtask['result'] = result
                self.completed_subtasks.append(subtask)
                
                logger.info(f"Completed: {subtask['name']} (confidence: {result.get('confidence', 0):.2f})")
            
            # All subtasks complete, move to verification
            self.state = NodeState.VERIFYING
            
        except Exception as e:
            logger.error(f"Research execution failed: {e}")
            await self._escalate(
                reason=EscalationReason.TECHNICAL_BLOCK,
                details=f"Research execution error: {str(e)}"
            )
    
    async def _verify_results(self):
        """Verify research quality and accuracy"""
        logger.info("Verifying research results...")
        
        try:
            # Run critic on all results
            verification_report = await self.critic.verify_all(
                self.completed_subtasks
            )
            
            # Check overall confidence
            if verification_report['overall_confidence'] < self.confidence_threshold:
                await self._escalate(
                    reason=EscalationReason.LOW_CONFIDENCE,
                    details=f"Research confidence {verification_report['overall_confidence']:.2f} below threshold {self.confidence_threshold}"
                )
                return
            
            # Check for legal/regulatory flags
            if verification_report.get('legal_flags'):
                await self._escalate(
                    reason=EscalationReason.LEGAL_RISK,
                    details=f"Legal concerns identified: {verification_report['legal_flags']}"
                )
                return
            
            # Check for ethical concerns
            if verification_report.get('ethical_flags'):
                await self._escalate(
                    reason=EscalationReason.ETHICAL_CONCERN,
                    details=f"Ethical concerns: {verification_report['ethical_flags']}"
                )
                return
            
            logger.info(f"Verification passed (confidence: {verification_report['overall_confidence']:.2f})")
            
            # Move to reporting
            self.state = NodeState.REPORTING
            
        except Exception as e:
            logger.error(f"Verification failed: {e}")
            await self._escalate(
                reason=EscalationReason.TECHNICAL_BLOCK,
                details=f"Verification error: {str(e)}"
            )
    
    async def _generate_report(self):
        """Generate final report for CEO"""
        logger.info("Generating final report...")
        
        try:
            directive = self.current_directive
            
            # Compile results
            report = {
                'directive_id': directive['id'],
                'directive_description': directive['description'],
                'completed_at': datetime.now().isoformat(),
                'processing_time_minutes': (datetime.now() - datetime.fromisoformat(directive['started_at'])).total_seconds() / 60,
                'subtasks_completed': len(self.completed_subtasks),
                'results': self.completed_subtasks,
                'summary': await self._generate_executive_summary(),
                'recommendations': await self._generate_recommendations(),
                'confidence_score': self._calculate_overall_confidence(),
                'sources_cited': self._extract_all_sources()
            }
            
            # Store report as artifact
            report_artifact = await self.environment.artifact_store.store_text(
                text=self._format_report_markdown(report),
                artifact_type="research_report",
                created_by=self.node_id,
                metadata={
                    'directive_id': directive['id'],
                    'report_type': 'autonomous_research'
                },
                tags=['research', 'autonomous', directive.get('directive_type', 'general')]
            )
            
            # Update directive status
            await self.environment.shared_memory.postgres_pool.execute("""
                UPDATE directives 
                SET status = 'completed',
                    completed_at = NOW(),
                    result_artifact_id = $1
                WHERE id = $2
            """, report_artifact.artifact_id, directive['id'])
            
            # Send report to CEO (via communication bus)
            await self.environment.communication_bus.broadcast({
                'event': 'research_complete',
                'directive_id': directive['id'],
                'node_id': self.node_id,
                'report_artifact_id': report_artifact.artifact_id,
                'summary': report['summary']
            }, channel='ceo_reports')
            
            logger.info(f"Report complete and delivered (artifact: {report_artifact.artifact_id})")
            
            # Reset state
            self._reset_state()
            self.directives_completed += 1
            
        except Exception as e:
            logger.error(f"Report generation failed: {e}")
            await self._escalate(
                reason=EscalationReason.TECHNICAL_BLOCK,
                details=f"Failed to generate report: {str(e)}"
            )
    
    async def _escalate(
        self,
        reason: EscalationReason,
        details: str,
        subtask: Optional[Dict] = None
    ):
        """Escalate issue to CEO"""
        logger.warning(f"ESCALATION: {reason.value} - {details}")
        
        escalation = {
            'id': str(uuid.uuid4()),
            'directive_id': self.current_directive['id'],
            'node_id': self.node_id,
            'reason': reason.value,
            'details': details,
            'subtask': subtask,
            'escalated_at': datetime.now().isoformat(),
            'current_state': self.state.value
        }
        
        self.escalations.append(escalation)
        
        # Store in database
        await self.environment.shared_memory.postgres_pool.execute("""
            INSERT INTO escalations (id, directive_id, node_id, reason, details, created_at)
            VALUES ($1, $2, $3, $4, $5, NOW())
        """, 
            escalation['id'],
            escalation['directive_id'],
            escalation['node_id'],
            escalation['reason'],
            escalation['details']
        )
        
        # Notify CEO
        await self.environment.communication_bus.broadcast({
            'event': 'escalation',
            'escalation': escalation
        }, channel='ceo_alerts')
        
        # Update directive status
        await self.environment.shared_memory.postgres_pool.execute("""
            UPDATE directives 
            SET status = 'escalated'
            WHERE id = $1
        """, self.current_directive['id'])
        
        self.state = NodeState.BLOCKED
        self.directives_escalated += 1
    
    async def _handle_blocked_state(self):
        """Wait for CEO decision when blocked"""
        # Check if CEO has responded
        directive_status = await self.environment.shared_memory.postgres_pool.fetchval("""
            SELECT status FROM directives WHERE id = $1
        """, self.current_directive['id'])
        
        if directive_status == 'ceo_approved':
            logger.info("CEO approved continuation")
            self.state = NodeState.WORKING
        elif directive_status == 'ceo_rejected':
            logger.info("CEO rejected directive")
            self._reset_state()
        
        # Otherwise keep waiting
        await asyncio.sleep(30)
    
    async def _handle_error(self, error: Exception):
        """Handle unexpected errors"""
        logger.error(f"Unexpected error: {error}", exc_info=True)
        
        if self.current_directive:
            await self._escalate(
                reason=EscalationReason.TECHNICAL_BLOCK,
                details=f"Unexpected error: {str(error)}"
            )
    
    def _reset_state(self):
        """Reset node state for next directive"""
        self.current_directive = None
        self.current_subtasks = []
        self.completed_subtasks = []
        self.escalations = []
        self.state = NodeState.IDLE
    
async def _store_research_plan(self, subtasks: List[Dict]):
    """Store research plan in shared memory"""
    import json
    
    # Convert UUIDs to strings for JSON serialization
    plan_data = {
        'directive_id': str(self.current_directive['id']),
        'subtasks': subtasks,
        'created_at': datetime.now().isoformat()
    }
    
    # Convert any UUID objects in subtasks to strings
    for task in plan_data['subtasks']:
        if 'id' in task:
            task['id'] = str(task['id'])
    
    await self.environment.shared_memory.cache_set(
        f"research_plan:{str(self.current_directive['id'])}",
        plan_data,
        ttl=86400
    )
    
    async def _generate_executive_summary(self) -> str:
        """Generate executive summary from all subtasks"""
        # Combine all results into coherent summary
        summaries = [task['result'].get('summary', '') for task in self.completed_subtasks]
        combined = "\n\n".join(summaries)
        
        # Use LLM to create executive summary
        summary_prompt = f"""Create a concise executive summary of this research:

{combined}

Provide a 2-3 paragraph summary highlighting key findings."""
        
        summary = await self.worker.llm_call(summary_prompt)
        return summary
    
    async def _generate_recommendations(self) -> List[str]:
        """Generate actionable recommendations"""
        recommendations = []
        for task in self.completed_subtasks:
            if 'recommendations' in task['result']:
                recommendations.extend(task['result']['recommendations'])
        return recommendations
    
    def _calculate_overall_confidence(self) -> float:
        """Calculate overall confidence score"""
        if not self.completed_subtasks:
            return 0.0
        
        confidences = [task['result'].get('confidence', 0) for task in self.completed_subtasks]
        return sum(confidences) / len(confidences)
    
    def _extract_all_sources(self) -> List[str]:
        """Extract all sources cited"""
        sources = set()
        for task in self.completed_subtasks:
            if 'sources' in task['result']:
                sources.update(task['result']['sources'])
        return list(sources)
    
    def _format_report_markdown(self, report: Dict) -> str:
        """Format report as markdown"""
        md = f"""# Research Report

**Directive**: {report['directive_description']}
**Completed**: {report['completed_at']}
**Processing Time**: {report['processing_time_minutes']:.1f} minutes
**Overall Confidence**: {report['confidence_score']:.2%}

## Executive Summary

{report['summary']}

## Detailed Findings

"""
        for task in report['results']:
            md += f"### {task['name']}\n\n"
            md += f"{task['result'].get('summary', 'No summary available')}\n\n"
            
            if 'key_points' in task['result']:
                md += "**Key Points:**\n"
                for point in task['result']['key_points']:
                    md += f"- {point}\n"
                md += "\n"
        
        md += "## Recommendations\n\n"
        for i, rec in enumerate(report['recommendations'], 1):
            md += f"{i}. {rec}\n"
        
        md += "\n## Sources\n\n"
        for source in report['sources_cited']:
            md += f"- {source}\n"
        
        return md
    
    def get_metrics(self) -> Dict[str, Any]:
        """Get node performance metrics"""
        return {
            'node_id': self.node_id,
            'state': self.state.value,
            'directives_processed': self.directives_processed,
            'directives_completed': self.directives_completed,
            'directives_escalated': self.directives_escalated,
            'success_rate': (
                self.directives_completed / self.directives_processed 
                if self.directives_processed > 0 else 0
            ),
            'currently_processing': self.current_directive['id'] if self.current_directive else None
        }