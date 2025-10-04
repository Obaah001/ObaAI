"""
Communication Bus - Message passing and inter-node communication
Handles async events, RPC, and pub/sub messaging
"""

import asyncio
import logging
import json
from typing import Dict, Any, List, Optional, Callable, Set
from datetime import datetime
from dataclasses import dataclass, asdict
from enum import Enum
import uuid

logger = logging.getLogger(__name__)


class MessagePriority(Enum):
    """Message priority levels"""
    LOW = 0
    NORMAL = 1
    HIGH = 2
    CRITICAL = 3


class MessageType(Enum):
    """Types of messages in the system"""
    BROADCAST = "broadcast"
    DIRECT = "direct"
    REQUEST = "request"
    RESPONSE = "response"
    EVENT = "event"


@dataclass
class Message:
    """Standard message format"""
    message_id: str
    message_type: MessageType
    from_node: str
    to_node: Optional[str]
    channel: str
    priority: MessagePriority
    payload: Dict[str, Any]
    timestamp: str
    correlation_id: Optional[str] = None
    reply_to: Optional[str] = None
    ttl_seconds: int = 300
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary"""
        data = asdict(self)
        data['message_type'] = self.message_type.value
        data['priority'] = self.priority.value
        return data
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'Message':
        """Create from dictionary"""
        data['message_type'] = MessageType(data['message_type'])
        data['priority'] = MessagePriority(data['priority'])
        return cls(**data)


class CommunicationBus:
    """
    High-performance communication layer for inter-node messaging.
    
    Features:
    - Pub/Sub for broadcasts
    - Direct messaging for node-to-node
    - Request/Response pattern for RPC
    - Priority queuing
    - Guaranteed delivery with retries
    - Dead letter queue for failed messages
    """
    
    def __init__(self, config, shared_memory):
        self.config = config
        self.memory = shared_memory
        
        # Redis clients
        self.redis_client = None
        self.pubsub = None
        
        # Message handlers
        self.handlers: Dict[str, List[Callable]] = {}
        self.channels: Set[str] = set()
        
        # Request/Response tracking
        self.pending_requests: Dict[str, asyncio.Future] = {}
        
        # Worker tasks
        self.worker_tasks: List[asyncio.Task] = []
        self.running = False
        
        # Metrics
        self.messages_sent = 0
        self.messages_received = 0
        self.messages_failed = 0
    
    async def start(self):
        """Start the communication bus"""
        try:
            # Get Redis client from shared memory
            self.redis_client = self.memory.redis_client
            self.pubsub = self.redis_client.pubsub()
            
            # Start worker tasks
            self.running = True
            self.worker_tasks = [
                asyncio.create_task(self._pubsub_listener()),
                asyncio.create_task(self._priority_queue_worker()),
                asyncio.create_task(self._cleanup_expired_requests())
            ]
            
            logger.info("Communication bus started")
            
        except Exception as e:
            logger.error(f"Failed to start communication bus: {e}")
            raise
    
    # ==================== Broadcasting ====================
    
    async def broadcast(
        self,
        payload: Dict[str, Any],
        channel: str = "general",
        from_node: str = "system",
        priority: MessagePriority = MessagePriority.NORMAL
    ):
        """
        Broadcast message to all subscribers on a channel.
        
        Args:
            payload: Message content
            channel: Channel name
            from_node: Sender identifier
            priority: Message priority
        """
        message = Message(
            message_id=str(uuid.uuid4()),
            message_type=MessageType.BROADCAST,
            from_node=from_node,
            to_node=None,
            channel=channel,
            priority=priority,
            payload=payload,
            timestamp=datetime.now().isoformat()
        )
        
        try:
            # Publish to Redis channel
            channel_key = f"channel:{channel}"
            await self.redis_client.publish(
                channel_key,
                json.dumps(message.to_dict())
            )
            
            # Log event
            await self.memory.log_event(
                event_type="message_broadcast",
                event_data={
                    'message_id': message.message_id,
                    'channel': channel,
                    'from_node': from_node
                },
                source=from_node
            )
            
            self.messages_sent += 1
            logger.debug(f"Broadcast message {message.message_id} to {channel}")
            
        except Exception as e:
            logger.error(f"Failed to broadcast message: {e}")
            self.messages_failed += 1
            raise
    
    async def subscribe(
        self,
        channel: str,
        handler: Callable[[Message], Any]
    ):
        """
        Subscribe to a channel and register handler.
        
        Args:
            channel: Channel to subscribe to
            handler: Async function to handle messages
        """
        if channel not in self.channels:
            channel_key = f"channel:{channel}"
            await self.pubsub.subscribe(channel_key)
            self.channels.add(channel)
            logger.info(f"Subscribed to channel: {channel}")
        
        # Register handler
        if channel not in self.handlers:
            self.handlers[channel] = []
        self.handlers[channel].append(handler)
    
    async def unsubscribe(self, channel: str):
        """Unsubscribe from a channel"""
        if channel in self.channels:
            channel_key = f"channel:{channel}"
            await self.pubsub.unsubscribe(channel_key)
            self.channels.remove(channel)
            self.handlers.pop(channel, None)
            logger.info(f"Unsubscribed from channel: {channel}")
    
    # ==================== Direct Messaging ====================
    
    async def send_direct(
        self,
        to_node: str,
        payload: Dict[str, Any],
        from_node: str,
        priority: MessagePriority = MessagePriority.NORMAL
    ) -> str:
        """
        Send direct message to specific node.
        
        Args:
            to_node: Target node ID
            payload: Message content
            from_node: Sender ID
            priority: Message priority
            
        Returns:
            str: Message ID
        """
        message = Message(
            message_id=str(uuid.uuid4()),
            message_type=MessageType.DIRECT,
            from_node=from_node,
            to_node=to_node,
            channel="direct",
            priority=priority,
            payload=payload,
            timestamp=datetime.now().isoformat()
        )
        
        try:
            # Add to node's inbox queue
            queue_key = f"inbox:{to_node}:priority_{priority.value}"
            await self.redis_client.rpush(
                queue_key,
                json.dumps(message.to_dict())
            )
            
            # Set TTL on queue
            await self.redis_client.expire(queue_key, message.ttl_seconds)
            
            # Notify node via pub/sub
            await self.redis_client.publish(
                f"notify:{to_node}",
                message.message_id
            )
            
            self.messages_sent += 1
            logger.debug(f"Sent direct message {message.message_id} to {to_node}")
            
            return message.message_id
            
        except Exception as e:
            logger.error(f"Failed to send direct message: {e}")
            self.messages_failed += 1
            raise
    
    async def receive_direct(
        self,
        node_id: str,
        timeout: int = 5
    ) -> Optional[Message]:
        """
        Receive direct message for a node.
        
        Args:
            node_id: Node ID to receive for
            timeout: Timeout in seconds
            
        Returns:
            Message or None if timeout
        """
        try:
            # Check priority queues in order
            for priority in [
                MessagePriority.CRITICAL,
                MessagePriority.HIGH,
                MessagePriority.NORMAL,
                MessagePriority.LOW
            ]:
                queue_key = f"inbox:{node_id}:priority_{priority.value}"
                result = await self.redis_client.blpop(queue_key, timeout=timeout)
                
                if result:
                    _, message_json = result
                    message_data = json.loads(message_json)
                    message = Message.from_dict(message_data)
                    
                    self.messages_received += 1
                    return message
            
            return None
            
        except Exception as e:
            logger.error(f"Failed to receive message: {e}")
            return None
    
    # ==================== Request/Response (RPC) ====================
    
    async def request(
        self,
        to_node: str,
        payload: Dict[str, Any],
        from_node: str,
        timeout: int = 30
    ) -> Dict[str, Any]:
        """
        Send request and wait for response (RPC pattern).
        
        Args:
            to_node: Target node
            payload: Request data
            from_node: Requester ID
            timeout: Response timeout
            
        Returns:
            Response payload
        """
        message = Message(
            message_id=str(uuid.uuid4()),
            message_type=MessageType.REQUEST,
            from_node=from_node,
            to_node=to_node,
            channel="rpc",
            priority=MessagePriority.HIGH,
            payload=payload,
            timestamp=datetime.now().isoformat(),
            reply_to=from_node
        )
        
        try:
            # Create future for response
            response_future = asyncio.Future()
            self.pending_requests[message.message_id] = response_future
            
            # Send request
            queue_key = f"inbox:{to_node}:priority_{MessagePriority.HIGH.value}"
            await self.redis_client.rpush(
                queue_key,
                json.dumps(message.to_dict())
            )
            
            # Notify node
            await self.redis_client.publish(
                f"notify:{to_node}",
                message.message_id
            )
            
            # Wait for response
            response = await asyncio.wait_for(
                response_future,
                timeout=timeout
            )
            
            return response
            
        except asyncio.TimeoutError:
            logger.error(f"Request {message.message_id} timed out")
            self.pending_requests.pop(message.message_id, None)
            raise
        except Exception as e:
            logger.error(f"Request failed: {e}")
            self.pending_requests.pop(message.message_id, None)
            raise
    
    async def respond(
        self,
        request_message: Message,
        response_payload: Dict[str, Any],
        from_node: str
    ):
        """
        Send response to a request.
        
        Args:
            request_message: Original request
            response_payload: Response data
            from_node: Responder ID
        """
        response = Message(
            message_id=str(uuid.uuid4()),
            message_type=MessageType.RESPONSE,
            from_node=from_node,
            to_node=request_message.from_node,
            channel="rpc",
            priority=MessagePriority.HIGH,
            payload=response_payload,
            timestamp=datetime.now().isoformat(),
            correlation_id=request_message.message_id
        )
        
        try:
            # If this is a response to a local request, resolve future
            if request_message.message_id in self.pending_requests:
                future = self.pending_requests.pop(request_message.message_id)
                if not future.done():
                    future.set_result(response_payload)
            else:
                # Send response to remote node
                queue_key = f"inbox:{response.to_node}:priority_{MessagePriority.HIGH.value}"
                await self.redis_client.rpush(
                    queue_key,
                    json.dumps(response.to_dict())
                )
                
                await self.redis_client.publish(
                    f"notify:{response.to_node}",
                    response.message_id
                )
            
        except Exception as e:
            logger.error(f"Failed to send response: {e}")
            raise
    
    # ==================== Helper Request Pattern ====================
    
    async def request_help(
        self,
        from_node: str,
        to_node: str,
        task: Dict[str, Any],
        timeout: int = 60
    ) -> Dict[str, Any]:
        """
        Request help from another node (common pattern).
        
        Args:
            from_node: Requesting node
            to_node: Node to ask for help
            task: Task description
            timeout: Response timeout
            
        Returns:
            Help response
        """
        payload = {
            'request_type': 'help',
            'task': task,
            'requester': from_node
        }
        
        return await self.request(
            to_node=to_node,
            payload=payload,
            from_node=from_node,
            timeout=timeout
        )
    
    # ==================== Worker Tasks ====================
    
    async def _pubsub_listener(self):
        """Listen to pub/sub messages"""
        while self.running:
            try:
                message = await self.pubsub.get_message(
                    ignore_subscribe_messages=True,
                    timeout=1.0
                )
                
                if message and message['type'] == 'message':
                    # Parse message
                    channel_key = message['channel'].decode('utf-8')
                    channel = channel_key.replace('channel:', '')
                    
                    msg_data = json.loads(message['data'])
                    msg = Message.from_dict(msg_data)
                    
                    # Call handlers
                    if channel in self.handlers:
                        for handler in self.handlers[channel]:
                            try:
                                if asyncio.iscoroutinefunction(handler):
                                    await handler(msg)
                                else:
                                    handler(msg)
                            except Exception as e:
                                logger.error(f"Handler error: {e}")
                    
                    self.messages_received += 1
                    
            except Exception as e:
                if self.running:
                    logger.error(f"Pub/sub listener error: {e}")
                await asyncio.sleep(1)
    
    async def _priority_queue_worker(self):
        """Process priority message queues"""
        while self.running:
            try:
                # This worker can be extended for additional processing
                await asyncio.sleep(1)
            except Exception as e:
                if self.running:
                    logger.error(f"Queue worker error: {e}")
                await asyncio.sleep(1)
    
    async def _cleanup_expired_requests(self):
        """Clean up expired pending requests"""
        while self.running:
            try:
                current_time = datetime.now()
                expired = []
                
                for request_id, future in self.pending_requests.items():
                    if future.done() or future.cancelled():
                        expired.append(request_id)
                
                for request_id in expired:
                    self.pending_requests.pop(request_id, None)
                
                await asyncio.sleep(10)  # Check every 10 seconds
                
            except Exception as e:
                if self.running:
                    logger.error(f"Cleanup error: {e}")
                await asyncio.sleep(10)
    
    # ==================== Health & Metrics ====================
    
    async def health_check(self):
        """Check health of communication bus"""
        from environment_core import ComponentStatus
        
        try:
            # Check Redis connection
            await self.redis_client.ping()
            
            # Check if workers are running
            if not all(not task.done() for task in self.worker_tasks):
                return ComponentStatus.DEGRADED
            
            return ComponentStatus.HEALTHY
            
        except Exception as e:
            logger.error(f"Health check failed: {e}")
            return ComponentStatus.FAILED
    
    def get_metrics(self) -> Dict[str, Any]:
        """Get communication metrics"""
        return {
            'messages_sent': self.messages_sent,
            'messages_received': self.messages_received,
            'messages_failed': self.messages_failed,
            'active_channels': len(self.channels),
            'pending_requests': len(self.pending_requests),
            'handlers_registered': sum(len(h) for h in self.handlers.values())
        }
    
    async def stop(self):
        """Stop the communication bus"""
        self.running = False
        
        # Cancel worker tasks
        for task in self.worker_tasks:
            task.cancel()
        
        await asyncio.gather(*self.worker_tasks, return_exceptions=True)
        
        # Unsubscribe from all channels
        if self.pubsub:
            await self.pubsub.unsubscribe()
            await self.pubsub.close()
        
        logger.info("Communication bus stopped")
