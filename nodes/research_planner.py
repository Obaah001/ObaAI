"""
Research Planner - Decomposes CEO directives into subtasks
"""

import logging
from typing import Dict, Any, List
import uuid

logger = logging.getLogger(__name__)


class ResearchPlanner:
    """
    Breaks down research directives into executable subtasks.
    
    Takes a high-level CEO directive and creates a structured
    research plan with specific, actionable subtasks.
    """
    
    def __init__(self, config):
        self.config = config
        
        # Standard research categories
        self.research_categories = [
            'market_analysis',
            'competitor_research',
            'technical_feasibility',
            'regulatory_compliance',
            'financial_viability',
            'customer_research',
            'trend_analysis'
        ]
        
        # Directive type templates
        self.templates = self._initialize_templates()
    
    def _initialize_templates(self) -> Dict[str, List[Dict]]:
        """Initialize subtask templates for different directive types"""
        return {
            'market_research': [
                {
                    'name': 'Market Size Analysis',
                    'category': 'market_analysis',
                    'priority': 1,
                    'queries': [
                        'What is the total addressable market size?',
                        'What is the market growth rate?',
                        'Who are the major players?'
                    ]
                },
                {
                    'name': 'Competitor Analysis',
                    'category': 'competitor_research',
                    'priority': 1,
                    'queries': [
                        'Who are the top competitors?',
                        'What are their strengths and weaknesses?',
                        'What is their pricing strategy?'
                    ]
                },
                {
                    'name': 'Customer Analysis',
                    'category': 'customer_research',
                    'priority': 2,
                    'queries': [
                        'Who is the target customer?',
                        'What are their pain points?',
                        'What solutions do they currently use?'
                    ]
                },
                {
                    'name': 'Market Gaps & Opportunities',
                    'category': 'market_analysis',
                    'priority': 2,
                    'queries': [
                        'What gaps exist in the market?',
                        'What are underserved segments?',
                        'What opportunities exist?'
                    ]
                }
            ],
            
            'product_research': [
                {
                    'name': 'Technical Feasibility',
                    'category': 'technical_feasibility',
                    'priority': 1,
                    'queries': [
                        'What technology stack is required?',
                        'What are technical challenges?',
                        'What resources are needed?'
                    ]
                },
                {
                    'name': 'Feature Analysis',
                    'category': 'market_analysis',
                    'priority': 1,
                    'queries': [
                        'What are must-have features?',
                        'What features do competitors offer?',
                        'What would differentiate this product?'
                    ]
                },
                {
                    'name': 'Development Timeline',
                    'category': 'technical_feasibility',
                    'priority': 2,
                    'queries': [
                        'How long would development take?',
                        'What is the MVP scope?',
                        'What are development milestones?'
                    ]
                }
            ],
            
            'regulatory_research': [
                {
                    'name': 'Legal Requirements',
                    'category': 'regulatory_compliance',
                    'priority': 1,
                    'queries': [
                        'What regulations apply?',
                        'What licenses are required?',
                        'What compliance standards must be met?'
                    ]
                },
                {
                    'name': 'Risk Assessment',
                    'category': 'regulatory_compliance',
                    'priority': 1,
                    'queries': [
                        'What are regulatory risks?',
                        'What penalties exist for non-compliance?',
                        'What recent regulatory changes affect this?'
                    ]
                }
            ],
            
            'financial_research': [
                {
                    'name': 'Cost Analysis',
                    'category': 'financial_viability',
                    'priority': 1,
                    'queries': [
                        'What are startup costs?',
                        'What are ongoing operational costs?',
                        'What is break-even point?'
                    ]
                },
                {
                    'name': 'Revenue Model',
                    'category': 'financial_viability',
                    'priority': 1,
                    'queries': [
                        'What revenue models are viable?',
                        'What is realistic pricing?',
                        'What is revenue potential?'
                    ]
                },
                {
                    'name': 'Funding Requirements',
                    'category': 'financial_viability',
                    'priority': 2,
                    'queries': [
                        'How much funding is needed?',
                        'What funding sources are available?',
                        'What is the funding timeline?'
                    ]
                }
            ],
            
            'general_research': [
                {
                    'name': 'Overview Analysis',
                    'category': 'market_analysis',
                    'priority': 1,
                    'queries': [
                        'What is the current state of this topic?',
                        'What are key trends?',
                        'What are major developments?'
                    ]
                },
                {
                    'name': 'Key Players',
                    'category': 'competitor_research',
                    'priority': 1,
                    'queries': [
                        'Who are the major players?',
                        'What are their strategies?',
                        'What is their market position?'
                    ]
                },
                {
                    'name': 'Opportunities & Challenges',
                    'category': 'market_analysis',
                    'priority': 2,
                    'queries': [
                        'What opportunities exist?',
                        'What are the challenges?',
                        'What is the outlook?'
                    ]
                }
            ]
        }
    
    async def decompose(
        self,
        directive_text: str,
        directive_type: str = 'general_research'
    ) -> List[Dict[str, Any]]:
        """
        Decompose directive into subtasks.
        
        Args:
            directive_text: The CEO's directive
            directive_type: Type of research requested
            
        Returns:
            List of subtasks with queries and priorities
        """
        logger.info(f"Decomposing directive: {directive_text}")
        logger.info(f"Directive type: {directive_type}")
        
        # Get template for this directive type
        template = self.templates.get(
            directive_type,
            self.templates['general_research']
        )
        
        # Create subtasks from template
        subtasks = []
        for template_task in template:
            subtask = {
                'id': str(uuid.uuid4()),
                'name': template_task['name'],
                'category': template_task['category'],
                'priority': template_task['priority'],
                'queries': self._contextualize_queries(
                    template_task['queries'],
                    directive_text
                ),
                'status': 'pending',
                'estimated_time_minutes': self._estimate_time(template_task),
                'directive_context': directive_text
            }
            subtasks.append(subtask)
        
        # Sort by priority
        subtasks.sort(key=lambda x: x['priority'])
        
        logger.info(f"Created {len(subtasks)} subtasks")
        
        return subtasks
    
    def _contextualize_queries(
        self,
        queries: List[str],
        directive_text: str
    ) -> List[str]:
        """
        Adapt generic queries to specific directive context.
        
        For example, if directive is "Research fintech for Gen Z",
        "What is the market size?" becomes
        "What is the fintech market size for Gen Z demographic?"
        """
        # Extract key terms from directive
        # Simple version - just append context
        contextualized = []
        for query in queries:
            # Add directive context to make query more specific
            contextualized.append(f"{query} (Context: {directive_text})")
        
        return contextualized
    
    def _estimate_time(self, task_template: Dict) -> int:
        """Estimate time needed for subtask in minutes"""
        # Base estimate on priority and category
        base_times = {
            'market_analysis': 30,
            'competitor_research': 45,
            'technical_feasibility': 40,
            'regulatory_compliance': 50,
            'financial_viability': 35,
            'customer_research': 40,
            'trend_analysis': 30
        }
        
        base_time = base_times.get(task_template['category'], 30)
        
        # Adjust for number of queries
        query_time = len(task_template['queries']) * 10
        
        return base_time + query_time
    
    def add_custom_template(
        self,
        template_name: str,
        subtasks: List[Dict]
    ):
        """Allow adding custom research templates"""
        self.templates[template_name] = subtasks
        logger.info(f"Added custom template: {template_name}")
    
    def get_available_templates(self) -> List[str]:
        """Get list of available directive types"""
        return list(self.templates.keys())
    
    async def refine_plan(
        self,
        subtasks: List[Dict],
        feedback: str
    ) -> List[Dict]:
        """
        Refine research plan based on feedback.
        Could be used if CEO wants to adjust the plan.
        """
        # For now, simple implementation
        # In future, could use LLM to intelligently adjust plan
        logger.info(f"Refining plan based on feedback: {feedback}")
        
        # Add feedback as context to all subtasks
        for subtask in subtasks:
            subtask['refinement_notes'] = feedback
        
        return subtasks