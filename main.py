#!/usr/bin/env python3
import sys
import os
import traceback

try:
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

import click
import yaml
from pathlib import Path
from datetime import datetime

BASE_DIR = Path(__file__).parent


def load_config():
    config_path = BASE_DIR / "config.yaml"
    with open(config_path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


@click.group()
def cli():
    pass


@cli.command()
@click.option(
    "--platform", "-p", multiple=True, default=["boss"], help="Platform: boss, liepin"
)
@click.option("--keyword", "-k", default=None, help="Search keyword")
@click.option("--city", "-c", default=None, help="City")
@click.option("--pages", "-n", default=None, type=int, help="Pages to crawl")
def crawl(platform, keyword, city, pages):
    config = load_config()
    crawl_config = config.get("crawl", {})

    keyword = keyword or crawl_config.get("keyword", "algorithm engineer")
    city = city or crawl_config.get("city", "beijing")
    pages = pages or crawl_config.get("pages", 5)

    output_dir = BASE_DIR / config.get("output", {}).get("raw_dir", "data/raw")
    output_dir.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    all_jobs = []

    for p in platform:
        print(f"Crawling {p}...", flush=True)
        try:
            if p == "boss":
                from spiders.boss_dp import BossSpiderDrission

                spider = BossSpiderDrission(config)
                jobs = spider.crawl(keyword=keyword, city=city, pages=pages)
            elif p == "liepin":
                from spiders.liepin_dp import LiepinSpiderDP

                spider = LiepinSpiderDP(config)
                jobs = spider.crawl(keyword=keyword, city=city, pages=pages)
            else:
                print(f"Unknown platform: {p}", flush=True)
                continue
            all_jobs.extend(jobs)
            print(f"{p} done, got {len(jobs)} jobs", flush=True)
        except Exception as e:
            import traceback

            print(f"{p} error: {e}", flush=True)
            traceback.print_exc()

    if all_jobs:
        import pandas as pd

        df = pd.DataFrame(all_jobs)
        output_file = output_dir / f"jobs_{timestamp}.csv"
        df.to_csv(output_file, index=False, encoding="utf-8-sig")
        print(f"Saved to {output_file}", flush=True)
    else:
        print("No data fetched", flush=True)


@cli.command()
@click.option("--input", "-i", "input_file", required=True, help="Input CSV file")
@click.option("--output", "-o", "output_file", default=None, help="Output Excel file")
@click.option("--ai", is_flag=True, help="Enable AI analysis")
def analyze(input_file, output_file, ai):
    import pandas as pd
    from analyzer.rules import RuleEngine
    from analyzer.report import ReportGenerator

    config = load_config()
    input_path = Path(input_file)
    if not input_path.exists():
        print(f"File not found: {input_file}", flush=True)
        return

    df = pd.read_csv(input_path, encoding="utf-8-sig")
    print(f"Read {len(df)} records", flush=True)

    engine = RuleEngine(config.get("rules", {}))
    results = engine.analyze(df)
    print("Rule analysis done", flush=True)

    if ai and config.get("ai", {}).get("enabled"):
        from analyzer.ai_judge import AIAnalyzer

        analyzer = AIAnalyzer(config.get("ai", {}))
        results = analyzer.analyze(results)
        print("AI analysis done", flush=True)

    if output_file is None:
        output_dir = BASE_DIR / config.get("output", {}).get(
            "result_dir", "data/result"
        )
        output_dir.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_file = output_dir / f"report_{timestamp}.xlsx"

    generator = ReportGenerator()
    generator.generate(results, output_file)
    print(f"Report saved: {output_file}", flush=True)


if __name__ == "__main__":
    try:
        cli()
    except Exception as e:
        print(f"ERROR: {e}", flush=True)
        traceback.print_exc()
        input("Press Enter to exit...")
