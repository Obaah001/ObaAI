import asyncio
import asyncpg

async def submit():
    conn = await asyncpg.connect(
        host='localhost',
        port=5432,
        user='postgres',
        password='postgres',
        database='ai_company'
    )
    
    result = await conn.fetchrow("""
        INSERT INTO directives (description, directive_type, assigned_to, priority)
        VALUES ($1, $2, 'research', 1)
        RETURNING id
    """, 
        "Research the market for AI-powered code review tools",
        "product_research"
    )
    
    await conn.close()
    print(f"Directive submitted: {result['id']}")

asyncio.run(submit())