"""
Run this directly to see the exact error with full traceback.
Usage: python debug_pipeline.py
"""
import asyncio
import sys
import os
import traceback

sys.path.insert(0, os.path.dirname(__file__))

async def main():
    print("=== Step 1: Testing Ollama connection ===")
    try:
        from extractor.ollama_client import ollama_client
        ok = await ollama_client.health_check()
        print(f"Ollama healthy: {ok}")
    except Exception as e:
        print(f"OLLAMA ERROR: {e}")
        traceback.print_exc()

    print("\n=== Step 2: Testing schema generation ===")
    try:
        from extractor.schema_generator import generate_schema
        schema = await generate_schema("job listings from government sites")
        print(f"Schema generated: {schema.get('dataset_name')}, fields: {len(schema.get('fields', []))}")
    except Exception as e:
        print(f"SCHEMA ERROR: {e}")
        traceback.print_exc()

    print("\n=== Step 3: Testing Jina search ===")
    try:
        from scraper.jina_client import jina_client
        results = await jina_client.search("government job listings USA", num_results=2)
        print(f"Jina search returned {len(results)} results")
        for r in results:
            print(f"  - {r.get('url')}")
    except Exception as e:
        print(f"JINA SEARCH ERROR: {e}")
        traceback.print_exc()

    print("\n=== Step 4: Testing Jina reader ===")
    try:
        from scraper.jina_client import jina_client
        content = await jina_client.read_url("https://www.usajobs.gov")
        print(f"Jina reader returned {len(content)} chars")
    except Exception as e:
        print(f"JINA READER ERROR: {e}")
        traceback.print_exc()

    print("\n=== Step 5: Testing planner ===")
    try:
        from agent.planner import plan
        state = {"prompt": "job listings from US government sites", "dataset_id": "test-123"}
        result = await plan(state)
        print(f"Planner returned {len(result.get('search_queries', []))} queries")
        print(f"Queries: {result.get('search_queries')}")
    except Exception as e:
        print(f"PLANNER ERROR: {e}")
        traceback.print_exc()

    print("\n=== Step 6: Running full pipeline ===")
    try:
        from agent.orchestrator import run_pipeline
        final = await run_pipeline("job listings from US government employment sites")
        print(f"Pipeline status: {final.get('status')}")
        print(f"Records: {final.get('store_result', {}).get('sql_inserted', 0)}")
        print(f"Error: {final.get('error')}")
    except Exception as e:
        print(f"PIPELINE ERROR: {e}")
        traceback.print_exc()

if __name__ == "__main__":
    asyncio.run(main())
