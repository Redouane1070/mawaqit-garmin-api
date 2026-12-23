#!/usr/bin/env python3
"""Build a validated Mawaqit mosque directory JSON for /watch/v2/nearest.

Usage examples:
  # Prefer an official export from Mawaqit if available:
  python scripts/build_mosque_directory.py --from-json export.json -o mosque-directory.json

  # Polite, resumable scan of public mosque pages by numeric ID:
  python scripts/build_mosque_directory.py --start 1 --end 60000 --delay 0.25 \
      --checkpoint mosque-directory.checkpoint.jsonl -o mosque-directory.json

Output schema matches controllers.mosqueDirectoryController.DirectoryMosque:
  [{"mosque_id": "256", "latitude": 48.84238, "longitude": 2.35483}, ...]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path
from typing import Iterable, Optional

import requests

MOSQUE_SLUG_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_-]{0,127}$")
LAT_RE = re.compile(r"latitude\s*=\s*(-?[\d.]+)")
LNG_RE = re.compile(r"longitude\s*=\s*(-?[\d.]+)")
CANONICAL_RE = re.compile(r'<link\s+rel="canonical"\s+href="https://mawaqit\.net/[^/]+/([^"/?#]+)"')
PAYLOAD_MARKER = 'id="screen-payload"'
USER_AGENT = "MawaqitGarminAPI-DirectoryBuilder/1.0 (contact@ratech.dev)"


def parse_mosque_page(html_text: str, numeric_id: int, use_slug: bool = False) -> Optional[dict]:
    """Extract a DirectoryMosque entry from a public Mawaqit page HTML."""
    if PAYLOAD_MARKER not in html_text:
        return None
    lat_match = LAT_RE.search(html_text)
    lng_match = LNG_RE.search(html_text)
    if not lat_match or not lng_match:
        return None
    try:
        latitude = float(lat_match.group(1))
        longitude = float(lng_match.group(1))
    except ValueError:
        return None
    if not (-90.0 <= latitude <= 90.0 and -180.0 <= longitude <= 180.0):
        return None
    if latitude == 0.0 and longitude == 0.0:
        return None

    mosque_id = str(numeric_id)
    if use_slug:
        canonical = CANONICAL_RE.search(html_text)
        if canonical and MOSQUE_SLUG_RE.fullmatch(canonical.group(1)):
            mosque_id = canonical.group(1)

    if not MOSQUE_SLUG_RE.fullmatch(mosque_id):
        return None
    if mosque_id.isdecimal() and len(mosque_id) > 12:
        return None

    return {
        "mosque_id": mosque_id,
        "latitude": round(latitude, 6),
        "longitude": round(longitude, 6),
    }


def convert_export(records: Iterable[dict]) -> list[dict]:
    """Convert an exported list of mosque objects into DirectoryMosque JSON."""
    seen: set[str] = set()
    output: list[dict] = []
    for raw in records:
        if not isinstance(raw, dict):
            continue
        mosque_id = str(raw.get("mosque_id") or raw.get("slug") or raw.get("id") or "").strip()
        if not mosque_id or not MOSQUE_SLUG_RE.fullmatch(mosque_id):
            continue
        if mosque_id.isdecimal() and len(mosque_id) > 12:
            continue
        if mosque_id in seen:
            continue
        try:
            latitude = float(raw["latitude"] if "latitude" in raw else raw["lat"])
            longitude = float(raw["longitude"] if "longitude" in raw else raw["lon"])
        except (KeyError, TypeError, ValueError):
            continue
        if not (-90.0 <= latitude <= 90.0 and -180.0 <= longitude <= 180.0):
            continue
        if latitude == 0.0 and longitude == 0.0:
            continue
        seen.add(mosque_id)
        output.append({
            "mosque_id": mosque_id,
            "latitude": round(latitude, 6),
            "longitude": round(longitude, 6),
        })
    output.sort(key=lambda item: item["mosque_id"])
    return output


def load_checkpoint(path: Path) -> tuple[set[int], dict[str, dict]]:
    scanned: set[int] = set()
    entries: dict[str, dict] = {}
    if not path.exists():
        return scanned, entries
    with path.open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                continue
            numeric_id = record.get("id")
            if isinstance(numeric_id, int):
                scanned.add(numeric_id)
            entry = record.get("entry")
            if isinstance(entry, dict) and "mosque_id" in entry:
                entries[entry["mosque_id"]] = entry
    return scanned, entries


def write_directory(output_path: Path, entries: dict[str, dict]) -> None:
    ordered = sorted(entries.values(), key=lambda item: item["mosque_id"])
    tmp_path = output_path.with_suffix(output_path.suffix + ".tmp")
    tmp_path.write_text(json.dumps(ordered, separators=(",", ":")), encoding="utf-8")
    tmp_path.replace(output_path)


def fetch_id(session: requests.Session, numeric_id: int, timeout: float, max_retries: int) -> tuple[str, Optional[str]]:
    url = f"https://mawaqit.net/fr/id/{numeric_id}"
    backoff = 2.0
    for attempt in range(max_retries + 1):
        try:
            resp = session.get(url, timeout=timeout)
        except requests.RequestException:
            if attempt >= max_retries:
                return "error", None
            time.sleep(backoff)
            backoff *= 2
            continue

        if resp.status_code == 404:
            return "not_found", None
        if resp.status_code == 403:
            return "forbidden", None
        if resp.status_code == 429 or resp.status_code >= 500:
            if attempt >= max_retries:
                return f"http_{resp.status_code}", None
            retry_after = resp.headers.get("Retry-After")
            wait = float(retry_after) if retry_after and retry_after.isdigit() else backoff
            time.sleep(min(wait, 60.0))
            backoff *= 2
            continue
        if resp.status_code == 200:
            return "ok", resp.text
        return f"http_{resp.status_code}", None
    return "error", None


def parse_id_list(raw: str) -> list[int]:
    return [int(part.strip()) for part in raw.split(",") if part.strip()]


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("-o", "--output", type=Path, required=True, help="Output JSON path")
    parser.add_argument("--from-json", type=Path, help="Convert an existing JSON export instead of fetching pages")
    parser.add_argument("--ids", type=str, help="Comma-separated list of numeric IDs to fetch (for testing)")
    parser.add_argument("--start", type=int, default=1, help="First numeric ID (default: 1)")
    parser.add_argument("--end", type=int, default=60000, help="Last numeric ID inclusive (default: 60000)")
    parser.add_argument("--delay", type=float, default=0.25, help="Delay in seconds between requests (default: 0.25)")
    parser.add_argument("--timeout", type=float, default=10.0, help="HTTP timeout per request (default: 10)")
    parser.add_argument("--retries", type=int, default=3, help="Retries on 429/5xx/network errors (default: 3)")
    parser.add_argument("--checkpoint", type=Path, help="JSONL checkpoint file for resuming scans")
    parser.add_argument("--use-slug", action="store_true", help="Store canonical URL slug instead of numeric ID")
    parser.add_argument("--save-every", type=int, default=100, help="Rewrite output JSON every N new entries")
    parser.add_argument("--max-forbidden", type=int, default=5, help="Stop after N consecutive HTTP 403 responses")
    args = parser.parse_args(argv)

    if args.from_json:
        raw_data = json.loads(args.from_json.read_text(encoding="utf-8"))
        if not isinstance(raw_data, list):
            print("Expected a JSON array in --from-json", file=sys.stderr)
            return 2
        converted = convert_export(raw_data)
        args.output.write_text(json.dumps(converted, separators=(",", ":")), encoding="utf-8")
        print(f"Wrote {len(converted)} entries to {args.output}")
        return 0

    if args.ids:
        target_ids = parse_id_list(args.ids)
    else:
        if args.start < 1 or args.end < args.start:
            print("Invalid --start/--end range", file=sys.stderr)
            return 2
        target_ids = list(range(args.start, args.end + 1))

    checkpoint_path = args.checkpoint or args.output.with_suffix(".checkpoint.jsonl")
    scanned, entries = load_checkpoint(checkpoint_path)
    pending = [numeric_id for numeric_id in target_ids if numeric_id not in scanned]
    print(f"Loaded {len(scanned)} scanned IDs ({len(entries)} mosques). {len(pending)} IDs remaining.")

    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT, "Accept": "text/html"})

    consecutive_forbidden = 0
    since_save = 0
    try:
        with checkpoint_path.open("a", encoding="utf-8") as ckpt:
            for index, numeric_id in enumerate(pending, start=1):
                status, html_text = fetch_id(session, numeric_id, args.timeout, args.retries)
                if status == "forbidden":
                    consecutive_forbidden += 1
                    print(f"[{numeric_id}] HTTP 403 ({consecutive_forbidden}/{args.max_forbidden})", file=sys.stderr)
                    if consecutive_forbidden >= args.max_forbidden:
                        print("Stopping cleanly after consecutive HTTP 403 responses.", file=sys.stderr)
                        break
                    time.sleep(max(args.delay, 1.0))
                    continue

                consecutive_forbidden = 0
                entry = parse_mosque_page(html_text, numeric_id, use_slug=args.use_slug) if status == "ok" and html_text else None
                ckpt.write(json.dumps({"id": numeric_id, "status": status, "entry": entry}) + "\n")
                ckpt.flush()

                if entry is not None:
                    entries[entry["mosque_id"]] = entry
                    since_save += 1
                    if since_save >= args.save_every:
                        write_directory(args.output, entries)
                        since_save = 0

                if index % 50 == 0 or index == len(pending):
                    print(f"Progress: {index}/{len(pending)} checked, {len(entries)} valid mosques")

                if args.delay > 0 and index < len(pending):
                    time.sleep(args.delay)
    finally:
        if entries:
            write_directory(args.output, entries)
            print(f"Saved {len(entries)} mosques to {args.output}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
