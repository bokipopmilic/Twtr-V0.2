#!/usr/bin/env python3
"""
Trajna skripta za obradu X/Twitter bukmarka u lokalnom direktorijumu projekta:
- Ucitava pravila iskljucivo iz config/rules.json
- Cita sve *.json fajlove iz raw/, uklanja duplikate po tweet_url i sortira od najnovijeg ka najstarijem
- Prioritet razvrstavanja: 1) authors (cak i bez teksta), 2) keywords, 3) ostalo
- Osvezava sva 4 Markdown fajla u exports/
- Upisuje jedan red u logs/history.log sa datumom, ukupnim brojem, brojem novih objava i raspodelom
"""

from __future__ import annotations

import html
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent.parent
RAW_DIR = BASE_DIR / "raw"
EXPORTS_DIR = BASE_DIR / "exports"
CONFIG_FILE = BASE_DIR / "config" / "rules.json"
HISTORY_LOG = BASE_DIR / "logs" / "history.log"

CATEGORIES = ("srbija", "zavere", "tech")


def normalize_tweet_url(raw_url: str) -> str:
    u = (raw_url or "").strip()
    if not u:
        return ""
    u = re.sub(r"^https?://(?:www\.)?twitter\.com/", "https://x.com/", u, flags=re.IGNORECASE)
    u = u.split("?")[0].rstrip("/")
    return u


def format_readable_date(iso_str: str) -> str:
    s = (iso_str or "").strip()
    if not s:
        return "Nepoznat datum"
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        return dt.strftime("%Y-%m-%d %H:%M UTC")
    except ValueError:
        return s


def compile_keyword_pattern(kw: str) -> re.Pattern[str]:
    """
    Kratke skracenice (<= 4 znaka, npr. sns, bia, llm, api) traze celu rec (\b...\b),
    dok duzi koreni (>= 5 znakova, npr. izbor, skupstin, propagand) hvataju sve padeze (\b...).
    """
    clean = kw.strip()
    escaped = re.escape(clean)
    if len(clean) <= 4 and clean[-1].isalnum():
        return re.compile(rf"(?i)\b{escaped}\b")
    return re.compile(rf"(?i)\b{escaped}")


def load_rules(config_path: Path) -> dict[str, dict[str, Any]]:
    if not config_path.is_file():
        raise FileNotFoundError(f"Pravila nisu pronadjena: {config_path}")

    raw = json.loads(config_path.read_text(encoding="utf-8"))
    compiled: dict[str, dict[str, Any]] = {}
    q_section = raw.get("quarantine") or {}
    q_authors = {
        str(a).strip().lstrip("@").lower()
        for a in (q_section.get("authors") or [])
        if str(a).strip()
    }
    q_keywords = [
        str(k).strip().lower()
        for k in (q_section.get("keywords") or [])
        if str(k).strip()
    ]
    compiled["quarantine"] = {"authors": q_authors, "keywords": q_keywords}

    for cat in CATEGORIES:
        section = raw.get(cat) or {}
        authors = {
            str(a).strip().lstrip("@").lower()
            for a in (section.get("authors") or [])
            if str(a).strip()
        }
        patterns = [
            compile_keyword_pattern(str(k))
            for k in (section.get("keywords") or [])
            if str(k).strip()
        ]
        compiled[cat] = {"authors": authors, "patterns": patterns}
    return compiled


def classify_bookmark(item: dict[str, str], rules: dict[str, dict[str, Any]]) -> str:
    """Prioritet: 0) quarantine, 1) authors (cak i za prazne objave), 2) keywords, 3) ostalo."""
    handle = item["screen_name"].lower()
    text = item["text"]
    text_lower = text.lower()

    # 0. Karantin filter (pre svih ostalih kategorija)
    q_rules = rules.get("quarantine") or {}
    if handle in (q_rules.get("authors") or set()):
        return "karantin"
    if text_lower:
        for q_kw in q_rules.get("keywords") or []:
            if q_kw in text_lower:
                return "karantin"

    # 1. Prioritet: authors
    for cat in CATEGORIES:
        if handle in rules[cat]["authors"]:
            return cat

    # 2. Prioritet: keywords (bira kategoriju sa najvise pogodjenih kljucnih reci)
    if text:
        best_cat = ""
        best_score = 0
        for cat in CATEGORIES:
            score = sum(1 for pat in rules[cat]["patterns"] if pat.search(text))
            if score > best_score:
                best_score = score
                best_cat = cat
        if best_score > 0:
            return best_cat

    # 3. Ostalo
    return "ostalo"


def extract_records_from_json(data: Any) -> list[dict[str, Any]]:
    if isinstance(data, list):
        return [x for x in data if isinstance(x, dict)]
    if isinstance(data, dict):
        for key in ("bookmarks", "items", "tweets", "data"):
            if isinstance(data.get(key), list):
                return [x for x in data[key] if isinstance(x, dict)]
    return []


def load_and_deduplicate(raw_dir: Path) -> tuple[list[dict[str, str]], int]:
    merged: dict[str, dict[str, str]] = {}
    json_files = sorted(raw_dir.glob("*.json"))

    for jf in json_files:
        try:
            raw_data = json.loads(jf.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            print(f"[Upozorenje] Preskacem neispravan JSON {jf.name}: {exc}", file=sys.stderr)
            continue

        for row in extract_records_from_json(raw_data):
            url = normalize_tweet_url(str(row.get("tweet_url") or row.get("url") or ""))
            if not url:
                continue

            screen_name = str(row.get("screen_name") or row.get("username") or "").strip().lstrip("@")
            name = str(row.get("name") or row.get("author_name") or "").strip() or screen_name
            ft = html.unescape(str(row.get("full_text") or row.get("text") or "")).strip()
            nt = html.unescape(str(row.get("note_tweet_text") or "")).strip()
            best_text = nt if len(nt) > len(ft) else ft
            tweeted_at = str(row.get("tweeted_at") or row.get("created_at") or "").strip()

            entry = {
                "tweet_url": url,
                "screen_name": screen_name,
                "name": name,
                "text": best_text,
                "tweeted_at": tweeted_at,
            }

            if url not in merged:
                merged[url] = entry
            else:
                cur = merged[url]
                if len(entry["text"]) > len(cur["text"]):
                    cur["text"] = entry["text"]
                for field in ("screen_name", "name", "tweeted_at"):
                    if not cur[field] and entry[field]:
                        cur[field] = entry[field]

    items = list(merged.values())
    items.sort(key=lambda x: (x["tweeted_at"], x["tweet_url"]), reverse=True)
    return items, len(json_files)


def write_markdown(path: Path, title: str, items: list[dict[str, str]]) -> None:
    lines: list[str] = [
        f"# {title}",
        "",
        f"Ukupno objava: **{len(items)}**",
        "",
        "---",
        "",
    ]

    for idx, item in enumerate(items, 1):
        author = (
            f"{item['name']} (@{item['screen_name']})"
            if item["name"] and item["name"] != item["screen_name"]
            else f"@{item['screen_name']}"
        )
        readable_dt = format_readable_date(item["tweeted_at"])
        body = item["text"].strip() if item["text"].strip() else "*(Prazna objava / samo medij)*"

        lines.append(f"## {idx}. {author}")
        lines.append(f"- **Datum:** {readable_dt}")
        lines.append(f"- **Link:** {item['tweet_url']}")
        lines.append("")
        lines.append(body)
        lines.append("")
        lines.append("---")
        lines.append("")

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")


def get_previous_total(log_path: Path) -> int:
    if not log_path.is_file():
        return 0
    lines = [ln.strip() for ln in log_path.read_text(encoding="utf-8", errors="replace").splitlines() if ln.strip()]
    for ln in reversed(lines):
        m = re.search(r"\bukupno=(\d+)\b", ln)
        if m:
            return int(m.group(1))
    return 0


def append_history_log(log_path: Path, total: int, new_count: int, counts: dict[str, int]) -> str:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    sign = "+" if new_count >= 0 else ""
    line = (
        f"[{ts}] ukupno={total} | novo={sign}{new_count} | "
        f"srbija={counts['srbija']} | zavere={counts['zavere']} | "
        f"tech={counts['tech']} | ostalo={counts['ostalo']} | karantin={counts['karantin']}"
    )
    with log_path.open("a", encoding="utf-8", newline="\n") as f:
        f.write(line + "\n")
    return line


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    if not RAW_DIR.is_dir():
        print(f"[Greska] Folder raw ne postoji: {RAW_DIR}", file=sys.stderr)
        return 1

    rules = load_rules(CONFIG_FILE)
    all_items, raw_files_count = load_and_deduplicate(RAW_DIR)

    buckets: dict[str, list[dict[str, str]]] = {
        "srbija": [],
        "zavere": [],
        "tech": [],
        "ostalo": [],
        "karantin": [],
    }
    for item in all_items:
        cat = classify_bookmark(item, rules)
        buckets[cat].append(item)

    outputs = [
        ("srbija", EXPORTS_DIR / "X_BOOKMARKS_SRBIJA.md", "X Bookmarks — Srbija"),
        ("zavere", EXPORTS_DIR / "X_BOOKMARKS_ZAVERE.md", "X Bookmarks — Zavere i Geopolitika"),
        ("tech", EXPORTS_DIR / "X_BOOKMARKS_TECH.md", "X Bookmarks — Tech & AI"),
        ("ostalo", EXPORTS_DIR / "X_BOOKMARKS_OSTALO.md", "X Bookmarks — Ostalo (Mimovi, Gifovi, Kratke/Prazne objave)"),
        ("karantin", EXPORTS_DIR / "X_BOOKMARKS_KARANTIN.md", "X Bookmarks — Karantin (Isključeno iz Gemini svezaka)"),
    ]
    for key, out_path, title in outputs:
        write_markdown(out_path, title, buckets[key])

    counts = {k: len(v) for k, v in buckets.items()}
    total = len(all_items)
    prev_total = get_previous_total(HISTORY_LOG)
    new_count = total - prev_total
    log_line = append_history_log(HISTORY_LOG, total, new_count, counts)

    summary = {
        "total": total,
        "new_count": new_count,
        "raw_files": raw_files_count,
        "srbija": counts["srbija"],
        "zavere": counts["zavere"],
        "tech": counts["tech"],
        "ostalo": counts["ostalo"],
        "karantin": counts["karantin"],
        "log_line": log_line,
    }
    print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
