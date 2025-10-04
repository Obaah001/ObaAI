#!/usr/bin/env python3
"""
AI Company Environment - Main Entry Point
"""

import asyncio
import logging
import signal
import sys
from environment_core import AICompanyEnvironment, EnvironmentConfig

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('logs/environment.log'),
        logging.StreamHandler(sys.stdout)
    ]
)

logger = logging.getLogger(__name__)


async def main():
    """Main entry point"""
    try:
        logger.info("=" * 60)
        logger.info("AI COMPANY ENVIRONMENT STARTING")
        logger.info("=" * 60)
        
        # Create environment
        config = EnvironmentConfig()
        env = AICompanyEnvironment(config)
        
        # Initialize
        logger.info("Initializing environment...")
        success = await env.initialize()
        
        if not success:
            logger.error("Failed to initialize environment")
            return
        
        # Check health
        health = await env.health_check()
        logger.info(f"Environment health: {health.overall_status.value}")
        
        # Display metrics
        metrics = env.get_metrics()
        logger.info(f"Environment ID: {metrics['environment_id']}")
        logger.info(f"Status: {metrics['status']}")
        logger.info(f"Registered nodes: {metrics['registered_nodes']}")
        
        logger.info("=" * 60)
        logger.info("Environment is running successfully!")
        logger.info("=" * 60)
        logger.info("Press Ctrl+C to shutdown")
        
        # Keep running
        while True:
            await asyncio.sleep(1)
            
    except KeyboardInterrupt:
        logger.info("Shutdown signal received")
    except Exception as e:
        logger.error(f"Error: {e}", exc_info=True)
    finally:
        if 'env' in locals():
            await env.shutdown()
        logger.info("Environment stopped")


if __name__ == "__main__":
    asyncio.run(main())