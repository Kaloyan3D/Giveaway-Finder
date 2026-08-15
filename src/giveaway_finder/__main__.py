from __future__ import annotations

import argparse
import asyncio

from .gui import launch_gui
from .orchestration.runner import run_search


def main() -> None:
    parser = argparse.ArgumentParser(description="Bulgarian Giveaway Finder")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--run", action="store_true", help="Run a normal public-web search")
    group.add_argument("--demo", action="store_true", help="Process offline fixtures and create a demo workbook")
    parser.add_argument("--deep", action="store_true", help="Use bounded deep discovery")
    parser.add_argument("--force-fresh", action="store_true", help="Ignore cached page content")
    args = parser.parse_args()
    if args.run or args.demo:
        result = asyncio.run(run_search(deep=args.deep, force_fresh=args.force_fresh, demo=args.demo, progress=lambda p, m, c: print(f"[{p}] {m}")))
        print(f"Active: {result.stats.active}; Review: {result.stats.review}; Expired: {result.stats.expired}")
        print(f"Excel: {result.output_path}")
    else:
        launch_gui()


if __name__ == "__main__": main()

