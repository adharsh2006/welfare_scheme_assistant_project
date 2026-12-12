import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.config.settings import load_settings
from backend.ingestion.knowledge_base import SchemeKnowledgeBase
from backend.ingestion.myscheme_crawler import OFFICIAL_MYSCHEME_SLUGS, MySchemeCrawler
from scripts.build_index import build_all_indexes


def main():
    parser = argparse.ArgumentParser(description="Ingest official schemes from myScheme.gov.in")
    parser.add_argument(
        "--all",
        action="store_true",
        help="Discover and ingest ALL Central & State schemes from myscheme.gov.in/sitemap.xml",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=0,
        help="Optional max number of schemes to crawl (0 = no limit)",
    )
    parser.add_argument(
        "--skip-existing",
        action="store_true",
        help="Skip schemes already present in schemes.json",
    )
    args = parser.parse_args()

    cfg = load_settings()
    ing = cfg["ingestion"]
    crawler = MySchemeCrawler(
        user_agent=ing["user_agent"],
        timeout=ing["request_timeout_seconds"],
        rate_limit_delay=0.35,
        respect_robots=ing["respect_robots_txt"],
    )
    kb = SchemeKnowledgeBase()

    if args.all:
        print("Discovering all official scheme URLs from myscheme.gov.in/sitemap.xml...")
        slugs = crawler.discover_all_slugs_from_sitemap()
        print(f"Discovered {len(slugs)} scheme slugs from official sitemap.")
    else:
        slugs = list(OFFICIAL_MYSCHEME_SLUGS)

    if args.skip_existing:
        existing = set(kb.records.keys())
        slugs = [s for s in slugs if f"myscheme-{s}" not in existing]
        print(f"Remaining new slugs after skipping existing: {len(slugs)}")

    if args.limit > 0:
        slugs = slugs[: args.limit]

    print(f"Crawling {len(slugs)} official schemes with batch checkpointing...")

    def save_batch(batch):
        stats = kb.upsert_records(batch)
        print(f"Checkpoint saved batch ({len(batch)} schemes): {stats}")

    result = crawler.crawl_curated(slugs=slugs, batch_size=25, on_batch=save_batch)
    kb.add_log(
        "myscheme_crawl",
        "completed",
        f"Fetched {len(result['records'])} schemes; failed {len(result['failed'])} slugs.",
    )
    print("Rebuilding FAISS & BM25 indexes...")
    build_all_indexes()
    print("Coverage report:", json.dumps(kb.coverage_report(), indent=2))


if __name__ == "__main__":
    main()
