#!/usr/bin/env python3
"""
CLI — run the Meta-Agent pipeline directly without starting the API.

Usage:
    python run_pipeline.py "Build a job listings dataset from US government sites"
    python run_pipeline.py "Scrape patent data from USPTO" --dataset-id existing-id-123
"""
import asyncio
import argparse
import json
import sys
import os

# Add project root to path
sys.path.insert(0, os.path.dirname(__file__))

from agent.orchestrator import run_pipeline
from utils.logger import get_logger

logger = get_logger(__name__)


async def main():
    parser = argparse.ArgumentParser(
        description="Prompt2Dataset CLI — build a dataset from a natural language prompt"
    )
    parser.add_argument(
        "prompt",
        type=str,
        help="Natural language description of the dataset to build",
    )
    parser.add_argument(
        "--dataset-id",
        type=str,
        default=None,
        help="Existing dataset ID to refresh (optional)",
    )
    parser.add_argument(
        "--output-json",
        type=str,
        default=None,
        help="Save final state to this JSON file",
    )

    args = parser.parse_args()

    print(f"\n🚀 Starting Prompt2Dataset pipeline...")
    print(f"📝 Prompt: {args.prompt}\n")

    final_state = await run_pipeline(
        prompt=args.prompt,
        dataset_id=args.dataset_id,
    )

    status = final_state.get("status")
    records = final_state.get("store_result", {}).get("sql_inserted", 0)
    dataset_id = final_state.get("dataset_id")

    print(f"\n{'✅' if status == 'done' else '❌'} Pipeline finished")
    print(f"   Status:     {status}")
    print(f"   Dataset ID: {dataset_id}")
    print(f"   Records:    {records}")

    if final_state.get("error"):
        print(f"   Error:      {final_state['error']}")

    print(f"\n📡 Query your data:")
    print(f"   GET /datasets/{dataset_id}/records")
    print(f"   GET /datasets/{dataset_id}/search?q=your+query\n")

    if args.output_json:
        # Remove non-serializable bits
        safe_state = {k: v for k, v in final_state.items() if k != "crawl_results"}
        with open(args.output_json, "w") as f:
            json.dump(safe_state, f, indent=2, default=str)
        print(f"💾 State saved to {args.output_json}")


if __name__ == "__main__":
    asyncio.run(main())
