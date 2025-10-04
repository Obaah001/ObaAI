import asyncio
from nodes.rag_client import RAGClient
import yaml

async def main():
    with open('configs/research_config.yaml') as f:
        config = yaml.safe_load(f)
    
    rag = RAGClient(config)
    await rag.seed_initial_knowledge()
    
    print("Knowledge base seeded!")
    print(rag.get_collection_stats())

if __name__ == "__main__":
    asyncio.run(main())