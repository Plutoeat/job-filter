#!/usr/bin/env python3
import sys
import os
import traceback
import random
import time
import glob as glob_mod

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.stderr.reconfigure(encoding="utf-8", errors="replace")

import yaml
import pandas as pd
from pathlib import Path
from datetime import datetime

BASE_DIR = Path(__file__).parent

CITIES = ["成都", "上海", "杭州", "南京", "苏州"]
KEYWORDS = ["射频测试工程师", "AI", "Agent", "算法工程师"]
PLATFORMS = ["boss", "liepin"]


def load_config():
    config_path = BASE_DIR / "config.yaml"
    with open(config_path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def run_single_crawl(platform, keyword, city, pages):
    config = load_config()
    try:
        if platform == "boss":
            from spiders.boss_dp import BossSpiderDrission

            spider = BossSpiderDrission(config)
        elif platform == "liepin":
            from spiders.liepin_dp import LiepinSpiderDP

            spider = LiepinSpiderDP(config)
        else:
            print(f"Unknown platform: {platform}")
            return []

        jobs = spider.crawl(keyword=keyword, city=city, pages=pages)
        return jobs
    except Exception as e:
        print(f"[ERROR] {platform}/{city}/{keyword}: {e}")
        traceback.print_exc()
        return []


def save_batch(jobs, platform, keyword, city, batch_idx):
    if not jobs:
        return None
    output_dir = BASE_DIR / "data" / "raw" / "batch"
    output_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_kw = keyword.replace("/", "_")
    filename = f"{platform}_{city}_{safe_kw}_p{batch_idx}_{timestamp}.csv"
    filepath = output_dir / filename
    df = pd.DataFrame(jobs)
    df.to_csv(filepath, index=False, encoding="utf-8-sig")
    return filepath


def merge_and_dedup():
    raw_dir = BASE_DIR / "data" / "raw" / "batch"
    csv_files = list(raw_dir.glob("*.csv"))
    if not csv_files:
        print("No CSV files found in data/raw/batch/")
        return None

    print(f"Found {len(csv_files)} CSV files, merging...")
    dfs = []
    for f in csv_files:
        try:
            df = pd.read_csv(f, encoding="utf-8-sig")
            dfs.append(df)
            print(f"  {f.name}: {len(df)} rows")
        except Exception as e:
            print(f"  Failed to read {f.name}: {e}")

    if not dfs:
        print("No valid data to merge")
        return None

    merged = pd.concat(dfs, ignore_index=True)
    print(f"Total before dedup: {len(merged)} rows")

    merged["_company_key"] = merged["company"].astype(str).str.strip().str.lower()
    merged["_title_key"] = merged["title"].astype(str).str.strip().str.lower()

    before = len(merged)

    has_job_id = "job_id" in merged.columns and merged["job_id"].notna().any()
    if has_job_id:
        deduped = merged.drop_duplicates(subset=["job_id", "platform"], keep="last")
        removed = before - len(deduped)
        if removed > 0:
            print(f"After job_id dedup: {len(deduped)} rows (removed {removed})")
        merged = deduped

    deduped = merged.drop_duplicates(
        subset=["_company_key", "_title_key", "platform"], keep="last"
    )
    removed = before - len(merged)
    merged = deduped.drop(columns=["_company_key", "_title_key"])
    after = len(merged)
    print(f"Total after dedup: {after} rows (removed {before - after} duplicates)")

    output_dir = BASE_DIR / "data" / "raw"
    output_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_file = output_dir / f"all_jobs_merged_{timestamp}.csv"
    merged.to_csv(output_file, index=False, encoding="utf-8-sig")
    print(f"Merged file saved to: {output_file}")
    return output_file


def main(test_mode=False):
    config = load_config()
    delay_min = config.get("crawl", {}).get("delay_min", 5)
    delay_max = config.get("crawl", {}).get("delay_max", 10)

    if test_mode:
        cities = ["成都"]
        keywords = ["算法工程师"]
        pages = 2
        print(f"=== TEST MODE: {cities} x {keywords} x {PLATFORMS}, {pages} pages ===")
    else:
        cities = CITIES
        keywords = KEYWORDS
        pages = 50
        print(
            f"=== FULL MODE: {len(cities)} cities x {len(keywords)} keywords x {len(PLATFORMS)} platforms, {pages} pages ==="
        )

    batch_dir = BASE_DIR / "data" / "raw" / "batch"
    batch_dir.mkdir(parents=True, exist_ok=True)
    done_tasks = set()
    for f in batch_dir.glob("*.csv"):
        name = f.stem
        parts = name.split("_")
        if len(parts) >= 3:
            done_tasks.add((parts[0], parts[1], parts[2]))
    if done_tasks:
        print(f"Found {len(done_tasks)} completed tasks, will skip them")

    total_tasks = len(cities) * len(keywords) * len(PLATFORMS)
    current_task = 0
    all_files = []

    for city in cities:
        for keyword in keywords:
            for platform in PLATFORMS:
                safe_kw = keyword.replace("/", "_")
                task_key = (platform, city, safe_kw)
                if task_key in done_tasks:
                    print(f"Skipping completed: {platform} | {city} | {keyword}")
                    continue
                current_task += 1
                print(f"\n{'=' * 60}")
                print(
                    f"[{current_task}/{total_tasks}] {platform} | {city} | {keyword} | {pages} pages"
                )
                print(f"{'=' * 60}")

                jobs = run_single_crawl(platform, keyword, city, pages)

                if jobs:
                    filepath = save_batch(jobs, platform, keyword, city, pages)
                    if filepath:
                        all_files.append(filepath)
                        print(f"Saved {len(jobs)} jobs to {filepath.name}")
                else:
                    print(f"No jobs fetched for this combination")

                if current_task < total_tasks:
                    delay = random.uniform(delay_min, delay_max)
                    print(f"Waiting {delay:.1f}s before next task...")
                    time.sleep(delay)

    print(f"\n{'=' * 60}")
    print(f"All crawl tasks completed!")
    print(f"Total batch files: {len(all_files)}")

    merged_file = merge_and_dedup()
    if merged_file:
        print(f"Final merged file: {merged_file}")


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "test"
    if mode == "test":
        main(test_mode=True)
    elif mode == "full":
        main(test_mode=False)
    elif mode == "merge":
        merge_and_dedup()
    else:
        print("Usage: python batch_crawl.py [test|full|merge]")
        print("  test  - Crawl 1 city x 1 keyword x 2 platforms x 2 pages")
        print("  full  - Full crawl: 5 cities x 4 keywords x 2 platforms x 50 pages")
        print("  merge - Merge existing batch CSVs and deduplicate")
