import asyncio
import logging
import yaml
from environment_core import AICompanyEnvironment, EnvironmentConfig
from nodes.research_node import ResearchNode

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

async def main():
    env_config = EnvironmentConfig()
    env = AICompanyEnvironment(env_config)
    await env.initialize()
    
    with open('configs/research_config.yaml') as f:
        research_config = yaml.safe_load(f)
    
    research_node = ResearchNode(research_config, env)
    await research_node.start()
    
    logger.info("Research Node running. Press Ctrl+C to stop.")
    
    try:
        while True:
            await asyncio.sleep(1)
    except KeyboardInterrupt:
        logger.info("Shutting down...")
        await env.shutdown()

if __name__ == "__main__":
    asyncio.run(main())