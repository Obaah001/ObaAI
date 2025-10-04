import asyncio
import logging
from typing import Dict, Any, List, Optional, Set
from datetime import datetime, timedelta
from enum import Enum
import hashlib
import secrets

logger = logging.getLogger(__name__)

# ==================== Monitoring System ====================

class MetricType(Enum):
    """Types of metrics"""
    COUNTER = "counter"
    GAUGE = "gauge"
    HISTOGRAM = "histogram"


class MonitoringSystem:
    """
    Comprehensive monitoring and observability:
    - Metrics collection
    - Health checks
    - Performance tracking
    - Alerting (basic)
    """
    
    def __init__(self, config):
        self.config = config
        self.enabled = config.metrics_enabled
        
        # Metrics storage
        self.metrics: Dict[str, List[Dict[str, Any]]] = {}
        
        # Health check tasks
        self.health_check_tasks: List[asyncio.Task] = []
        self.running = False
        
        # Component health
        self.component_health: Dict[str, str] = {}
    
    async def start(self):
        """Start monitoring system"""
        if not self.enabled:
            logger.info("Monitoring disabled")
            return
        
        try:
            self.running = True
            
            # Start background tasks
            self.health_check_tasks = [
                asyncio.create_task(self._periodic_health_check()),
                asyncio.create_task(self._metrics_aggregator())
            ]
            
            logger.info("Monitoring system started")
            
        except Exception as e:
            logger.error(f"Failed to start monitoring: {e}")
            raise
    
    # ==================== Metrics ====================
    
    def record_metric(
        self,
        name: str,
        value: float,
        metric_type: MetricType = MetricType.GAUGE,
        tags: Optional[Dict[str, str]] = None
    ):
        """Record a metric"""
        if not self.enabled:
            return
        
        if name not in self.metrics:
            self.metrics[name] = []
        
        self.metrics[name].append({
            'timestamp': datetime.now().timestamp(),
            'value': value,
            'type': metric_type.value,
            'tags': tags or {}
        })
        
        # Keep only recent metrics (last hour)
        cutoff = datetime.now().timestamp() - 3600
        self.metrics[name] = [
            m for m in self.metrics[name]
            if m['timestamp'] > cutoff
        ]
    
    def increment_counter(self, name: str, tags: Optional[Dict[str, str]] = None):
        """Increment a counter metric"""
        self.record_metric(name, 1.0, MetricType.COUNTER, tags)
    
    def record_gauge(
        self,
        name: str,
        value: float,
        tags: Optional[Dict[str, str]] = None
    ):
        """Record a gauge metric"""
        self.record_metric(name, value, MetricType.GAUGE, tags)
    
    def record_timing(
        self,
        name: str,
        duration_ms: float,
        tags: Optional[Dict[str, str]] = None
    ):
        """Record timing/latency"""
        self.record_metric(name, duration_ms, MetricType.HISTOGRAM, tags)
    
    def get_metrics(
        self,
        name: Optional[str] = None,
        since_seconds: int = 300
    ) -> Dict[str, List[Dict[str, Any]]]:
        """Get metrics"""
        if name:
            return {name: self.metrics.get(name, [])}
        
        # Return all metrics
        cutoff = datetime.now().timestamp() - since_seconds
        result = {}
        
        for metric_name, values in self.metrics.items():
            result[metric_name] = [
                v for v in values
                if v['timestamp'] > cutoff
            ]
        
        return result
    
    def get_metric_summary(self, name: str) -> Dict[str, float]:
        """Get summary statistics for a metric"""
        if name not in self.metrics or not self.metrics[name]:
            return {}
        
        values = [m['value'] for m in self.metrics[name]]
        
        return {
            'count': len(values),
            'sum': sum(values),
            'avg': sum(values) / len(values),
            'min': min(values),
            'max': max(values)
        }
    
    # ==================== Health Checks ====================
    
    def update_component_health(self, component: str, status: str):
        """Update component health status"""
        self.component_health[component] = status
    
    def get_system_health(self) -> Dict[str, Any]:
        """Get overall system health"""
        return {
            'timestamp': datetime.now().isoformat(),
            'components': self.component_health.copy(),
            'overall': self._calculate_overall_health()
        }
    
    def _calculate_overall_health(self) -> str:
        """Calculate overall system health from components"""
        if not self.component_health:
            return 'unknown'
        
        statuses = list(self.component_health.values())
        
        if all(s == 'healthy' for s in statuses):
            return 'healthy'
        elif any(s == 'failed' for s in statuses):
            return 'critical'
        elif any(s == 'degraded' for s in statuses):
            return 'degraded'
        else:
            return 'unknown'
    
    async def _periodic_health_check(self):
        """Periodic health check of all components"""
        while self.running:
            try:
                # This will be called by environment's health check
                await asyncio.sleep(
                    self.config.health_check_interval_seconds
                )
            except Exception as e:
                if self.running:
                    logger.error(f"Health check error: {e}")
                await asyncio.sleep(30)
    
    # ==================== Metrics Aggregation ====================
    
    async def _metrics_aggregator(self):
        """Aggregate and cleanup old metrics"""
        while self.running:
            try:
                # Cleanup old metrics every 5 minutes
                await asyncio.sleep(300)
                
                cutoff = datetime.now().timestamp() - 3600
                for name in list(self.metrics.keys()):
                    self.metrics[name] = [
                        m for m in self.metrics[name]
                        if m['timestamp'] > cutoff
                    ]
                
            except Exception as e:
                if self.running:
                    logger.error(f"Metrics aggregator error: {e}")
                await asyncio.sleep(300)
    
    # ==================== Tracing ====================
    
    def start_trace(self, operation: str) -> str:
        """Start distributed trace"""
        import uuid
        trace_id = str(uuid.uuid4())
        
        self.record_metric(
            f"trace.{operation}.started",
            1.0,
            MetricType.COUNTER,
            {'trace_id': trace_id}
        )
        
        return trace_id
    
    def end_trace(self, trace_id: str, operation: str, success: bool = True):
        """End distributed trace"""
        self.record_metric(
            f"trace.{operation}.completed",
            1.0,
            MetricType.COUNTER,
            {'trace_id': trace_id, 'success': str(success)}
        )
    
    # ==================== Alerting (Basic) ====================
    
    def check_alert_conditions(self) -> List[Dict[str, Any]]:
        """Check if any alert conditions are met"""
        alerts = []
        
        # Example: Check error rate
        error_metrics = self.metrics.get('tasks.failed', [])
        if error_metrics:
            recent_errors = len([
                m for m in error_metrics
                if m['timestamp'] > datetime.now().timestamp() - 300
            ])
            
            if recent_errors > 10:
                alerts.append({
                    'severity': 'warning',
                    'message': f'High error rate: {recent_errors} errors in last 5 minutes',
                    'timestamp': datetime.now().isoformat()
                })
        
        # Example: Check system health
        health = self._calculate_overall_health()
        if health in ['critical', 'degraded']:
            alerts.append({
                'severity': 'critical' if health == 'critical' else 'warning',
                'message': f'System health is {health}',
                'timestamp': datetime.now().isoformat()
            })
        
        return alerts
    
    # ==================== Dashboard Data ====================
    
    def get_dashboard_data(self) -> Dict[str, Any]:
        """Get data for monitoring dashboard"""
        return {
            'health': self.get_system_health(),
            'metrics_summary': {
                name: self.get_metric_summary(name)
                for name in self.metrics.keys()
            },
            'recent_metrics': self.get_metrics(since_seconds=60),
            'alerts': self.check_alert_conditions()
        }
    
    # ==================== Health & Shutdown ====================
    
    async def health_check(self):
        """Check monitoring system health"""
        from environment_core import ComponentStatus
        
        try:
            if not self.enabled:
                return ComponentStatus.HEALTHY
            
            # Check if tasks are running
            if not all(not task.done() for task in self.health_check_tasks):
                return ComponentStatus.DEGRADED
            
            return ComponentStatus.HEALTHY
            
        except Exception as e:
            logger.error(f"Monitoring health check failed: {e}")
            return ComponentStatus.FAILED
    
    async def stop(self):
        """Stop monitoring system"""
        self.running = False
        
        # Cancel all tasks
        for task in self.health_check_tasks:
            task.cancel()
        
        await asyncio.gather(*self.health_check_tasks, return_exceptions=True)
        
        logger.info("Monitoring system stopped")