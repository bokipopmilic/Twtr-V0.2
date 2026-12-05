"""Dual-stack localhost HTTP server for the TVTR 3D Mind-Map visualizer."""

from __future__ import annotations

import argparse
from collections import Counter
import copy
from datetime import datetime, timezone
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import signal
import socket
import sys
import threading
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit


BASE_DIR = Path(__file__).resolve().parent.parent
VISUALIZER_DIR = BASE_DIR / "visualizer"
DATA_DIR = VISUALIZER_DIR / "data"
LOG_DIR = BASE_DIR / "logs"
SERVER_LOG_PATH = LOG_DIR / "server.log"
DELETED_URLS_PATH = LOG_DIR / "deleted_urls.json"

_LOG_LOCK = threading.Lock()
_MOVE_LOCK = threading.Lock()

_GALAXY_FILES: dict[str, tuple[str, str, str]] = {
    "tech": ("graph_tech.json", "graph_tech_fallback.js", "__TVTR_TECH_GALAXY_FALLBACK__"),
    "srbija": ("graph_srbija.json", "graph_srbija_fallback.js", "__TVTR_SRBIJA_GALAXY_FALLBACK__"),
    "zavere": ("graph_zavere.json", "graph_zavere_fallback.js", "__TVTR_ZAVERE_GALAXY_FALLBACK__"),
    "random": ("graph_random.json", "graph_random_fallback.js", "__TVTR_RANDOM_GALAXY_FALLBACK__"),
}

_DELETE_GALAXY_FILES: dict[str, tuple[str, str, str]] = {
    **_GALAXY_FILES,
    "default": ("graph.json", "graph_fallback.js", "__TVTR_GRAPH_FALLBACK__"),
    "x-bookmarks": ("graph.json", "graph_fallback.js", "__TVTR_GRAPH_FALLBACK__"),
}

_MAX_POST_BODY_BYTES = 65536


def _atomic_write_bytes(path: Path, data: bytes) -> None:
    """Atomically write bytes to target path via a same-directory temporary file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(f".{path.name}.tmp-{os.getpid()}-{threading.get_ident()}")
    try:
        with tmp_path.open("wb") as fh:
            fh.write(data)
            fh.flush()
        os.replace(tmp_path, path)
    finally:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass


def _recompute_graph_meta(graph: dict[str, Any]) -> None:
    """Recompute node/link counts and summary metadata for a galaxy graph."""
    nodes = graph.get("nodes") or []
    links = graph.get("links") or []
    node_counts = Counter(n.get("type") for n in nodes)
    link_counts = Counter(l.get("type") for l in links)
    item_count = node_counts["tweet"] + node_counts["bookmark"]

    meta = graph.setdefault("meta", {})
    prev_counts = meta.get("counts") or {}
    meta["node_count"] = len(nodes)
    meta["link_count"] = len(links)
    meta["counts"] = {
        "total_nodes": len(nodes),
        "items": item_count,
        "tweets": item_count,
        "topics": node_counts["topic"],
        "domains": node_counts["domain"],
        "total_links": len(links),
        "topic_links": link_counts["topic"],
        "same_event_links": link_counts["same-event"],
        "similarity_links": link_counts["similarity"],
        "events_detected": prev_counts.get("events_detected", 0),
    }


def _converge_graph_payload(graph: dict[str, Any]) -> tuple[bytes, str]:
    """Converge meta.graph_bytes/graph_mb to exact UTF-8 serialized JSON byte length."""
    _recompute_graph_meta(graph)
    meta = graph["meta"]
    meta.setdefault("graph_bytes", 0)
    meta.setdefault("graph_mb", 0.0)

    serialized = ""
    raw_out_bytes = b""
    prev_bytes = -1
    for _ in range(10):
        serialized = json.dumps(graph, ensure_ascii=False, indent=2)
        raw_out_bytes = serialized.encode("utf-8")
        graph_bytes = len(raw_out_bytes)
        if graph_bytes == prev_bytes:
            break
        prev_bytes = graph_bytes
        meta["graph_bytes"] = graph_bytes
        meta["graph_mb"] = round(graph_bytes / (1024 * 1024), 4)
    else:
        serialized = json.dumps(graph, ensure_ascii=False, indent=2)
        raw_out_bytes = serialized.encode("utf-8")

    if meta["graph_bytes"] != len(raw_out_bytes):
        raise RuntimeError(
            f"graph_bytes mismatch after convergence: meta={meta['graph_bytes']} actual={len(raw_out_bytes)}"
        )
    return raw_out_bytes, serialized


def _move_node_between_galaxies(
    node_id: str,
    source_galaxy: str,
    target_galaxy: str,
) -> tuple[int, dict[str, Any]]:
    """Move a tweet/bookmark node and its incident topology from source to target galaxy."""
    src_json_name, src_fb_name, src_fb_global = _GALAXY_FILES[source_galaxy]
    dst_json_name, dst_fb_name, dst_fb_global = _GALAXY_FILES[target_galaxy]

    src_json_path = DATA_DIR / src_json_name
    src_fb_path = DATA_DIR / src_fb_name
    dst_json_path = DATA_DIR / dst_json_name
    dst_fb_path = DATA_DIR / dst_fb_name

    with _MOVE_LOCK:
        try:
            src_graph = json.loads(src_json_path.read_text(encoding="utf-8"))
            dst_graph = json.loads(dst_json_path.read_text(encoding="utf-8"))
        except FileNotFoundError as exc:
            return 404, {"error": f"Galaxy file not found: {exc.filename}"}
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            return 500, {"error": f"Failed to load galaxy graph: {exc}"}

        src_orig_nodes: list[dict[str, Any]] = list(src_graph.get("nodes") or [])
        src_nodes_by_id = {n["id"]: n for n in src_orig_nodes if "id" in n}
        node = src_nodes_by_id.get(node_id)
        if node is None:
            return 404, {"error": f"Node '{node_id}' not found in '{source_galaxy}'"}

        if node.get("type") not in ("tweet", "bookmark"):
            return 400, {"error": "Only tweet or bookmark nodes can be moved"}

        dst_nodes: list[dict[str, Any]] = list(dst_graph.get("nodes") or [])
        if any(n.get("id") == node_id for n in dst_nodes):
            return 409, {"error": "Node already exists in target galaxy"}

        # Remove node from source and partition links.
        src_remaining_nodes = [n for n in src_orig_nodes if n.get("id") != node_id]
        src_remaining_ids = {n["id"] for n in src_remaining_nodes if "id" in n}

        incident_links: list[dict[str, Any]] = []
        src_kept_links: list[dict[str, Any]] = []
        for lnk in src_graph.get("links") or []:
            s_id = lnk.get("source")
            t_id = lnk.get("target")
            if s_id == node_id or t_id == node_id:
                incident_links.append(lnk)
            elif s_id in src_remaining_ids and t_id in src_remaining_ids:
                src_kept_links.append(lnk)

        src_link_degree: Counter[str] = Counter()
        for lnk in src_kept_links:
            src_link_degree[lnk["source"]] += 1
            src_link_degree[lnk["target"]] += 1

        src_pruned_nodes: list[dict[str, Any]] = []
        for n in src_remaining_nodes:
            nid = n["id"]
            if n.get("type") in ("topic", "domain"):
                deg = src_link_degree[nid]
                if deg == 0:
                    continue
                n["count"] = deg
            src_pruned_nodes.append(n)

        src_final_ids = {n["id"] for n in src_pruned_nodes}
        src_graph["nodes"] = src_pruned_nodes
        src_graph["links"] = [
            lnk
            for lnk in src_kept_links
            if lnk["source"] in src_final_ids and lnk["target"] in src_final_ids
        ]

        # Insert node and valid incident links/hubs into target galaxy.
        moved_node = copy.deepcopy(node)
        dst_nodes.append(moved_node)
        dst_nodes_by_id = {n["id"]: n for n in dst_nodes if "id" in n}
        dst_links: list[dict[str, Any]] = list(dst_graph.get("links") or [])

        for lnk in incident_links:
            s_id = lnk.get("source")
            t_id = lnk.get("target")
            other_id = t_id if s_id == node_id else s_id
            other_src_node = src_nodes_by_id.get(other_id)
            ltype = lnk.get("type")

            if ltype == "topic" and other_src_node and other_src_node.get("type") in ("topic", "domain"):
                if other_id not in dst_nodes_by_id:
                    copied_hub = copy.deepcopy(other_src_node)
                    copied_hub["count"] = 1
                    dst_nodes.append(copied_hub)
                    dst_nodes_by_id[other_id] = copied_hub
                else:
                    dst_nodes_by_id[other_id]["count"] = int(dst_nodes_by_id[other_id].get("count") or 0) + 1

                new_link = copy.deepcopy(lnk)
                new_link["source"] = node_id
                new_link["target"] = other_id
                new_link["type"] = "topic"
                dst_links.append(new_link)
            elif ltype in ("same-event", "similarity") and other_id in dst_nodes_by_id:
                new_link = copy.deepcopy(lnk)
                a, b = (node_id, other_id) if node_id < other_id else (other_id, node_id)
                new_link["source"] = a
                new_link["target"] = b
                dst_links.append(new_link)

        if moved_node.get("primary_topic_id") and moved_node["primary_topic_id"] not in dst_nodes_by_id:
            for lnk in dst_links:
                if lnk.get("type") == "topic" and lnk.get("source") == node_id:
                    tid = lnk.get("target")
                    if tid in dst_nodes_by_id and dst_nodes_by_id[tid].get("type") == "topic":
                        moved_node["primary_topic_id"] = tid
                        break

        deduped_dst_links: list[dict[str, Any]] = []
        seen_dst_keys: set[tuple[str, str, str]] = set()
        for lnk in dst_links:
            s_id = lnk.get("source")
            t_id = lnk.get("target")
            ltype = str(lnk.get("type") or "")
            if s_id not in dst_nodes_by_id or t_id not in dst_nodes_by_id:
                continue
            key = (s_id, t_id, ltype)
            if key in seen_dst_keys:
                continue
            seen_dst_keys.add(key)
            deduped_dst_links.append(lnk)

        dst_graph["nodes"] = dst_nodes
        dst_graph["links"] = deduped_dst_links

        # Converge metadata and serialize both graphs before touching disk.
        src_bytes, src_text = _converge_graph_payload(src_graph)
        dst_bytes, dst_text = _converge_graph_payload(dst_graph)

        src_fb_bytes = (f"window.{src_fb_global} = " + src_text + ";\n").encode("utf-8")
        dst_fb_bytes = (f"window.{dst_fb_global} = " + dst_text + ";\n").encode("utf-8")

        _atomic_write_bytes(src_json_path, src_bytes)
        _atomic_write_bytes(src_fb_path, src_fb_bytes)
        _atomic_write_bytes(dst_json_path, dst_bytes)
        _atomic_write_bytes(dst_fb_path, dst_fb_bytes)

        write_server_log(
            f"Moved node '{node_id}' from '{source_galaxy}' to '{target_galaxy}' "
            f"(src_items={src_graph['meta']['counts']['items']}, dst_items={dst_graph['meta']['counts']['items']})"
        )

        return 200, {
            "status": "ok",
            "moved_node_id": node_id,
            "source_galaxy": source_galaxy,
            "target_galaxy": target_galaxy,
            "source_meta": src_graph["meta"],
            "target_meta": dst_graph["meta"],
        }


def _normalize_deleted_url(raw_url: str) -> str:
    """Normalize an http/https URL consistently before recording in logs/deleted_urls.json."""
    u = str(raw_url or "").strip()
    if not u or any(ch.isspace() for ch in u):
        return ""
    try:
        parsed = urlsplit(u)
    except ValueError:
        return ""
    scheme = parsed.scheme.lower()
    if scheme not in ("http", "https") or not parsed.netloc or not parsed.hostname:
        return ""

    hostname = parsed.hostname.lower()
    if hostname.startswith("www."):
        hostname = hostname[4:]
    if hostname in ("twitter.com", "mobile.twitter.com"):
        hostname = "x.com"

    filtered_q = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=True)
        if not k.lower().startswith("utm_") and k.lower() != "fbclid"
    ]
    clean_query = urlencode(sorted(filtered_q), doseq=True)
    clean_path = parsed.path.rstrip("/")

    frag = parsed.fragment.strip()
    clean_frag = "" if (not frag or frag.lower().startswith(("utm_", "fbclid", ":~:text="))) else frag

    port = parsed.port
    if port and ((scheme == "http" and port == 80) or (scheme == "https" and port == 443)):
        netloc = hostname
    elif port:
        netloc = f"{hostname}:{port}"
    else:
        netloc = hostname

    return urlunsplit((scheme, netloc, clean_path, clean_query, clean_frag))


def _append_deleted_url(norm_url: str) -> None:
    """Persistently record a normalized deleted URL in logs/deleted_urls.json."""
    if not norm_url:
        return
    existing: list[str] = []
    if DELETED_URLS_PATH.is_file():
        try:
            loaded = json.loads(DELETED_URLS_PATH.read_text(encoding="utf-8"))
            if isinstance(loaded, list):
                existing = [str(x) for x in loaded if isinstance(x, str) and x.strip()]
            elif isinstance(loaded, dict) and isinstance(loaded.get("urls"), list):
                existing = [str(x) for x in loaded["urls"] if isinstance(x, str) and x.strip()]
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            existing = []
    if norm_url not in existing:
        existing.append(norm_url)
    serialized = (json.dumps(existing, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    _atomic_write_bytes(DELETED_URLS_PATH, serialized)


def _delete_node_from_galaxy(galaxy: str, node_id: str) -> tuple[int, dict[str, Any]]:
    """Permanently delete a node and its incident links from a galaxy graph."""
    json_name, fb_name, fb_global = _DELETE_GALAXY_FILES[galaxy]
    json_path = DATA_DIR / json_name
    fb_path = DATA_DIR / fb_name

    with _MOVE_LOCK:
        try:
            graph = json.loads(json_path.read_text(encoding="utf-8"))
        except FileNotFoundError as exc:
            return 404, {"error": f"Galaxy file not found: {exc.filename}"}
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            return 500, {"error": f"Failed to load galaxy graph: {exc}"}

        orig_nodes: list[dict[str, Any]] = list(graph.get("nodes") or [])
        target_node = next((n for n in orig_nodes if n.get("id") == node_id), None)
        if target_node is None:
            return 404, {"error": f"Node '{node_id}' not found in '{galaxy}'"}

        remaining_nodes = [n for n in orig_nodes if n.get("id") != node_id]
        remaining_ids = {n["id"] for n in remaining_nodes if "id" in n}

        kept_links: list[dict[str, Any]] = []
        for lnk in graph.get("links") or []:
            s_id = lnk.get("source")
            t_id = lnk.get("target")
            if s_id == node_id or t_id == node_id:
                continue
            if s_id in remaining_ids and t_id in remaining_ids:
                kept_links.append(lnk)

        link_degree: Counter[str] = Counter()
        for lnk in kept_links:
            link_degree[lnk["source"]] += 1
            link_degree[lnk["target"]] += 1

        pruned_nodes: list[dict[str, Any]] = []
        for n in remaining_nodes:
            nid = n["id"]
            if n.get("type") in ("topic", "domain"):
                deg = link_degree[nid]
                if deg == 0:
                    continue
                n["count"] = deg
            pruned_nodes.append(n)

        final_ids = {n["id"] for n in pruned_nodes}
        graph["nodes"] = pruned_nodes
        graph["links"] = [
            lnk for lnk in kept_links if lnk["source"] in final_ids and lnk["target"] in final_ids
        ]

        out_bytes, out_text = _converge_graph_payload(graph)
        fb_bytes = (f"window.{fb_global} = " + out_text + ";\n").encode("utf-8")

        _atomic_write_bytes(json_path, out_bytes)
        _atomic_write_bytes(fb_path, fb_bytes)

        norm_url = _normalize_deleted_url(target_node.get("url") or "")
        if norm_url:
            _append_deleted_url(norm_url)

        write_server_log(
            f"Deleted node '{node_id}' from '{galaxy}' "
            f"(items={graph['meta']['counts']['items']}, deleted_url={norm_url or '-'})"
        )

        return 200, {
            "status": "ok",
            "deleted_node_id": node_id,
            "galaxy": galaxy,
            "deleted_url": norm_url or None,
            "meta": graph["meta"],
        }


def write_server_log(message: str) -> None:
    """Append a timestamped UTF-8 log line to logs/server.log without failing on I/O."""
    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
        line = f"[{timestamp}] [pid:{os.getpid()}] {message}\n"
        with _LOG_LOCK:
            with SERVER_LOG_PATH.open("a", encoding="utf-8", errors="replace") as fh:
                fh.write(line)
                fh.flush()
    except Exception:
        # Never let logging failures or broken pipes crash the HTTP server.
        pass


class VisualizerHTTPRequestHandler(SimpleHTTPRequestHandler):
    """HTTP handler serving visualizer static assets and a /health endpoint."""

    extensions_map = {
        **SimpleHTTPRequestHandler.extensions_map,
        ".js": "application/javascript; charset=utf-8",
        ".mjs": "application/javascript; charset=utf-8",
        ".json": "application/json; charset=utf-8",
        ".css": "text/css; charset=utf-8",
        ".html": "text/html; charset=utf-8",
        ".htm": "text/html; charset=utf-8",
    }

    _NO_STORE_PATHS = frozenset(
        {
            "/",
            "/index.html",
            "/styles.css",
            "/app.js",
            "/data/graph.json",
            "/data/graph_fallback.js",
            "/data/graph_web_zavere.json",
            "/data/graph_tech.json",
            "/data/graph_tech_fallback.js",
            "/data/graph_srbija.json",
            "/data/graph_srbija_fallback.js",
            "/data/graph_zavere.json",
            "/data/graph_zavere_fallback.js",
            "/data/graph_random.json",
            "/data/graph_random_fallback.js",
        }
    )

    def _request_path(self) -> str:
        return self.path.split("?", 1)[0]

    def end_headers(self) -> None:
        if self._request_path() in self._NO_STORE_PATHS:
            self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def _send_json(self, status_code: int, payload: dict[str, Any], send_body: bool = True) -> None:
        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if send_body:
            self.wfile.write(body)

    def _handle_health(self, send_body: bool) -> None:
        payload = {
            "status": "ok",
            "port": self.server.server_port,
            "pid": os.getpid(),
        }
        self._send_json(200, payload, send_body=send_body)

    def do_GET(self) -> None:
        if self._request_path() == "/health":
            self._handle_health(send_body=True)
            return
        super().do_GET()

    def do_HEAD(self) -> None:
        if self._request_path() == "/health":
            self._handle_health(send_body=False)
            return
        super().do_HEAD()

    def _read_json_post_body(self) -> dict[str, Any] | None:
        raw_length = self.headers.get("Content-Length")
        if raw_length is None:
            self._send_json(400, {"error": "Missing Content-Length header"})
            return None
        try:
            content_length = int(raw_length.strip())
        except ValueError:
            self._send_json(400, {"error": "Invalid Content-Length header"})
            return None
        if content_length <= 0 or content_length > _MAX_POST_BODY_BYTES:
            self._send_json(400, {"error": "Content-Length out of allowed range (1..65536)"})
            return None

        raw_body = self.rfile.read(content_length)
        if len(raw_body) != content_length:
            self._send_json(400, {"error": "Incomplete request body"})
            return None

        try:
            payload = json.loads(raw_body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._send_json(400, {"error": "Invalid UTF-8 JSON body"})
            return None

        if not isinstance(payload, dict):
            self._send_json(400, {"error": "JSON body must be an object"})
            return None
        return payload

    def do_POST(self) -> None:
        req_path = self._request_path()
        if req_path not in ("/api/move-node", "/api/delete-node"):
            self._send_json(404, {"error": "Endpoint not found"})
            return

        payload = self._read_json_post_body()
        if payload is None:
            return

        if req_path == "/api/delete-node":
            galaxy = payload.get("galaxy")
            node_id = payload.get("nodeId") if payload.get("nodeId") is not None else payload.get("node_id")
            if not isinstance(galaxy, str) or galaxy not in _DELETE_GALAXY_FILES:
                self._send_json(400, {"error": "Invalid or missing galaxy"})
                return
            if not isinstance(node_id, str) or not node_id.strip():
                self._send_json(400, {"error": "Invalid or missing nodeId"})
                return
            status_code, response_payload = _delete_node_from_galaxy(
                galaxy=galaxy,
                node_id=node_id.strip(),
            )
            self._send_json(status_code, response_payload)
            return

        node_id = payload.get("nodeId") if payload.get("nodeId") is not None else payload.get("node_id")
        source_galaxy = (
            payload.get("sourceGalaxy")
            if payload.get("sourceGalaxy") is not None
            else payload.get("source_galaxy")
        )
        target_galaxy = (
            payload.get("targetGalaxy")
            if payload.get("targetGalaxy") is not None
            else payload.get("target_galaxy")
        )

        if not isinstance(node_id, str) or not node_id.strip():
            self._send_json(400, {"error": "Invalid or missing node_id"})
            return
        if (
            not isinstance(source_galaxy, str)
            or not isinstance(target_galaxy, str)
            or source_galaxy not in _GALAXY_FILES
            or target_galaxy not in _GALAXY_FILES
        ):
            self._send_json(400, {"error": "Invalid source_galaxy or target_galaxy"})
            return
        if source_galaxy == target_galaxy:
            self._send_json(400, {"error": "source_galaxy and target_galaxy must differ"})
            return

        status_code, response_payload = _move_node_between_galaxies(
            node_id=node_id.strip(),
            source_galaxy=source_galaxy,
            target_galaxy=target_galaxy,
        )
        self._send_json(status_code, response_payload)

    def log_message(self, format: str, *args: object) -> None:
        try:
            rendered = format % args if args else format
        except Exception:
            rendered = f"{format} {args!r}"
        client = self.client_address[0] if self.client_address else "-"
        write_server_log(f"{client} - {rendered}")


class _BaseVisualizerServer(ThreadingHTTPServer):
    """Shared threaded HTTP server base with address reuse and safe error logging."""

    allow_reuse_address = True
    daemon_threads = True

    def handle_error(self, request: object, client_address: object) -> None:
        exc_type, exc_val, _ = sys.exc_info()
        exc_name = exc_type.__name__ if exc_type else "Error"
        write_server_log(f"Unhandled request error from {client_address}: {exc_name}: {exc_val}")


class IPv4VisualizerServer(_BaseVisualizerServer):
    """IPv4 threaded HTTP server."""

    address_family = socket.AF_INET


class IPv6VisualizerServer(_BaseVisualizerServer):
    """IPv6 threaded HTTP server with IPV6_V6ONLY enabled."""

    address_family = socket.AF_INET6

    def server_bind(self) -> None:
        try:
            self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)
        except OSError:
            pass
        super().server_bind()


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Serve TVTR 3D Mind-Map visualizer.")
    parser.add_argument(
        "--port",
        type=int,
        default=8080,
        help="TCP port to bind on localhost (127.0.0.1 and ::1). Default: 8080.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    port = args.port

    if not VISUALIZER_DIR.is_dir():
        write_server_log(f"ERROR: Visualizer directory not found: {VISUALIZER_DIR}")
        try:
            sys.stderr.write(f"Visualizer directory not found: {VISUALIZER_DIR}\n")
        except OSError:
            pass
        return 1

    handler_cls = partial(VisualizerHTTPRequestHandler, directory=str(VISUALIZER_DIR))

    write_server_log("=" * 60)
    write_server_log(f"Starting TVTR visualizer server on port {port} (dir={VISUALIZER_DIR})")

    servers: list[tuple[str, ThreadingHTTPServer]] = []

    try:
        ipv4_server = IPv4VisualizerServer(("127.0.0.1", port), handler_cls)
        servers.append(("127.0.0.1", ipv4_server))
        write_server_log(f"Listening on http://127.0.0.1:{port}")
    except OSError as exc:
        write_server_log(f"WARNING: Could not bind IPv4 127.0.0.1:{port}: {exc}")

    try:
        ipv6_server = IPv6VisualizerServer(("::1", port), handler_cls)
        servers.append(("::1", ipv6_server))
        write_server_log(f"Listening on http://[::1]:{port}")
    except OSError as exc:
        write_server_log(f"INFO: IPv6 ::1:{port} bind skipped/unavailable: {exc}")

    if not servers:
        msg = f"FATAL: Failed to bind neither IPv4 (127.0.0.1:{port}) nor IPv6 (::1:{port})."
        write_server_log(msg)
        try:
            sys.stderr.write(msg + "\n")
        except OSError:
            pass
        return 1

    stop_event = threading.Event()

    def _request_stop(signum: int, _frame: object) -> None:
        write_server_log(f"Received signal {signum}; shutting down.")
        stop_event.set()

    for sig_name in ("SIGINT", "SIGTERM"):
        sig = getattr(signal, sig_name, None)
        if sig is not None:
            try:
                signal.signal(sig, _request_stop)
            except (ValueError, OSError):
                pass

    threads: list[threading.Thread] = []
    for label, srv in servers:
        thread = threading.Thread(
            target=srv.serve_forever,
            kwargs={"poll_interval": 0.5},
            name=f"http-{label}",
            daemon=True,
        )
        thread.start()
        threads.append(thread)

    try:
        while not stop_event.is_set():
            stop_event.wait(timeout=0.5)
    except KeyboardInterrupt:
        write_server_log("KeyboardInterrupt received; shutting down.")
        stop_event.set()
    finally:
        for label, srv in servers:
            try:
                srv.shutdown()
                srv.server_close()
                write_server_log(f"Closed listener on {label}:{port}")
            except Exception as exc:
                write_server_log(f"Error closing listener {label}:{port}: {exc}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
