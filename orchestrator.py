"""
Orchestrator - The Brain
Coordinates all specialist nodes and manages workflows
"""

import asyncio
import logging
from typing import Dict, Any, List, Optional
from datetime import datetime
from enum import Enum
import uuid

logger = logging.getLogger(__name__)


class TaskStatus(Enum):
    """Task execution status"""
    PENDING = "pending"
    ROUTING = "routing"
    EXECUTING = "executing"
    REVIEWING = "reviewing"
    COMPLETED = "completed"
    FAILED = "failed"
    BLOCKED = "blocked"


class WorkflowStep(Enum):
    """Workflow execution steps"""
    ANALYZE = "analyze"
    PLAN = "plan"
    EXECUTE = "execute"
    REVIEW = "review"
    VERIFY = "verify"
    FINALIZE = "finalize"


class Orchestrator:
    """
    The Brain - Coordinates all operations in the environment.
    
    Responsibilities:
    - Task routing (which node handles what)
    - Workflow management (multi-step processes)
    - Quality control (verification and approval)
    - Resource allocation
    - Failure handling and retries
    - Human escalation when needed
    """
    
    def __init__(self, config, memory, communication, artifacts, security, monitoring):
        self.config = config
        self.memory = memory
        self.comm = communication
        self.artifacts = artifacts
        self.security = security
        self.monitoring = monitoring
        
        # Node registry
        self.available_nodes: Dict[str, Dict[str, Any]] = {}
        
        # Active workflows
        self.active_workflows: Dict[str, Dict[str, Any]] = {}
        
        # Task queue
        self.task_queue: asyncio.Queue = asyncio.Queue()
        
        # Worker pool
        self.workers: List[asyncio.Task] = []
        self.running = False
        
        # Routing rules (can be extended with ML-based routing)
        self.routing_rules = self._initialize_routing_rules()
        
        # Stats
        self.tasks_processed = 0
        self.tasks_completed = 0
        self.tasks_failed = 0
    
    async def initialize(self):
        """Initialize the orchestrator"""
        try:
            # Subscribe to system events
            await self.comm.subscribe("system", self._handle_system_event)
            await self.comm.subscribe("task_completed", self._handle_task_completion)
            
            # Start worker pool
            self.running = True
            num_workers = self.config.max_concurrent_tasks // 10
            self.workers = [
                asyncio.create_task(self._worker(i))
                for i in range(num_workers)
            ]
            
            logger.info(f"Orchestrator initialized with {num_workers} workers")
            
        except Exception as e:
            logger.error(f"Failed to initialize orchestrator: {e}")
            raise
    
    def _initialize_routing_rules(self) -> Dict[str, str]:
        """
        Define routing rules for different task types.
        Maps task_type -> node_type
        """
        return {
            'code_review': 'security',
            'build_api': 'backend',
            'create_frontend': 'frontend',
            'security_audit': 'security',
            'research': 'research',
            'write_tests': 'testing',
            'documentation': 'documentation',
            'design': 'design'
        }
    
    # ==================== Task Processing ====================
    
    async def process_task(self, task_data: Dict[str, Any]):
        """
        Main entry point for task processing.
        
        Args:
            task_data: Task information including type, parameters, etc.
        """
        task_id = task_data['task_id']
        
        try:
            logger.info(f"Processing task {task_id}: {task_data.get('task_type')}")
            
            # Update task status
            await self.memory.update_task_status(task_id, TaskStatus.ROUTING.value)
            
            # Determine if this is a simple task or complex workflow
            if self._is_complex_task(task_data):
                await self._execute_workflow(task_data)
            else:
                await self._execute_simple_task(task_data)
            
            self.tasks_processed += 1
            
        except Exception as e:
            logger.error(f"Task {task_id} processing failed: {e}")
            await self._handle_task_failure(task_id, str(e))
    
    def _is_complex_task(self, task_data: Dict[str, Any]) -> bool:
        """Determine if task requires multi-step workflow"""
        complex_types = [
            'build_feature', 'build_application', 'full_stack_development',
            'comprehensive_audit', 'research_and_implement'
        ]
        return task_data.get('task_type') in complex_types
    
    async def _execute_simple_task(self, task_data: Dict[str, Any]):
        """Execute single-node task"""
        task_id = task_data['task_id']
        
        try:
            # Route to appropriate node
            node_id = await self._route_task(task_data)
            
            if not node_id:
                raise Exception(f"No suitable node found for task type: {task_data.get('task_type')}")
            
            # Update task status
            await self.memory.update_task_status(task_id, TaskStatus.EXECUTING.value)
            
            # Send task to node
            result = await self.comm.request(
                to_node=node_id,
                payload={
                    'task_id': task_id,
                    'task_data': task_data,
                    'action': 'execute'
                },
                from_node='orchestrator',
                timeout=self.config.task_timeout_seconds
            )
            
            # Quality check
            if task_data.get('require_review', False):
                await self._review_result(task_id, result)
            
            # Store result
            await self.memory.update_task_status(
                task_id,
                TaskStatus.COMPLETED.value,
                result
            )
            
            # Broadcast completion
            await self.comm.broadcast({
                'event': 'task_completed',
                'task_id': task_id
            }, channel='task_completed')
            
            self.tasks_completed += 1
            logger.info(f"Task {task_id} completed successfully")
            
        except Exception as e:
            logger.error(f"Simple task execution failed: {e}")
            raise
    
    async def _execute_workflow(self, task_data: Dict[str, Any]):
        """Execute multi-step workflow"""
        task_id = task_data['task_id']
        workflow_id = str(uuid.uuid4())
        
        try:
            logger.info(f"Starting workflow {workflow_id} for task {task_id}")
            
            # Create workflow plan
            workflow_plan = await self._create_workflow_plan(task_data)
            
            # Track workflow
            self.active_workflows[workflow_id] = {
                'task_id': task_id,
                'plan': workflow_plan,
                'current_step': 0,
                'results': [],
                'started_at': datetime.now().isoformat()
            }
            
            # Execute workflow steps
            for step_index, step in enumerate(workflow_plan):
                self.active_workflows[workflow_id]['current_step'] = step_index
                
                logger.info(f"Workflow {workflow_id} - Step {step_index + 1}/{len(workflow_plan)}: {step['action']}")
                
                # Execute step
                step_result = await self._execute_workflow_step(
                    workflow_id,
                    step,
                    task_data
                )
                
                self.active_workflows[workflow_id]['results'].append(step_result)
                
                # Check if step requires approval
                if step.get('requires_approval', False):
                    approved = await self._request_approval(workflow_id, step_result)
                    if not approved:
                        raise Exception("Workflow step not approved")
            
            # Finalize workflow
            final_result = await self._finalize_workflow(workflow_id)
            
            # Store result
            await self.memory.update_task_status(
                task_id,
                TaskStatus.COMPLETED.value,
                final_result
            )
            
            # Clean up
            self.active_workflows.pop(workflow_id, None)
            
            self.tasks_completed += 1
            logger.info(f"Workflow {workflow_id} completed successfully")
            
        except Exception as e:
            logger.error(f"Workflow execution failed: {e}")
            self.active_workflows.pop(workflow_id, None)
            raise
    
    async def _create_workflow_plan(
        self,
        task_data: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """
        Create execution plan for complex task.
        
        Returns workflow steps with node assignments.
        """
        task_type = task_data.get('task_type')
        
        # Predefined workflow templates
        workflows = {
            'build_feature': [
                {'action': 'research_requirements', 'node_type': 'research'},
                {'action': 'design_architecture', 'node_type': 'backend'},
                {'action': 'implement_code', 'node_type': 'backend'},
                {'action': 'security_review', 'node_type': 'security', 'requires_approval': True},
                {'action': 'write_tests', 'node_type': 'testing'},
                {'action': 'generate_docs', 'node_type': 'documentation'}
            ],
            'build_application': [
                {'action': 'gather_requirements', 'node_type': 'research'},
                {'action': 'create_architecture', 'node_type': 'backend'},
                {'action': 'design_ui', 'node_type': 'design'},
                {'action': 'build_backend', 'node_type': 'backend'},
                {'action': 'build_frontend', 'node_type': 'frontend'},
                {'action': 'security_audit', 'node_type': 'security', 'requires_approval': True},
                {'action': 'integration_testing', 'node_type': 'testing'},
                {'action': 'deployment_setup', 'node_type': 'devops'},
                {'action': 'documentation', 'node_type': 'documentation'}
            ]
        }
        
        return workflows.get(task_type, [
            {'action': 'execute', 'node_type': 'backend'}
        ])
    
    async def _execute_workflow_step(
        self,
        workflow_id: str,
        step: Dict[str, Any],
        task_data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Execute a single workflow step"""
        # Find suitable node
        node_id = await self._find_node_by_type(step['node_type'])
        
        if not node_id:
            raise Exception(f"No node available for type: {step['node_type']}")
        
        # Get context from previous steps
        workflow = self.active_workflows[workflow_id]
        context = {
            'previous_results': workflow['results'],
            'workflow_id': workflow_id,
            'step_number': workflow['current_step'] + 1
        }
        
        # Execute step
        result = await self.comm.request(
            to_node=node_id,
            payload={
                'action': step['action'],
                'task_data': task_data,
                'context': context
            },
            from_node='orchestrator',
            timeout=self.config.task_timeout_seconds
        )
        
        return {
            'step': step['action'],
            'node_id': node_id,
            'result': result,
            'completed_at': datetime.now().isoformat()
        }
    
    async def _finalize_workflow(self, workflow_id: str) -> Dict[str, Any]:
        """Combine all workflow results into final output"""
        workflow = self.active_workflows[workflow_id]
        
        return {
            'workflow_id': workflow_id,
            'task_id': workflow['task_id'],
            'steps_completed': len(workflow['results']),
            'results': workflow['results'],
            'completed_at': datetime.now().isoformat()
        }
    
    # ==================== Routing ====================
    
    async def _route_task(self, task_data: Dict[str, Any]) -> Optional[str]:
        """
        Route task to appropriate node.
        
        Returns node_id or None if no suitable node found.
        """
        task_type = task_data.get('task_type')
        
        # Get node type from routing rules
        node_type = self.routing_rules.get(task_type)
        
        if not node_type:
            logger.warning(f"No routing rule for task type: {task_type}")
            return None
        
        return await self._find_node_by_type(node_type)
    
    async def _find_node_by_type(self, node_type: str) -> Optional[str]:
        """Find available node of specific type"""
        # Get all active nodes from memory
        nodes = await self.memory.list_active_nodes()
        
        # Filter by type
        matching_nodes = [
            node for node in nodes
            if node['node_type'] == node_type and node['status'] == 'healthy'
        ]
        
        if not matching_nodes:
            return None
        
        # Simple load balancing - return first available
        # TODO: Implement proper load balancing based on node capacity
        return matching_nodes[0]['id']
    
    # ==================== Quality Control ====================
    
    async def _review_result(self, task_id: str, result: Dict[str, Any]):
        """Review task result for quality"""
        # Find critic/review node
        reviewer_id = await self._find_node_by_type('security')
        
        if reviewer_id:
            review = await self.comm.request(
                to_node=reviewer_id,
                payload={
                    'action': 'review',
                    'task_id': task_id,
                    'result': result
                },
                from_node='orchestrator',
                timeout=60
            )
            
            if not review.get('approved', False):
                raise Exception(f"Quality review failed: {review.get('issues')}")
    
    async def _request_approval(
        self,
        workflow_id: str,
        step_result: Dict[str, Any]
    ) -> bool:
        """Request human approval for critical step"""
        # Store approval request
        approval_id = str(uuid.uuid4())
        await self.memory.cache_set(
            f"approval:{approval_id}",
            {
                'workflow_id': workflow_id,
                'step_result': step_result,
                'status': 'pending'
            },
            ttl=3600  # 1 hour
        )
        
        # For now, auto-approve (implement human interface later)
        logger.warning(f"Auto-approving workflow step (approval_id: {approval_id})")
        return True
    
    # ==================== Failure Handling ====================
    
    async def _handle_task_failure(self, task_id: str, error: str):
        """Handle task failure"""
        try:
            await self.memory.update_task_status(
                task_id,
                TaskStatus.FAILED.value,
                {'error': error, 'failed_at': datetime.now().isoformat()}
            )
            
            self.tasks_failed += 1
            
            # Log event
            await self.memory.log_event(
                event_type="task_failed",
                event_data={'task_id': task_id, 'error': error},
                source='orchestrator'
            )
            
        except Exception as e:
            logger.error(f"Failed to handle task failure: {e}")
    
    # ==================== Event Handlers ====================
    
    async def _handle_system_event(self, message):
        """Handle system-level events"""
        event_type = message.payload.get('event')
        
        if event_type == 'node_registered':
            node_id = message.payload.get('node_id')
            node_type = message.payload.get('node_type')
            logger.info(f"Node registered: {node_id} (type: {node_type})")
        
        elif event_type == 'node_failed':
            node_id = message.payload.get('node_id')
            logger.warning(f"Node failed: {node_id}")
            await self._handle_node_failure(node_id)
    
    async def _handle_task_completion(self, message):
        """Handle task completion events"""
        task_id = message.payload.get('task_id')
        logger.debug(f"Task completed notification: {task_id}")
    
    async def _handle_node_failure(self, node_id: str):
        """Handle node failure - reassign tasks"""
        # TODO: Implement task reassignment logic
        logger.error(f"Node failure handler not fully implemented: {node_id}")
    
    # ==================== Worker Pool ====================
    
    async def _worker(self, worker_id: int):
        """Worker coroutine that processes tasks from queue"""
        logger.info(f"Worker {worker_id} started")
        
        while self.running:
            try:
                # Get task from queue (with timeout to allow shutdown)
                try:
                    task_data = await asyncio.wait_for(
                        self.task_queue.get(),
                        timeout=1.0
                    )
                except asyncio.TimeoutError:
                    continue
                
                # Process task
                await self.process_task(task_data)
                
            except Exception as e:
                logger.error(f"Worker {worker_id} error: {e}")
                await asyncio.sleep(1)
        
        logger.info(f"Worker {worker_id} stopped")
    
    # ==================== Health & Metrics ====================
    
    async def health_check(self):
        """Check orchestrator health"""
        from environment_core import ComponentStatus
        
        try:
            # Check if workers are running
            if not all(not task.done() for task in self.workers):
                return ComponentStatus.DEGRADED
            
            return ComponentStatus.HEALTHY
            
        except Exception as e:
            logger.error(f"Health check failed: {e}")
            return ComponentStatus.FAILED
    
    def get_metrics(self) -> Dict[str, Any]:
        """Get orchestrator metrics"""
        return {
            'tasks_processed': self.tasks_processed,
            'tasks_completed': self.tasks_completed,
            'tasks_failed': self.tasks_failed,
            'active_workflows': len(self.active_workflows),
            'workers_active': len([w for w in self.workers if not w.done()]),
            'success_rate': (
                self.tasks_completed / self.tasks_processed
                if self.tasks_processed > 0 else 0
            )
        }
    
    async def shutdown(self):
        """Shutdown orchestrator"""
        logger.info("Shutting down orchestrator...")
        
        self.running = False
        
        # Cancel all workers
        for worker in self.workers:
            worker.cancel()
        
        await asyncio.gather(*self.workers, return_exceptions=True)
        
        logger.info("Orchestrator shutdown complete")