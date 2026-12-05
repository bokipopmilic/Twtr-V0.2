#!/usr/bin/env python3
"""Build an anonymized, deterministic public demo dataset for the TVTR visualizer.

Reads source graph JSON files from --source-dir (read-only), filters out any
personal, private, account, tracking, or audit-flagged items, samples up to
--target-count clean items per galaxy using --seed, reconstructs valid topic
and domain hubs and deduplicated links, converges meta.graph_bytes, and writes
graph*.json + *_fallback.js into --output-dir.
"""

from __future__ import annotations

import argparse
from collections import Counter
import copy
from datetime import datetime, timezone
import json
from pathlib import Path
import random
import re
import sys
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit


DEFAULT_OUTPUT_DIR = Path(__file__).resolve().parent.parent / "visualizer" / "data"

GALAXY_SPECS: list[dict[str, str]] = [
    {
        "id": "tech",
        "title": "Tech & AI",
        "theme": "tech",
        "json": "graph_tech.json",
        "fallback_js": "graph_tech_fallback.js",
        "fallback_global": "__TVTR_TECH_GALAXY_FALLBACK__",
    },
    {
        "id": "zavere",
        "title": "Zavere & Nauka",
        "theme": "zavere",
        "json": "graph_zavere.json",
        "fallback_js": "graph_zavere_fallback.js",
        "fallback_global": "__TVTR_ZAVERE_GALAXY_FALLBACK__",
    },
    {
        "id": "srbija",
        "title": "Srbija & Politika",
        "theme": "srbija",
        "json": "graph_srbija.json",
        "fallback_js": "graph_srbija_fallback.js",
        "fallback_global": "__TVTR_SRBIJA_GALAXY_FALLBACK__",
    },
    {
        "id": "random",
        "title": "Random & Zanimljivosti",
        "theme": "random",
        "json": "graph_random.json",
        "fallback_js": "graph_random_fallback.js",
        "fallback_global": "__TVTR_RANDOM_GALAXY_FALLBACK__",
    },
]

DEFAULT_GRAPH_SPEC: dict[str, str] = {
    "id": "all",
    "title": "Demo Sample — All Galaxies",
    "theme": "tech",
    "json": "graph.json",
    "fallback_js": "graph_fallback.js",
    "fallback_global": "__TVTR_GRAPH_FALLBACK__",
}

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")

GENERIC_PRIVATE_PATTERNS: tuple[re.Pattern[str], ...] = tuple(
    re.compile(pat, re.IGNORECASE)
    for pat in (
        r"mail\.google",
        r"accounts\.google\.",
        r"myaccount\.google\.",
        r"drive\.google\.com/drive/u/",
        r"console\.cloud\.google",
        r"paypal",
        r"facebook\.com/(?:profile|photo)",
        r"instagram\.com/",
        r"pexels\.com/@",
        r"email=",
        r"contactid=",
        r"inf_contact_key=",
        r"fbclid=",
        r"utm_",
        r"file://",
        r"chrome://",
        r"c:(?:\\\\|\\|/)users(?:\\\\|\\|/)",
        r"/users/",
        r"familylink\.google",
        r"claude\.ai/chat",
        r"gemini\.google\.com/app",
        r"cqcode=",
        r"api-keys\?",
        r"etherscan\.io/address",
        r"\bdesktop-[a-z0-9]{5,}\b",
        r"\blaptop-[a-z0-9]{5,}\b",
    )
)

URL_EXTRACT_RE = re.compile(r"https?://[^\s\"'<>|)\]]+")
STATUS_ID_RE = re.compile(r"/status/(\d+)")

TRACKING_QUERY_PREFIXES = ("utm_",)
TRACKING_QUERY_EXACT = {"fbclid"}


def _iter_strings(value: Any) -> list[str]:
    """Recursively collect all string values from nested dicts and lists."""
    collected: list[str] = []
    if isinstance(value, str):
        collected.append(value)
    elif isinstance(value, list):
        for elem in value:
            collected.extend(_iter_strings(elem))
    elif isinstance(value, dict):
        for val in value.values():
            collected.extend(_iter_strings(val))
    return collected


def _normalize_host_and_path(raw_url: str) -> tuple[str, str, str]:
    """Return (normalized_full_url, host_no_www, path_no_trailing_slash)."""
    cleaned = str(raw_url or "").strip().rstrip(".,;:!?\"')\\]")
    if not cleaned:
        return "", "", ""
    try:
        parsed = urlsplit(cleaned)
    except ValueError:
        return cleaned.lower(), "", ""
    scheme = parsed.scheme.lower()
    if scheme not in ("http", "https") or not parsed.netloc:
        return cleaned.lower(), "", ""
    host = (parsed.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    if host in ("twitter.com", "mobile.twitter.com"):
        host = "x.com"
    path = parsed.path.rstrip("/")
    norm_full = urlunsplit((scheme, host, path, parsed.query, "")).lower()
    return norm_full, host, path.lower()


def _parse_audit_file(audit_path: Path | None) -> dict[str, set[Any]]:
    """Extract flagged URLs, Twitter status IDs, and normalized host/path tokens."""
    result: dict[str, set[Any]] = {
        "urls": set(),
        "status_ids": set(),
        "host_paths": set(),
        "exact_hosts": set(),
    }
    if audit_path is None:
        return result
    if not audit_path.is_file():
        raise FileNotFoundError(f"Audit file not found: {audit_path}")

    text = audit_path.read_text(encoding="utf-8", errors="replace")
    for line in text.splitlines():
        for raw_url in URL_EXTRACT_RE.findall(line):
            norm_full, host, path = _normalize_host_and_path(raw_url)
            if norm_full:
                result["urls"].add(norm_full)
            if host and path:
                result["host_paths"].add((host, path))
            elif host:
                result["exact_hosts"].add(host)
        for sid in STATUS_ID_RE.findall(line):
            result["status_ids"].add(sid)
    return result


def _url_matches_audit(raw_url: str, audit: dict[str, set[Any]]) -> bool:
    """Return True if a URL matches any audit URL, status ID, or host/path token."""
    if not raw_url:
        return False
    norm_full, host, path = _normalize_host_and_path(raw_url)
    if norm_full and norm_full in audit["urls"]:
        return True
    if host:
        if host in audit["exact_hosts"]:
            return True
        for flagged_host, flagged_path in audit["host_paths"]:
            if host == flagged_host and (path == flagged_path or path.startswith(flagged_path + "/")):
                return True
    for sid in STATUS_ID_RE.findall(raw_url):
        if sid in audit["status_ids"]:
            return True
    return False


def _text_has_pii(text: str, extra_blocklist: list[str]) -> bool:
    """Return True if text matches email regex, generic private patterns, or blocklist."""
    if not text:
        return False
    if EMAIL_RE.search(text):
        return True
    for pat in GENERIC_PRIVATE_PATTERNS:
        if pat.search(text):
            return True
    low = text.lower()
    for term in extra_blocklist:
        if term in low:
            return True
    return False


def _node_is_clean(
    node: dict[str, Any],
    audit: dict[str, set[Any]],
    extra_blocklist: list[str],
) -> bool:
    """Return True iff the node passes all PII, blocklist, generic, and audit checks."""
    status_id = str(node.get("status_id") or "").strip()
    if status_id and status_id in audit["status_ids"]:
        return False

    node_id = str(node.get("id") or "")
    for sid in STATUS_ID_RE.findall(node_id):
        if sid in audit["status_ids"]:
            return False

    for text in _iter_strings(node):
        if _text_has_pii(text, extra_blocklist):
            return False
        for raw_url in URL_EXTRACT_RE.findall(text):
            if _url_matches_audit(raw_url, audit):
                return False

    for field in ("url", "avatar"):
        val = node.get(field)
        if isinstance(val, str) and _url_matches_audit(val, audit):
            return False

    for list_field in ("external_urls", "media"):
        vals = node.get(list_field)
        if isinstance(vals, list):
            for entry in vals:
                if isinstance(entry, str) and _url_matches_audit(entry, audit):
                    return False

    return True


def _link_is_clean(
    link: dict[str, Any],
    audit: dict[str, set[Any]],
    extra_blocklist: list[str],
) -> bool:
    """Return True iff link metadata has no PII, blocklist, or audit matches."""
    for text in _iter_strings(link):
        if _text_has_pii(text, extra_blocklist):
            return False
        for raw_url in URL_EXTRACT_RE.findall(text):
            if _url_matches_audit(raw_url, audit):
                return False
    return True


def _strip_tracking_params(raw_url: str) -> str:
    """Strip utm_* and fbclid query parameters from an HTTP(S) URL."""
    u = str(raw_url or "").strip()
    if not u:
        return u
    try:
        parsed = urlsplit(u)
    except ValueError:
        return u
    if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
        return u
    if not parsed.query:
        return u
    kept_q = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=True)
        if not k.lower().startswith(TRACKING_QUERY_PREFIXES)
        and k.lower() not in TRACKING_QUERY_EXACT
    ]
    if len(kept_q) == len(parse_qsl(parsed.query, keep_blank_values=True)):
        return u
    return urlunsplit((parsed.scheme, parsed.netloc, parsed.path, urlencode(kept_q, doseq=True), parsed.fragment))


def _sanitize_item_node(
    node: dict[str, Any],
    audit: dict[str, set[Any]],
    extra_blocklist: list[str],
) -> dict[str, Any]:
    """Deep-copy and sanitize URLs, avatar, and media on a surviving item node."""
    clean = copy.deepcopy(node)
    if isinstance(clean.get("url"), str):
        clean["url"] = _strip_tracking_params(clean["url"])

    if isinstance(clean.get("external_urls"), list):
        clean["external_urls"] = [
            _strip_tracking_params(u) if isinstance(u, str) else u
            for u in clean["external_urls"]
        ]

    avatar = clean.get("avatar")
    if isinstance(avatar, str) and avatar:
        if _text_has_pii(avatar, extra_blocklist) or _url_matches_audit(avatar, audit):
            clean["avatar"] = ""

    media = clean.get("media")
    if isinstance(media, list):
        clean_media = [
            m
            for m in media
            if isinstance(m, str)
            and not _text_has_pii(m, extra_blocklist)
            and not _url_matches_audit(m, audit)
        ]
        clean["media"] = clean_media
        if "has_media" in clean:
            clean["has_media"] = bool(clean_media)

    return clean


def _reconstruct_graph(
    sampled_items: list[dict[str, Any]],
    candidate_hubs_by_id: dict[str, dict[str, Any]],
    candidate_links: list[dict[str, Any]],
    galaxy_id: str,
    galaxy_title: str,
    theme: str,
    audit: dict[str, set[Any]],
    extra_blocklist: list[str],
) -> dict[str, Any]:
    """Reconstruct valid hubs, deduplicated links, and metadata for sampled items."""
    items_by_id: dict[str, dict[str, Any]] = {}
    for item in sampled_items:
        nid = str(item.get("id") or "")
        if nid and nid not in items_by_id:
            items_by_id[nid] = _sanitize_item_node(item, audit, extra_blocklist)

    item_ids = set(items_by_id.keys())

    # First pass: determine which candidate topic/domain hubs qualify.
    topic_hub_items: dict[str, set[str]] = {}
    domain_hub_items: dict[str, set[str]] = {}
    prelim_links: list[dict[str, Any]] = []
    seen_prelim: set[tuple[str, str, str]] = set()

    for lnk in candidate_links:
        if not _link_is_clean(lnk, audit, extra_blocklist):
            continue
        s_id = str(lnk.get("source") or "")
        t_id = str(lnk.get("target") or "")
        ltype = str(lnk.get("type") or "")
        if not s_id or not t_id or s_id == t_id:
            continue

        if ltype == "topic":
            # Orient as item -> hub when possible.
            if s_id in item_ids and t_id in candidate_hubs_by_id:
                item_id, hub_id = s_id, t_id
            elif t_id in item_ids and s_id in candidate_hubs_by_id:
                item_id, hub_id = t_id, s_id
            else:
                continue

            hub_node = candidate_hubs_by_id[hub_id]
            hub_type = hub_node.get("type")
            if hub_type == "topic":
                topic_hub_items.setdefault(hub_id, set()).add(item_id)
            elif hub_type == "domain":
                domain_hub_items.setdefault(hub_id, set()).add(item_id)
            else:
                continue

            key = (item_id, hub_id, "topic")
            if key in seen_prelim:
                continue
            seen_prelim.add(key)
            new_lnk = copy.deepcopy(lnk)
            new_lnk["source"] = item_id
            new_lnk["target"] = hub_id
            prelim_links.append(new_lnk)

        elif ltype in ("same-event", "similarity"):
            if s_id not in item_ids or t_id not in item_ids:
                continue
            a, b = (s_id, t_id) if s_id < t_id else (t_id, s_id)
            key = (a, b, ltype)
            if key in seen_prelim:
                continue
            seen_prelim.add(key)
            new_lnk = copy.deepcopy(lnk)
            new_lnk["source"] = a
            new_lnk["target"] = b
            prelim_links.append(new_lnk)

    surviving_topic_ids = {hid for hid, linked in topic_hub_items.items() if len(linked) >= 1}
    surviving_domain_ids = {hid for hid, linked in domain_hub_items.items() if len(linked) >= 2}
    surviving_hub_ids = surviving_topic_ids | surviving_domain_ids
    surviving_node_ids = item_ids | surviving_hub_ids

    # Filter links to surviving nodes and verify zero dangling / zero self-loops.
    final_links: list[dict[str, Any]] = []
    seen_final: set[tuple[str, str, str]] = set()
    hub_degree: Counter[str] = Counter()
    item_first_topic: dict[str, str] = {}

    for lnk in prelim_links:
        s_id = lnk["source"]
        t_id = lnk["target"]
        ltype = lnk["type"]
        if s_id == t_id or s_id not in surviving_node_ids or t_id not in surviving_node_ids:
            continue
        key = (s_id, t_id, ltype)
        if key in seen_final:
            continue
        seen_final.add(key)
        final_links.append(lnk)
        if ltype == "topic":
            hub_degree[t_id] += 1
            if t_id in surviving_topic_ids and s_id not in item_first_topic:
                item_first_topic[s_id] = t_id

    # Update item primary_topic_id if its target hub was dropped.
    final_nodes: list[dict[str, Any]] = []
    for iid in sorted(items_by_id.keys()):
        node = items_by_id[iid]
        ptid = node.get("primary_topic_id")
        if ptid and ptid not in surviving_topic_ids:
            fallback_tid = item_first_topic.get(iid)
            if fallback_tid:
                node["primary_topic_id"] = fallback_tid
            else:
                node["primary_topic_id"] = ""
        final_nodes.append(node)

    for hid in sorted(surviving_hub_ids):
        hub = copy.deepcopy(candidate_hubs_by_id[hid])
        hub["count"] = int(hub_degree[hid])
        final_nodes.append(hub)

    # Recompute meta counts.
    node_counts = Counter(n.get("type") for n in final_nodes)
    link_counts = Counter(l.get("type") for l in final_links)
    item_count = node_counts["tweet"] + node_counts["bookmark"]

    unique_events: set[str] = set()
    for lnk in final_links:
        if lnk.get("type") == "same-event":
            ev_list = lnk.get("events")
            if isinstance(ev_list, list) and ev_list:
                for ev in ev_list:
                    if ev:
                        unique_events.add(str(ev))
            elif lnk.get("label"):
                unique_events.add(str(lnk["label"]))

    # Final defensive verification on topology invariants.
    final_id_set = {n["id"] for n in final_nodes}
    for lnk in final_links:
        if lnk["source"] not in final_id_set or lnk["target"] not in final_id_set:
            raise RuntimeError(f"Dangling link detected in {galaxy_id}: {lnk}")
        if lnk["source"] == lnk["target"]:
            raise RuntimeError(f"Self-loop detected in {galaxy_id}: {lnk}")

    return {
        "meta": {
            "galaxy_id": galaxy_id,
            "galaxy_title": galaxy_title,
            "theme": theme,
            "source_found": True,
            "source_files": ["demo-sample"],
            "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "graph_bytes": 0,
            "graph_mb": 0.0,
            "node_count": len(final_nodes),
            "link_count": len(final_links),
            "counts": {
                "total_nodes": len(final_nodes),
                "items": item_count,
                "tweets": item_count,
                "topics": node_counts["topic"],
                "domains": node_counts["domain"],
                "total_links": len(final_links),
                "topic_links": link_counts["topic"],
                "same_event_links": link_counts["same-event"],
                "similarity_links": link_counts["similarity"],
                "events_detected": len(unique_events),
            },
        },
        "nodes": final_nodes,
        "links": final_links,
    }


def _write_converged_graph(
    graph: dict[str, Any],
    json_path: Path,
    fallback_path: Path,
    fallback_global: str,
) -> tuple[int, str]:
    """Converge meta.graph_bytes/graph_mb and write JSON + JS fallback files."""
    json_path.parent.mkdir(parents=True, exist_ok=True)
    serialized = ""
    raw_bytes = b""
    prev_bytes = -1
    for _ in range(10):
        serialized = json.dumps(graph, ensure_ascii=False, indent=2)
        raw_bytes = serialized.encode("utf-8")
        graph_bytes = len(raw_bytes)
        if graph_bytes == prev_bytes:
            break
        prev_bytes = graph_bytes
        graph["meta"]["graph_bytes"] = graph_bytes
        graph["meta"]["graph_mb"] = round(graph_bytes / (1024 * 1024), 4)
    else:
        serialized = json.dumps(graph, ensure_ascii=False, indent=2)
        raw_bytes = serialized.encode("utf-8")

    if graph["meta"]["graph_bytes"] != len(raw_bytes):
        raise RuntimeError(
            f"graph_bytes mismatch for {json_path.name}: "
            f"meta={graph['meta']['graph_bytes']} actual={len(raw_bytes)}"
        )

    json_path.write_bytes(raw_bytes)
    fallback_path.write_text(
        f"window.{fallback_global} = " + serialized + ";\n",
        encoding="utf-8",
    )
    return len(raw_bytes), serialized


def build_demo_dataset(
    source_dir: Path,
    output_dir: Path,
    audit_file: Path | None,
    extra_blocklist: list[str],
    target_count: int,
    seed: int,
) -> dict[str, dict[str, Any]]:
    """Build all 4 demo galaxy graphs plus the default combined graph.json."""
    if not source_dir.is_dir():
        raise FileNotFoundError(f"Source directory does not exist: {source_dir}")
    if target_count < 1:
        raise ValueError("--target-count must be >= 1")

    audit = _parse_audit_file(audit_file)
    rng = random.Random(seed)

    per_galaxy_sampled_items: dict[str, list[dict[str, Any]]] = {}
    all_candidate_hubs: dict[str, dict[str, Any]] = {}
    all_candidate_links: list[dict[str, Any]] = []
    summaries: dict[str, dict[str, Any]] = {}

    for spec in GALAXY_SPECS:
        gid = spec["id"]
        src_path = source_dir / spec["json"]
        if not src_path.is_file():
            raise FileNotFoundError(f"Missing source galaxy file: {src_path}")

        src_graph = json.loads(src_path.read_text(encoding="utf-8"))
        raw_nodes = src_graph.get("nodes") or []
        raw_links = src_graph.get("links") or []

        clean_items: list[dict[str, Any]] = []
        galaxy_hubs: dict[str, dict[str, Any]] = {}
        for node in raw_nodes:
            ntype = node.get("type")
            nid = str(node.get("id") or "")
            if not nid:
                continue
            if ntype in ("tweet", "bookmark"):
                if _node_is_clean(node, audit, extra_blocklist):
                    clean_items.append(node)
            elif ntype in ("topic", "domain"):
                if _node_is_clean(node, audit, extra_blocklist):
                    galaxy_hubs[nid] = node
                    all_candidate_hubs.setdefault(nid, node)

        clean_items.sort(key=lambda n: str(n.get("id") or ""))
        if len(clean_items) > target_count:
            sampled = rng.sample(clean_items, target_count)
        else:
            sampled = list(clean_items)

        per_galaxy_sampled_items[gid] = sampled
        all_candidate_links.extend(raw_links)

        reconstructed = _reconstruct_graph(
            sampled_items=sampled,
            candidate_hubs_by_id=galaxy_hubs,
            candidate_links=raw_links,
            galaxy_id=gid,
            galaxy_title=spec["title"],
            theme=spec["theme"],
            audit=audit,
            extra_blocklist=extra_blocklist,
        )
        graph_bytes, _ = _write_converged_graph(
            reconstructed,
            output_dir / spec["json"],
            output_dir / spec["fallback_js"],
            spec["fallback_global"],
        )
        summaries[gid] = {
            "clean_available": len(clean_items),
            "meta": reconstructed["meta"],
            "graph_bytes": graph_bytes,
        }

    # Build combined default graph.json (~175-200 items across the 4 galaxies).
    combined_target = min(200, max(target_count, 180)) if target_count >= 150 else target_count
    shuffled_buckets: dict[str, list[dict[str, Any]]] = {}
    for spec in GALAXY_SPECS:
        gid = spec["id"]
        bucket = list(per_galaxy_sampled_items[gid])
        rng.shuffle(bucket)
        shuffled_buckets[gid] = bucket

    combined_items: list[dict[str, Any]] = []
    seen_combined_ids: set[str] = set()
    indices = {spec["id"]: 0 for spec in GALAXY_SPECS}
    made_progress = True
    while len(combined_items) < combined_target and made_progress:
        made_progress = False
        for spec in GALAXY_SPECS:
            gid = spec["id"]
            bucket = shuffled_buckets[gid]
            while indices[gid] < len(bucket):
                cand = bucket[indices[gid]]
                indices[gid] += 1
                cid = str(cand.get("id") or "")
                if cid and cid not in seen_combined_ids:
                    seen_combined_ids.add(cid)
                    combined_items.append(cand)
                    made_progress = True
                    break
            if len(combined_items) >= combined_target:
                break

    # Also include any clean links from source graph.json if present.
    src_default_path = source_dir / DEFAULT_GRAPH_SPEC["json"]
    if src_default_path.is_file():
        src_default = json.loads(src_default_path.read_text(encoding="utf-8"))
        for node in src_default.get("nodes") or []:
            nid = str(node.get("id") or "")
            if nid and node.get("type") in ("topic", "domain") and _node_is_clean(node, audit, extra_blocklist):
                all_candidate_hubs.setdefault(nid, node)
        all_candidate_links.extend(src_default.get("links") or [])

    default_graph = _reconstruct_graph(
        sampled_items=combined_items,
        candidate_hubs_by_id=all_candidate_hubs,
        candidate_links=all_candidate_links,
        galaxy_id=DEFAULT_GRAPH_SPEC["id"],
        galaxy_title=DEFAULT_GRAPH_SPEC["title"],
        theme=DEFAULT_GRAPH_SPEC["theme"],
        audit=audit,
        extra_blocklist=extra_blocklist,
    )
    default_bytes, _ = _write_converged_graph(
        default_graph,
        output_dir / DEFAULT_GRAPH_SPEC["json"],
        output_dir / DEFAULT_GRAPH_SPEC["fallback_js"],
        DEFAULT_GRAPH_SPEC["fallback_global"],
    )
    summaries["default"] = {
        "clean_available": len(combined_items),
        "meta": default_graph["meta"],
        "graph_bytes": default_bytes,
    }

    return summaries


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Build anonymized public demo sample datasets for TVTR visualizer."
    )
    parser.add_argument(
        "--source-dir",
        default="",
        help="Path to source visualizer/data directory containing graph_*.json",
    )
    parser.add_argument(
        "--output-dir",
        default=str(DEFAULT_OUTPUT_DIR),
        help="Destination visualizer/data directory for generated sample files",
    )
    parser.add_argument(
        "--audit-file",
        default="",
        help="Optional path to privacy_audit.txt to exclude flagged URLs/status IDs",
    )
    parser.add_argument(
        "--extra-blocklist",
        default="",
        help="Optional comma-separated terms to exclude case-insensitively",
    )
    parser.add_argument(
        "--target-count",
        type=int,
        default=175,
        help="Target maximum number of items per galaxy (default: 175)",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=42,
        help="Deterministic random seed for sampling (default: 42)",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    args = parse_args(argv)
    if not str(args.source_dir).strip():
        print("Error: --source-dir is required.", file=sys.stderr)
        return 2

    source_dir = Path(args.source_dir).resolve()
    output_dir = Path(args.output_dir).resolve()
    audit_file = Path(args.audit_file).resolve() if str(args.audit_file).strip() else None
    extra_blocklist = [
        term.strip().lower()
        for term in str(args.extra_blocklist or "").split(",")
        if term.strip()
    ]

    summaries = build_demo_dataset(
        source_dir=source_dir,
        output_dir=output_dir,
        audit_file=audit_file,
        extra_blocklist=extra_blocklist,
        target_count=args.target_count,
        seed=args.seed,
    )

    for key in ("tech", "zavere", "srbija", "random", "default"):
        info = summaries[key]
        counts = info["meta"]["counts"]
        print(
            f"[{key}] nodes={counts['total_nodes']} items={counts['items']} "
            f"(tweets+bookmarks, clean_avail={info['clean_available']}) "
            f"topics={counts['topics']} domains={counts['domains']} "
            f"links={counts['total_links']} (topic={counts['topic_links']}, "
            f"same_event={counts['same_event_links']}, sim={counts['similarity_links']}, "
            f"events={counts['events_detected']}) graph_bytes={info['graph_bytes']}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
