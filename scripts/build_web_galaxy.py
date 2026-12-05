#!/usr/bin/env python3
"""
Izgradnja 3D grafa znanja (Druga galaksija: Web & Nauka) iz lokalnih Markdown bukmark fajlova.
- Otkriva MASTER_02_TEORIJE_ZAVERA_I_KULTURA.md ili druge MASTER_*.md fajlove u BASE_DIR, sources/, raw/, docs/
  (ili eksplicitni --input <putanja>), iskljucivo u okviru projekta.
- Tretira sav Markdown tekst (naslove, beleske, URL-ove) iskljucivo kao sirove stringove.
- Parsira foldere i linkove ([Naslov](URL) (datum) i varijante), validira http/https protokol,
  deduplikuje po normalizovanom URL-u i izvlaci YouTube thumbnail slike.
- Generise visualizer/data/graph_web_zavere.json i visualizer/data/graph_web_zavere_fallback.js
  sa istom semom kao visualizer/app.js.
"""

from __future__ import annotations

import argparse
import collections
import hashlib
import json
import math
import re
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

BASE_DIR = Path(__file__).resolve().parent.parent
OUTPUT_FILE = BASE_DIR / "visualizer" / "data" / "graph_web_zavere.json"
FALLBACK_JS_FILE = BASE_DIR / "visualizer" / "data" / "graph_web_zavere_fallback.js"

PRIMARY_SOURCE_NAME = "MASTER_02_TEORIJE_ZAVERA_I_KULTURA.md"
SCAN_DIRS = (
    BASE_DIR,
    BASE_DIR / "sources",
    BASE_DIR / "raw",
    BASE_DIR / "docs",
)

# ---------------------------------------------------------------------------
# Ćirilica -> Latinica + uklanjanje dijakritika za uparivanje i normalizaciju
# ---------------------------------------------------------------------------
CYR_TO_LAT_MAP = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "ђ": "dj", "е": "e",
    "ж": "z", "з": "z", "и": "i", "ј": "j", "к": "k", "л": "l", "љ": "lj",
    "м": "m", "н": "n", "њ": "nj", "о": "o", "п": "p", "р": "r", "с": "s",
    "т": "t", "ћ": "c", "у": "u", "ф": "f", "х": "h", "ц": "c", "ч": "c",
    "џ": "dz", "ш": "s",
}
DIACRITIC_FOLD = str.maketrans({
    "č": "c", "ć": "c", "ž": "z", "š": "s", "đ": "dj",
})


def fold_for_match(text: str) -> str:
    low = (text or "").lower()
    out: list[str] = []
    for ch in low:
        out.append(CYR_TO_LAT_MAP.get(ch, ch))
    return "".join(out).translate(DIACRITIC_FOLD)


# ---------------------------------------------------------------------------
# Kanonski folderi (14 poznatih kategorija + dinamički fallback za ostale)
# ---------------------------------------------------------------------------
TURQUOISE_PALETTE = ("#00f5d4", "#00d8c8", "#14f1d9", "#00e5cc")
LIME_PALETTE = ("#a8ff00", "#76ff03", "#b8ff2c", "#94f500")

CANONICAL_FOLDERS: list[dict[str, Any]] = [
    {
        "slug": "astronomija",
        "label": "Astronomija",
        "aliases": {"astronomija", "astronomy", "svemir", "kosmos"},
        "group": "nauka",
        "color": "#00f5d4",
        "accent": "turquoise",
    },
    {
        "slug": "debunk-i-argumentacija",
        "label": "Debunk i argumentacija",
        "aliases": {"debunk i argumentacija", "debunk & argumentacija", "debunk", "argumentacija"},
        "group": "zavere",
        "color": "#a8ff00",
        "accent": "lime",
    },
    {
        "slug": "evolucija",
        "label": "Evolucija",
        "aliases": {"evolucija", "evolution"},
        "group": "nauka",
        "color": "#14f1d9",
        "accent": "turquoise",
    },
    {
        "slug": "gmo",
        "label": "GMO",
        "aliases": {"gmo", "genetski modifikovani organizmi"},
        "group": "zavere",
        "color": "#76ff03",
        "accent": "lime",
    },
    {
        "slug": "logika",
        "label": "Logika",
        "aliases": {"logika", "logic", "kriticko misljenje"},
        "group": "nauka",
        "color": "#b8ff2c",
        "accent": "lime",
    },
    {
        "slug": "muzika",
        "label": "Muzika",
        "aliases": {"muzika", "music", "audio"},
        "group": "kultura",
        "color": "#00e5cc",
        "accent": "turquoise",
    },
    {
        "slug": "nauka",
        "label": "Nauka",
        "aliases": {"nauka", "science"},
        "group": "nauka",
        "color": "#94f500",
        "accent": "lime",
    },
    {
        "slug": "ostalo",
        "label": "Ostalo",
        "aliases": {"ostalo", "razno", "other", "misc"},
        "group": "ostalo",
        "color": "#00d8c8",
        "accent": "turquoise",
    },
    {
        "slug": "radijacija",
        "label": "Radijacija",
        "aliases": {"radijacija", "radiation", "nuklearna energija"},
        "group": "zavere",
        "color": "#a8ff00",
        "accent": "lime",
    },
    {
        "slug": "religija",
        "label": "Religija",
        "aliases": {"religija", "religion", "teologija", "ateizam"},
        "group": "kultura",
        "color": "#00d8c8",
        "accent": "turquoise",
    },
    {
        "slug": "tattoo",
        "label": "Tattoo",
        "aliases": {"tattoo", "tetovaze", "tetoviranje"},
        "group": "kultura",
        "color": "#14f1d9",
        "accent": "turquoise",
    },
    {
        "slug": "video",
        "label": "Video",
        "aliases": {"video", "videos", "youtube"},
        "group": "kultura",
        "color": "#00e5cc",
        "accent": "turquoise",
    },
    {
        "slug": "za-citanje",
        "label": "Za čitanje",
        "aliases": {"za citanje", "citanje", "reading", "read later"},
        "group": "kultura",
        "color": "#00f5d4",
        "accent": "turquoise",
    },
    {
        "slug": "za-nimljivo",
        "label": "Za nimljivo",
        "aliases": {"za nimljivo", "zanimljivo", "zanimljivosti"},
        "group": "ostalo",
        "color": "#14f1d9",
        "accent": "turquoise",
    },
]

FOLDER_ALIAS_MAP: dict[str, dict[str, Any]] = {}
for _f in CANONICAL_FOLDERS:
    for _alias in _f["aliases"]:
        FOLDER_ALIAS_MAP[_alias] = _f

HIGH_SIGNAL_FOLDER_SLUGS = {
    "debunk-i-argumentacija",
    "gmo",
    "radijacija",
    "logika",
    "nauka",
}

IGNORED_HEADING_TITLES = {
    "sadrzaj",
    "table of contents",
    "toc",
    "master 02 teorije zavera i kultura",
    "teorije zavera i kultura",
    "web bookmarks",
    "bookmarks",
}

# ---------------------------------------------------------------------------
# Konkretne teme / priče za `same-event` veze
# ---------------------------------------------------------------------------
CONCRETE_EVENTS: list[dict[str, Any]] = [
    {
        "id": "event:radijacija-nuklearke",
        "label": "Černobilj, Fukušima & Radijacija",
        "patterns": [
            r"\bcernobilj", r"\bchernobyl", r"\bfukusim", r"\bfukushim",
            r"\bradijacij", r"\bradiation\b", r"\bzracenj", r"\bnuklearn",
            r"\bnuclear\b", r"\bgajger", r"\bgeiger\b", r"\bsievert\b",
            r"\bbecquerel\b", r"\buranij", r"\bplutonij", r"\bizotop", r"\bčernobil",
        ],
    },
    {
        "id": "event:gmo-biotehnologija",
        "label": "GMO, Glifosat & Biotehnologija",
        "patterns": [
            r"\bgmo\b", r"\bglifosat", r"\bglyphosate\b", r"\bmonsanto\b",
            r"\bbayer\b", r"\bcrispr\b", r"\bgenetsk[a-z]*\s+modifik",
            r"\bgenetic[a-z]*\s+modif", r"\btransgen", r"\bbiotehnolog",
            r"\bbiotech", r"\broundup\b", r"\bbt\s+kukuruz\b",
        ],
    },
    {
        "id": "event:evolucija-darvin-fosili",
        "label": "Evolucija, Darvin & Fosili",
        "patterns": [
            r"\bevolucij", r"\bevolution\b", r"\bdarvin", r"\bdarwin",
            r"\bfosil", r"\bfossil", r"\bprirodn[a-z]*\s+selekcij",
            r"\bnatural\s+selection\b", r"\bkreacioniz", r"\bcreationis",
            r"\bhominid", r"\bneandertal", r"\bpaleontolog", r"\btiktaalik\b",
        ],
    },
    {
        "id": "event:astronomija-jwst-svemir",
        "label": "Astronomija, NASA, JWST & Egzoplanete",
        "patterns": [
            r"\bjwst\b", r"\bjames\s+webb\b", r"\bwebb\b", r"\bnasa\b",
            r"\begzoplanet", r"\bexoplanet", r"\bcrn[ae]\s+rup[ae]\b",
            r"\bblack\s+hole", r"\bsupernov", r"\bgalaksij", r"\bgalaxy\b",
            r"\bhubble\b", r"\bspacex\b", r"\bartemis\b", r"\bgravitacion[a-z]*\s+talas",
            r"\bmars\b", r"\bjupiter\b", r"\bsaturn\b", r"\bastrofizik",
        ],
    },
    {
        "id": "event:logicke-zablude-pristrasnosti",
        "label": "Logičke zablude & Kognitivne pristrasnosti",
        "patterns": [
            r"\blogick[a-z]*\s+zablud", r"\blogical\s+fallac", r"\bfallac",
            r"\bad\s+hominem\b", r"\bstrawman\b", r"\bslamnati\b",
            r"\bkognitivn[a-z]*\s+pristrasnost", r"\bcognitive\s+bias",
            r"\bdunning[-\s]*kruger\b", r"\bconfirmation\s+bias\b",
            r"\bokamov", r"\boccam", r"\bsilogiz", r"\bbajesov", r"\bbayes",
        ],
    },
    {
        "id": "event:debunk-pseudonauka",
        "label": "Debunk, Pseudonauka & Ravna zemlja",
        "patterns": [
            r"\bravna\s+zemlja\b", r"\bflat\s+earth\b", r"\bdebunk",
            r"\bpseudonauk", r"\bpseudoscien", r"\bchemtrails\b", r"\bkemtrejls",
            r"\bhaarp\b", r"\bastrologij", r"\bhomeopatij",
            r"\bsletanje\s+na\s+mesec\b", r"\bmoon\s+landing\b",
            r"\bmythbusters\b", r"\bmitbaster", r"\bskeptic", r"\bskeptik",
        ],
    },
    {
        "id": "event:religija-ateizam-skepticizam",
        "label": "Religija, Ateizam & Skepticizam",
        "patterns": [
            r"\breligij", r"\bateiz", r"\batheis", r"\bagnost",
            r"\bteolog", r"\bbiblij", r"\bkuran\b", r"\bcrkv",
            r"\bdogm", r"\bsekular", r"\bhitchens\b", r"\bdawkins\b", r"\bdokins\b",
        ],
    },
    {
        "id": "event:vakcine-medicina",
        "label": "Vakcine, Imunologija & Medicina",
        "patterns": [
            r"\bvakcin", r"\bvaccin", r"\bantivaks", r"\banti[-\s]?vax",
            r"\bmrna\b", r"\bimunitet", r"\bepidemij", r"\bpandemij",
            r"\bplacebo\b", r"\bklinick[a-z]*\s+studij", r"\bautizam\b",
        ],
    },
    {
        "id": "event:muzika-gitara-audio",
        "label": "Muzika, Gitara & Audio",
        "patterns": [
            r"\bgitar", r"\bguitar", r"\bakord", r"\bchord",
            r"\bmuzick[a-z]*\s+teorij", r"\bmusic\s+theory\b",
            r"\bsintisajzer", r"\bsynth\b", r"\bprodukcij", r"\bmiksing\b",
            r"\bmastering\b", r"\bakustik", r"\bvinyl\b",
        ],
    },
    {
        "id": "event:tattoo-dizajn",
        "label": "Tattoo & Vizuelni dizajn",
        "patterns": [
            r"\btattoo\b", r"\btetovaz", r"\btetovir", r"\bblackwork\b",
            r"\bflash\s+sheet\b", r"\blinework\b", r"\bdizajn", r"\bilustracij",
        ],
    },
    {
        "id": "event:kvantna-fizika",
        "label": "Kvantna fizika & Kosmologija",
        "patterns": [
            r"\bkvantn", r"\bquantum\b", r"\brelativnost", r"\brelativity\b",
            r"\bcer[n]?\b", r"\bhigsov", r"\bhiggs\b", r"\bentropij",
            r"\btermodinamik",
        ],
    },
    {
        "id": "event:psihologija-neuronauka",
        "label": "Psihologija, Mozak & Neuronauka",
        "patterns": [
            r"\bpsihologij", r"\bpsycholog", r"\bneuronauk", r"\bneuroscien",
            r"\bmozak\b", r"\bbrain\b", r"\bsvest\b", r"\bconsciousness\b",
            r"\bdopamin",
        ],
    },
]

DOMAIN_ALIASES = {
    "youtu.be": "youtube.com",
    "m.youtube.com": "youtube.com",
    "music.youtube.com": "youtube.com",
    "old.reddit.com": "reddit.com",
    "np.reddit.com": "reddit.com",
    "twitter.com": "x.com",
    "mobile.twitter.com": "x.com",
    "gist.github.com": "github.com",
    "hf.co": "huggingface.co",
    "m.facebook.com": "facebook.com",
    "mbasic.facebook.com": "facebook.com",
}

STOPWORDS = {
    # Srpski
    "ovaj", "ovog", "ovom", "ovoj", "ovde", "tamo", "kako", "kada", "koji", "koja",
    "koje", "kojim", "koju", "nego", "nije", "nisu", "nema", "nece", "moze", "mogu",
    "samo", "vise", "manje", "svaki", "svih", "svoje", "svoju", "svoj", "zbog",
    "prema", "posle", "nakon", "izmedju", "protiv", "kroz", "ipak", "tako", "isto",
    "jeste", "bila", "bilo", "bili", "biti", "bice", "neki", "neke", "neko", "nesto",
    "onaj", "njih", "njegov", "njena", "njen", "nama", "vama", "ljudi", "danas",
    "juce", "sutra", "godine", "godina", "dana", "jedan", "jedna", "jedno", "drugi",
    "zasto", "sta", "cemu", "cime", "tome", "toga", "svega", "svemu", "tekst", "clanak",
    # Engleski
    "this", "that", "these", "those", "with", "from", "your", "have", "just",
    "into", "more", "than", "what", "when", "where", "which", "while", "will",
    "would", "could", "should", "about", "after", "before", "there", "their",
    "they", "them", "then", "some", "such", "only", "also", "very", "most",
    "make", "made", "makes", "using", "used", "uses", "like", "good", "best",
    "free", "open", "need", "needs", "want", "even", "still", "over", "under",
    "every", "other", "first", "last", "been", "were", "here", "does", "dont",
    "cant", "without", "work", "works", "http", "https", "video", "photo", "watch",
    "youtube", "article", "page", "link", "site", "blog",
}


# ---------------------------------------------------------------------------
# Pomoćne funkcije za foldere, URL-ove, YouTube i naslove
# ---------------------------------------------------------------------------
def clean_folder_heading_text(raw_heading: str) -> str:
    txt = str(raw_heading or "").strip()
    txt = txt.strip("*_` ").strip()
    # Ukloni vodeće emodžije / simbole (npr. "📁 ", "🔭 ")
    txt = re.sub(r"^[^\w\u00C0-\u024F\u0400-\u04FF]+", "", txt)
    # Ukloni završne brojače stavki kao "(42)", "[12]", "— 12" i dvotačku
    txt = re.sub(r"\s*[\(\[]\s*\d+\s*(?:items?|links?|stavki)?\s*[\)\]]\s*$", "", txt, flags=re.IGNORECASE)
    txt = re.sub(r"\s*[-–—]\s*\d+\s*$", "", txt)
    txt = txt.rstrip(":").strip()
    txt = re.sub(r"\s+", " ", txt)
    return txt


def resolve_folder_meta(raw_heading: str, fallback_index: int = 0) -> dict[str, Any]:
    cleaned = clean_folder_heading_text(raw_heading)
    folded = re.sub(r"[^a-z0-9]+", " ", fold_for_match(cleaned)).strip()

    if folded in FOLDER_ALIAS_MAP:
        base = FOLDER_ALIAS_MAP[folded]
        return {
            "id": f"topic:{base['slug']}",
            "slug": base["slug"],
            "label": base["label"],
            "group": base["group"],
            "color": base["color"],
            "accent": base["accent"],
        }

    slug = re.sub(r"[^a-z0-9]+", "-", folded).strip("-") or "ostalo"
    if slug in HIGH_SIGNAL_FOLDER_SLUGS or any(
        kw in folded for kw in ("zaver", "debunk", "gmo", "radijac", "vakcin", "pseudonauk", "logik", "nauk")
    ):
        accent = "lime"
        color = LIME_PALETTE[fallback_index % len(LIME_PALETTE)]
        group = "zavere" if any(kw in folded for kw in ("zaver", "debunk", "gmo", "radijac")) else "nauka"
    else:
        accent = "turquoise"
        color = TURQUOISE_PALETTE[fallback_index % len(TURQUOISE_PALETTE)]
        group = "kultura"

    label = cleaned or "Ostalo"
    if label == label.lower() and len(label) > 1:
        label = label[0].upper() + label[1:]

    return {
        "id": f"topic:{slug}",
        "slug": slug,
        "label": label,
        "group": group,
        "color": color,
        "accent": accent,
    }


def is_valid_http_url(raw_url: str) -> bool:
    u = str(raw_url or "").strip()
    if not u or any(ch.isspace() for ch in u):
        return False
    try:
        parsed = urlsplit(u)
    except ValueError:
        return False
    return parsed.scheme.lower() in ("http", "https") and bool(parsed.netloc)


def extract_youtube_video_id(url: str) -> str:
    try:
        parsed = urlsplit(url)
    except ValueError:
        return ""
    host = (parsed.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]

    vid = ""
    if host == "youtu.be":
        seg = parsed.path.strip("/").split("/")[0]
        vid = seg
    elif host in ("youtube.com", "m.youtube.com", "music.youtube.com", "youtube-nocookie.com"):
        path = parsed.path.rstrip("/")
        if path == "/watch":
            for k, v in parse_qsl(parsed.query, keep_blank_values=False):
                if k == "v":
                    vid = v
                    break
        elif path.startswith(("/shorts/", "/embed/", "/live/", "/v/")):
            parts = [p for p in path.split("/") if p]
            if len(parts) >= 2:
                vid = parts[1]

    if vid and re.fullmatch(r"[A-Za-z0-9_-]{6,20}", vid):
        return vid
    return ""


def normalize_url_and_key(raw_url: str) -> tuple[str, str]:
    """
    Vraća (canonical_url, dedup_key).
    Uklanja utm_* parametre i završnu kosu crtu radi pouzdane deduplikacije,
    uz striktno očuvanje http:// / https:// šeme.
    """
    u = str(raw_url or "").strip()
    if not is_valid_http_url(u):
        return "", ""

    parsed = urlsplit(u)
    scheme = parsed.scheme.lower()
    netloc = parsed.netloc
    hostname = (parsed.hostname or "").lower()
    port = parsed.port

    # Očisti UTM parametre
    filtered_q = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=True)
        if not k.lower().startswith("utm_")
    ]
    clean_query = urlencode(filtered_q, doseq=True)

    # Normalizuj putanju (ukloni završnu kosu crtu)
    clean_path = parsed.path.rstrip("/")

    # Sastavi kanonski URL
    if port and ((scheme == "http" and port == 80) or (scheme == "https" and port == 443)):
        canonical_netloc = hostname
    elif port:
        canonical_netloc = f"{hostname}:{port}"
    else:
        canonical_netloc = hostname

    canonical_url = urlunsplit((scheme, canonical_netloc, clean_path, clean_query, parsed.fragment))

    # Dedup ključ: za YouTube koristi video ID ako postoji; inače host bez www + path + sortirani query
    yt_id = extract_youtube_video_id(canonical_url)
    if yt_id:
        return canonical_url, f"yt:{yt_id}"

    dedup_host = hostname[4:] if hostname.startswith("www.") else hostname
    sorted_q = urlencode(sorted(filtered_q), doseq=True)
    dedup_key = f"{dedup_host}{clean_path}"
    if sorted_q:
        dedup_key = f"{dedup_key}?{sorted_q}"
    return canonical_url, dedup_key


def normalize_domain(url: str) -> str:
    try:
        host = (urlsplit(url).hostname or "").lower()
    except ValueError:
        return ""
    if not host:
        return ""
    if host.startswith("www."):
        host = host[4:]
    if host in DOMAIN_ALIASES:
        return DOMAIN_ALIASES[host]
    if host.endswith(".wikipedia.org"):
        return "wikipedia.org"
    if host.endswith(".github.io"):
        return "github.io"
    return host


def clean_title(raw_title: str, url: str, max_len: int = 70) -> str:
    txt = re.sub(r"\s+", " ", str(raw_title or "")).strip(" -–—•|>:\n\t")
    if not txt:
        dom = normalize_domain(url)
        txt = dom or "Web bukmark"
    if len(txt) <= max_len:
        return txt
    cut = txt[: max_len - 1].rsplit(" ", 1)[0]
    if len(cut) < max_len // 2:
        cut = txt[: max_len - 1]
    return cut.rstrip(".,;:- ") + "…"


# ---------------------------------------------------------------------------
# Otkrivanje ulaznih fajlova (strogo unutar BASE_DIR)
# ---------------------------------------------------------------------------
def is_excluded_source_path(path: Path) -> bool:
    name_upper = path.name.upper()
    if name_upper == "README.MD":
        return True
    if name_upper.startswith("X_BOOKMARKS_") and path.suffix.lower() == ".md":
        return True
    try:
        rel_parts = [p.lower() for p in path.resolve().relative_to(BASE_DIR.resolve()).parts]
        if "exports" in rel_parts:
            return True
    except ValueError:
        pass
    return False


def discover_source_files(explicit_input: str | None) -> tuple[list[Path], bool]:
    """
    Vraća (lista_putanja, input_error).
    Ako je dat --input, validira putanju. Inače skenira BASE_DIR, sources/, raw/, docs/.
    """
    if explicit_input:
        candidate = Path(explicit_input)
        if not candidate.is_absolute() and not candidate.exists():
            alt = BASE_DIR / explicit_input
            if alt.exists():
                candidate = alt
        if not candidate.exists() or not candidate.is_file():
            print(f"[!] Greska: Ulazni fajl ne postoji ili nije datoteka: {explicit_input}", file=sys.stderr)
            return [], True
        return [candidate.resolve()], False

    found: list[Path] = []
    seen_resolved: set[Path] = set()

    # 1. Prioritet: MASTER_02_TEORIJE_ZAVERA_I_KULTURA.md
    for directory in SCAN_DIRS:
        if not directory.is_dir():
            continue
        primary = directory / PRIMARY_SOURCE_NAME
        if primary.is_file() and not is_excluded_source_path(primary):
            res = primary.resolve()
            if res not in seen_resolved:
                seen_resolved.add(res)
                found.append(res)

    # 2. Ostali MASTER_*.md fajlovi
    for directory in SCAN_DIRS:
        if not directory.is_dir():
            continue
        for md_file in sorted(directory.glob("MASTER_*.md")):
            if not md_file.is_file() or is_excluded_source_path(md_file):
                continue
            res = md_file.resolve()
            if res not in seen_resolved:
                seen_resolved.add(res)
                found.append(res)

    return found, False


# ---------------------------------------------------------------------------
# Bezbedan parser Markdown bukmarka (isključivo sirovi stringovi)
# ---------------------------------------------------------------------------
HEADING_RE = re.compile(r"^\s*#{1,4}\s+(.+?)\s*#*\s*$")
BOLD_HEADER_RE = re.compile(r"^\s*(?:[-*+]\s+)?\*\*([^*\n]+?)\*\*\s*:?\s*$")
DATE_PAREN_RE = re.compile(r"^\(([^)\n]{2,36})\)(.*)$")
DATE_SEP_RE = re.compile(
    r"^(?:—|–|-|\|)\s*"
    r"(\d{4}[-./]\d{1,2}[-./]\d{1,2}(?:[T ]\d{1,2}:\d{2}(?::\d{2})?)?"
    r"|\d{1,2}\.\d{1,2}\.\d{4}\.?"
    r"|(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{1,2},?\s+\d{4})"
    r"(.*)$",
    flags=re.IGNORECASE,
)


def extract_markdown_link(line: str) -> tuple[str, str, str] | None:
    """
    Izvlači (naslov, raw_url, ostatak_linije) iz prvog validnog [Naslov](URL) obrasca u redu,
    podržavajući zagrade unutar URL-a (npr. Wikipedia linkovi).
    """
    stripped = re.sub(r"^\s*(?:[-*+]|\d+[.)])\s+", "", line)
    open_br = stripped.find("[")
    if open_br < 0:
        return None

    # Pronađi zatvorenu uglastu zagradu za naslov (uz podršku za ugnježdene ili escapovane zagrade)
    i = open_br + 1
    depth = 1
    n = len(stripped)
    while i < n and depth > 0:
        ch = stripped[i]
        if ch == "\\" and i + 1 < n:
            i += 2
            continue
        if ch == "[":
            depth += 1
        elif ch == "]":
            depth -= 1
        i += 1

    if depth != 0 or i >= n or stripped[i] != "(":
        return None

    raw_title = stripped[open_br + 1 : i - 1].replace("\\[", "[").replace("\\]", "]").strip()

    # Pronađi zatvorenu običnu zagradu za URL (balansirane zagrade u URL-u)
    j = i + 1
    p_depth = 1
    while j < n and p_depth > 0:
        ch = stripped[j]
        if ch == "(":
            p_depth += 1
        elif ch == ")":
            p_depth -= 1
        j += 1

    if p_depth != 0:
        return None

    raw_url_part = stripped[i + 1 : j - 1].strip()
    # Ukloni opcioni Markdown title atrib ("tooltip" / 'tooltip')
    raw_url = re.split(r"""\s+(?=["'])""", raw_url_part, maxsplit=1)[0].strip()
    if raw_url.startswith("<") and raw_url.endswith(">"):
        raw_url = raw_url[1:-1].strip()

    rest = stripped[j:].strip()
    return raw_title, raw_url, rest


def parse_date_and_note(rest: str) -> tuple[str, str]:
    txt = str(rest or "").strip()
    if not txt:
        return "", ""

    date_str = ""
    note_raw = txt

    m_paren = DATE_PAREN_RE.match(txt)
    if m_paren:
        cand = m_paren.group(1).strip()
        # Prihvati ako sadrži cifru (godina/datum) ili poznatu reč za datum
        if re.search(r"\d", cand):
            date_str = cand
            note_raw = m_paren.group(2).strip()
    else:
        m_sep = DATE_SEP_RE.match(txt)
        if m_sep:
            date_str = m_sep.group(1).strip().rstrip(".")
            note_raw = m_sep.group(2).strip()

    note = re.sub(r"^(?:—|–|-|:|\|)+\s*", "", note_raw).strip()
    return date_str, note


def date_richness_key(date_str: str) -> tuple[int, int]:
    d = str(date_str or "").strip()
    if not d:
        return (0, 0)
    has_iso = 1 if re.match(r"^\d{4}-\d{2}-\d{2}", d) else 0
    return (1 + has_iso, len(d))


def parse_markdown_sources(source_files: list[Path]) -> tuple[list[dict[str, Any]], list[dict[str, Any]], int]:
    by_dedup_key: dict[str, dict[str, Any]] = {}
    source_files_info: list[dict[str, Any]] = []
    total_source_bytes = 0
    unknown_folder_idx = 0
    custom_folder_cache: dict[str, dict[str, Any]] = {}

    for idx, sf in enumerate(source_files, 1):
        try:
            file_bytes = sf.stat().st_size
            raw_content = sf.read_text(encoding="utf-8-sig")
        except OSError as exc:
            print(f"  [!] Preskacem necitljiv fajl {sf}: {exc}", file=sys.stderr)
            continue

        total_source_bytes += file_bytes
        try:
            rel_path = str(sf.relative_to(BASE_DIR))
        except ValueError:
            rel_path = str(sf)

        current_folder = resolve_folder_meta("Ostalo")
        items_in_file = 0
        last_item_key: str | None = None
        in_code_fence = False

        for raw_line in raw_content.splitlines():
            line = raw_line.rstrip("\r\n")
            stripped = line.strip()

            if stripped.startswith("```"):
                in_code_fence = not in_code_fence
                last_item_key = None
                continue
            if in_code_fence:
                continue
            if not stripped:
                last_item_key = None
                continue

            # 1. Proveri naslov foldera (#, ##, ###, ####)
            m_head = HEADING_RE.match(line)
            if m_head and "](" not in line:
                heading_txt = clean_folder_heading_text(m_head.group(1))
                folded_h = re.sub(r"[^a-z0-9]+", " ", fold_for_match(heading_txt)).strip()
                if folded_h and folded_h not in IGNORED_HEADING_TITLES:
                    if folded_h in FOLDER_ALIAS_MAP:
                        current_folder = resolve_folder_meta(heading_txt)
                    else:
                        if folded_h not in custom_folder_cache:
                            custom_folder_cache[folded_h] = resolve_folder_meta(heading_txt, unknown_folder_idx)
                            unknown_folder_idx += 1
                        current_folder = custom_folder_cache[folded_h]
                last_item_key = None
                continue

            # 2. Proveri samostalni boldovani naziv foldera (**folder**)
            m_bold = BOLD_HEADER_RE.match(line)
            if m_bold and "](" not in line and "http://" not in line and "https://" not in line:
                heading_txt = clean_folder_heading_text(m_bold.group(1))
                folded_h = re.sub(r"[^a-z0-9]+", " ", fold_for_match(heading_txt)).strip()
                if folded_h and folded_h not in IGNORED_HEADING_TITLES:
                    if folded_h in FOLDER_ALIAS_MAP:
                        current_folder = resolve_folder_meta(heading_txt)
                    else:
                        if folded_h not in custom_folder_cache:
                            custom_folder_cache[folded_h] = resolve_folder_meta(heading_txt, unknown_folder_idx)
                            unknown_folder_idx += 1
                        current_folder = custom_folder_cache[folded_h]
                last_item_key = None
                continue

            # 3. Proveri bukmark stavku [Naslov](URL) ...
            link_parts = extract_markdown_link(line)
            if link_parts:
                raw_title, raw_url, rest = link_parts
                canonical_url, dedup_key = normalize_url_and_key(raw_url)
                if not canonical_url:
                    last_item_key = None
                    continue

                date_str, note_str = parse_date_and_note(rest)
                title_clean = re.sub(r"\s+", " ", raw_title).strip()
                items_in_file += 1

                if dedup_key not in by_dedup_key:
                    by_dedup_key[dedup_key] = {
                        "dedup_key": dedup_key,
                        "url": canonical_url,
                        "title": title_clean,
                        "date": date_str,
                        "notes": [note_str] if note_str else [],
                        "folders": [current_folder],
                        "folder_ids": {current_folder["id"]},
                    }
                else:
                    rec = by_dedup_key[dedup_key]
                    # Preferiraj https:// nad http://
                    if canonical_url.startswith("https://") and rec["url"].startswith("http://"):
                        rec["url"] = canonical_url
                    # Spoji foldere bez duplikata
                    if current_folder["id"] not in rec["folder_ids"]:
                        rec["folder_ids"].add(current_folder["id"])
                        rec["folders"].append(current_folder)
                    # Najbogatiji naslov (ne-URL i duži)
                    if title_clean:
                        cur_is_url = rec["title"].startswith(("http://", "https://"))
                        new_is_url = title_clean.startswith(("http://", "https://"))
                        if (cur_is_url and not new_is_url) or (
                            cur_is_url == new_is_url and len(title_clean) > len(rec["title"])
                        ):
                            rec["title"] = title_clean
                    # Najbogatiji datum
                    if date_richness_key(date_str) > date_richness_key(rec["date"]):
                        rec["date"] = date_str
                    # Spoji beleške
                    if note_str and note_str not in rec["notes"]:
                        rec["notes"].append(note_str)

                last_item_key = dedup_key
                continue

            # 4. Nastavak beleške ispod stavke (uvođeni red ili citat >)
            if last_item_key and (line.startswith(("  ", "\t")) or stripped.startswith(">")):
                cont = stripped.lstrip("> ").strip()
                if cont and not cont.startswith("#"):
                    rec = by_dedup_key[last_item_key]
                    if cont not in rec["notes"]:
                        rec["notes"].append(cont)
                continue

            last_item_key = None

        file_mb = file_bytes / (1024 * 1024)
        source_files_info.append({
            "path": rel_path,
            "bytes": file_bytes,
            "mb": round(file_mb, 4),
            "records": items_in_file,
        })
        print(f"  • [{idx}/{len(source_files)}] {rel_path} — {file_mb:.3f} MB ({file_bytes:,} B), {items_in_file} stavki")

    items = list(by_dedup_key.values())
    return items, source_files_info, total_source_bytes


# ---------------------------------------------------------------------------
# Ekstrakcija ključnih reči, događaja, čvorova i veza
# ---------------------------------------------------------------------------
def extract_keywords_set(text: str, domain: str, folder_slugs: list[str]) -> set[str]:
    folded = fold_for_match(re.sub(r"https?://\S+", " ", text))
    tokens = re.findall(r"[a-z0-9_]{4,}", folded)
    out: set[str] = set()
    for tok in tokens:
        if tok.isdigit() or tok in STOPWORDS:
            continue
        stem = tok[:7] if len(tok) >= 8 else (tok[:6] if len(tok) >= 7 else tok)
        out.add(stem)
    if domain:
        out.add(f"dom:{domain}")
    for fs in folder_slugs:
        if fs and fs != "ostalo":
            out.add(f"fld:{fs}")
    return out


def _build_graph_payload(
    nodes: list[dict[str, Any]],
    links: list[dict[str, Any]],
    source_found: bool,
    source_files_info: list[dict[str, Any]],
    source_bytes: int,
    events_detected: int,
    elapsed_sec: float,
) -> dict[str, Any]:
    node_counts = collections.Counter(n["type"] for n in nodes)
    link_counts = collections.Counter(l["type"] for l in links)
    item_count = node_counts["bookmark"]
    return {
        "meta": {
            "galaxy_id": "web-zavere",
            "galaxy_title": "Web & Nauka",
            "source_found": source_found,
            "source_files": [f["path"] for f in source_files_info],
            "source_files_detail": source_files_info,
            "source_bytes": source_bytes,
            "source_mb": round(source_bytes / (1024 * 1024), 4),
            "graph_bytes": 0,
            "graph_mb": 0.0,
            "node_count": len(nodes),
            "link_count": len(links),
            "generated_at": datetime.now().isoformat(timespec="seconds"),
            "generation_ms": round(elapsed_sec * 1000, 1),
            "generation_seconds": round(elapsed_sec, 4),
            "counts": {
                "total_nodes": len(nodes),
                "items": item_count,
                "tweets": item_count,
                "topics": node_counts["topic"],
                "domains": node_counts["domain"],
                "total_links": len(links),
                "topic_links": link_counts["topic"],
                "same_event_links": link_counts["same-event"],
                "similarity_links": link_counts["similarity"],
                "events_detected": events_detected,
            },
        },
        "nodes": nodes,
        "links": links,
    }


def build_graph(explicit_input: str | None = None) -> tuple[dict[str, Any], int]:
    """Vraća (graph_payload, exit_code)."""
    t_start = time.perf_counter()
    source_files, input_error = discover_source_files(explicit_input)
    if input_error:
        return (
            _build_graph_payload(
                nodes=[],
                links=[],
                source_found=False,
                source_files_info=[],
                source_bytes=0,
                events_detected=0,
                elapsed_sec=time.perf_counter() - t_start,
            ),
            1,
        )

    if not source_files:
        print(
            "[!] Nije pronadjen nijedan MASTER_*.md fajl u projektu.\n"
            f"    Postavite '{PRIMARY_SOURCE_NAME}' u folder 'sources/' (ili u root projekta) "
            "i pokrenite skriptu ponovo.\n"
            "    Upisujem prazan validan graf (source_found=false)."
        )
        return (
            _build_graph_payload(
                nodes=[],
                links=[],
                source_found=False,
                source_files_info=[],
                source_bytes=0,
                events_detected=0,
                elapsed_sec=time.perf_counter() - t_start,
            ),
            0,
        )

    print(f"[1/3] Pronadjeno ulaznih Markdown fajlova: {len(source_files)}")
    items, source_files_info, source_bytes = parse_markdown_sources(source_files)
    if not items:
        print("[2/3] Upozorenje: Ulazni fajl postoji, ali nije pronadjen nijedan validan http/https bukmark.")
        return (
            _build_graph_payload(
                nodes=[],
                links=[],
                source_found=True,
                source_files_info=source_files_info,
                source_bytes=source_bytes,
                events_detected=0,
                elapsed_sec=time.perf_counter() - t_start,
            ),
            0,
        )

    print(f"[2/3] Obradjeno jedinstvenih web bukmarka: {len(items)}. Gradim cvorove i veze...")

    compiled_events = [
        {**ev, "regexes": [re.compile(p, flags=re.IGNORECASE) for p in ev["patterns"]]}
        for ev in CONCRETE_EVENTS
    ]

    domain_counts: collections.Counter[str] = collections.Counter()
    enriched_items: list[dict[str, Any]] = []

    for it in items:
        url = it["url"]
        dom = normalize_domain(url)
        if dom:
            domain_counts[dom] += 1

        yt_id = extract_youtube_video_id(url)
        media = [f"https://i.ytimg.com/vi/{yt_id}/hqdefault.jpg"] if yt_id else []

        notes_joined = " — ".join(it["notes"])
        folder_labels = [f["label"] for f in it["folders"]]
        folder_slugs = [f["slug"] for f in it["folders"]]

        match_surface = fold_for_match(f"{it['title']} {notes_joined} {url}")
        matched_events = [
            {"id": cev["id"], "label": cev["label"]}
            for cev in compiled_events
            if any(rx.search(match_surface) for rx in cev["regexes"])
        ]

        kw_set = extract_keywords_set(f"{it['title']} {notes_joined}", dom, folder_slugs)
        bm_hash = hashlib.sha1(url.encode("utf-8")).hexdigest()[:12]
        bm_id = f"bm:{bm_hash}"

        enriched_items.append({
            **it,
            "bm_id": bm_id,
            "domain": dom,
            "media": media,
            "notes_joined": notes_joined,
            "folder_labels": folder_labels,
            "folder_slugs": folder_slugs,
            "primary_folder": it["folders"][0],
            "events": matched_events,
            "kw_set": kw_set,
        })

    selected_domains: set[str] = {d for d, cnt in domain_counts.items() if cnt >= 2}

    nodes: list[dict[str, Any]] = []
    links: list[dict[str, Any]] = []
    folder_registry: dict[str, dict[str, Any]] = {}
    folder_counts: collections.Counter[str] = collections.Counter()

    # 1. Bookmark čvorovi + topic/domain veze
    for ei in enriched_items:
        bm_id = ei["bm_id"]
        primary = ei["primary_folder"]

        for f in ei["folders"]:
            folder_registry[f["id"]] = f
            folder_counts[f["id"]] += 1
            links.append({
                "source": bm_id,
                "target": f["id"],
                "type": "topic",
                "kind": "folder-topic",
                "label": f["label"],
                "weight": 1.0,
            })

        dom = ei["domain"]
        has_domain_node = bool(dom and dom in selected_domains)
        if has_domain_node:
            links.append({
                "source": bm_id,
                "target": f"domain:{dom}",
                "type": "topic",
                "kind": "domain",
                "label": dom,
                "weight": 0.95,
            })

        text_parts = [ei["title"]]
        if ei["notes_joined"]:
            text_parts.append(ei["notes_joined"])
        text_parts.append(f"Folder: {', '.join(ei['folder_labels'])}")
        full_text = " | ".join(p for p in text_parts if p)

        is_high_signal = bool(ei["events"]) or (primary["accent"] == "lime")

        nodes.append({
            "id": bm_id,
            "type": "bookmark",
            "title": clean_title(ei["title"], ei["url"]),
            "author": primary["label"],
            "screen_name": dom or "web",
            "date": ei["date"] or "Nepoznat datum",
            "text": full_text,
            "url": ei["url"],
            "external_urls": [ei["url"]],
            "domains": [dom] if has_domain_node else ([dom] if dom else []),
            "media": ei["media"],
            "has_media": bool(ei["media"]),
            "topics": ei["folder_labels"],
            "primary_topic": primary["label"],
            "primary_topic_id": primary["id"],
            "events": [ev["label"] for ev in ei["events"]],
            "group": primary["group"],
            "color": primary["color"],
            "accent": "lime" if is_high_signal else "turquoise",
            "pulse": bool(ei["events"]),
            "val": 3.2 + (1.4 if ei["media"] else 0.0) + min(1.5, 0.35 * len(ei["events"])),
        })

    # 2. Folder hub čvorovi
    for fid, fmeta in sorted(folder_registry.items(), key=lambda kv: kv[1]["label"].lower()):
        cnt = folder_counts.get(fid, 0)
        if cnt == 0:
            continue
        nodes.append({
            "id": fid,
            "type": "topic",
            "subtype": "hub",
            "label": fmeta["label"],
            "title": fmeta["label"],
            "group": fmeta["group"],
            "color": fmeta["color"],
            "accent": fmeta["accent"],
            "pulse": True,
            "count": cnt,
            "val": 12.0 + math.sqrt(cnt) * 3.2,
        })

    # 3. Domain čvorovi (>= 2 pojavljivanja)
    for dom in sorted(selected_domains):
        cnt = domain_counts[dom]
        nodes.append({
            "id": f"domain:{dom}",
            "type": "domain",
            "label": dom,
            "title": dom,
            "url": f"https://{dom}",
            "color": "#00f5d4",
            "accent": "turquoise",
            "pulse": False,
            "count": cnt,
            "val": 6.5 + math.sqrt(cnt) * 2.4,
        })

    # 4. `same-event` veze (klika za 2-5, prsten + top 2 za 6+)
    event_buckets: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
    event_labels: dict[str, str] = {}
    for ei in enriched_items:
        for ev in ei["events"]:
            event_buckets[ev["id"]].append(ei)
            event_labels[ev["id"]] = ev["label"]

    same_event_pairs: dict[tuple[str, str], list[str]] = collections.defaultdict(list)
    for ev_id, members in event_buckets.items():
        n = len(members)
        if n < 2:
            continue
        ev_name = event_labels[ev_id]
        if n <= 5:
            for i in range(n):
                for j in range(i + 1, n):
                    a = members[i]["bm_id"]
                    b = members[j]["bm_id"]
                    pair = (a, b) if a < b else (b, a)
                    if ev_name not in same_event_pairs[pair]:
                        same_event_pairs[pair].append(ev_name)
        else:
            for i in range(n):
                nxt = (i + 1) % n
                a = members[i]["bm_id"]
                b = members[nxt]["bm_id"]
                pair = (a, b) if a < b else (b, a)
                if ev_name not in same_event_pairs[pair]:
                    same_event_pairs[pair].append(ev_name)

                scored_peers: list[tuple[int, int]] = []
                for j in range(n):
                    if j in (i, nxt, (i - 1) % n):
                        continue
                    overlap = len(members[i]["kw_set"] & members[j]["kw_set"])
                    scored_peers.append((overlap, j))
                scored_peers.sort(reverse=True)
                for _, j in scored_peers[:2]:
                    b2 = members[j]["bm_id"]
                    pair2 = (a, b2) if a < b2 else (b2, a)
                    if ev_name not in same_event_pairs[pair2]:
                        same_event_pairs[pair2].append(ev_name)

    for (src, tgt), ev_names in sorted(same_event_pairs.items()):
        links.append({
            "source": src,
            "target": tgt,
            "type": "same-event",
            "label": " • ".join(ev_names),
            "events": ev_names,
            "weight": 2.5,
        })

    # 5. `similarity` veze (top 3 po bukmarku)
    candidate_sim: dict[str, list[tuple[float, str, str]]] = collections.defaultdict(list)
    total_items = len(enriched_items)

    for i in range(total_items):
        bi = enriched_items[i]
        id_i = bi["bm_id"]
        tags_i = {f["id"] for f in bi["folders"]} | ({f"dom:{bi['domain']}"} if bi["domain"] else set())
        kw_i = bi["kw_set"]

        for j in range(i + 1, total_items):
            bj = enriched_items[j]
            id_j = bj["bm_id"]
            pair = (id_i, id_j) if id_i < id_j else (id_j, id_i)
            if pair in same_event_pairs:
                continue

            tags_j = {f["id"] for f in bj["folders"]} | ({f"dom:{bj['domain']}"} if bj["domain"] else set())
            shared_tags = {t for t in (tags_i & tags_j) if t != "topic:ostalo"}

            kw_j = bj["kw_set"]
            # Računaj preklapanje sadržinskih ključnih reči (van dom:/fld: prefiksa za jači signal)
            content_kw_i = {k for k in kw_i if not k.startswith(("dom:", "fld:"))}
            content_kw_j = {k for k in kw_j if not k.startswith(("dom:", "fld:"))}
            shared_content_kw = content_kw_i & content_kw_j
            union_content_len = len(content_kw_i | content_kw_j) or 1
            jaccard = len(shared_content_kw) / union_content_len

            qualifies = False
            score = 0.0
            reasons: list[str] = []

            if len(shared_tags) >= 2:
                qualifies = True
                score = len(shared_tags) * 1.6 + len(shared_content_kw) * 0.65 + jaccard * 4.0
                reasons.append(f"{len(shared_tags)} zajednička foldera/domena")
            elif len(shared_content_kw) >= 3 and jaccard >= 0.10:
                qualifies = True
                score = len(shared_tags) * 1.1 + len(shared_content_kw) * 0.75 + jaccard * 5.0
                reasons.append(f"{len(shared_content_kw)} zajedničkih pojmova")
            elif len(shared_tags) >= 1 and len(shared_content_kw) >= 2 and jaccard >= 0.14:
                qualifies = True
                score = len(shared_tags) * 1.2 + len(shared_content_kw) * 0.7 + jaccard * 4.5
                reasons.append(f"{len(shared_content_kw)} zajedničkih pojmova")

            if qualifies:
                if shared_content_kw:
                    reasons.append(", ".join(sorted(shared_content_kw)[:4]))
                reason_str = " — ".join(reasons)
                candidate_sim[id_i].append((score, id_j, reason_str))
                candidate_sim[id_j].append((score, id_i, reason_str))

    MAX_SIM_PER_ITEM = 3
    top_for_node: dict[str, dict[str, tuple[float, str]]] = {}
    for nid, peers in candidate_sim.items():
        peers.sort(key=lambda x: x[0], reverse=True)
        top_for_node[nid] = {peer_id: (sc, rsn) for sc, peer_id, rsn in peers[:MAX_SIM_PER_ITEM]}

    added_sim_pairs: set[tuple[str, str]] = set()
    for nid, peer_map in top_for_node.items():
        for peer_id, (sc, rsn) in peer_map.items():
            reverse_ok = nid in top_for_node.get(peer_id, {}) or sc >= 4.0
            if not reverse_ok:
                continue
            pair = (nid, peer_id) if nid < peer_id else (peer_id, nid)
            if pair in added_sim_pairs:
                continue
            added_sim_pairs.add(pair)
            links.append({
                "source": pair[0],
                "target": pair[1],
                "type": "similarity",
                "label": rsn,
                "weight": round(min(2.0, 0.6 + sc * 0.15), 2),
            })

    # 6. Eksplicitna deduplikacija i validacija svih veza
    node_ids = {n["id"] for n in nodes}
    deduped_links: list[dict[str, Any]] = []
    seen_link_keys: set[tuple[str, str, str]] = set()

    for lnk in links:
        src = lnk["source"]
        tgt = lnk["target"]
        ltype = lnk["type"]
        if src not in node_ids or tgt not in node_ids:
            raise ValueError(f"Nevalidna veza sa nepostojecim cvorom: {src} -> {tgt} ({ltype})")
        if src == tgt:
            continue
        if ltype in ("same-event", "similarity") and src > tgt:
            src, tgt = tgt, src
            lnk = {**lnk, "source": src, "target": tgt}
        key = (src, tgt, ltype)
        if key in seen_link_keys:
            continue
        seen_link_keys.add(key)
        deduped_links.append(lnk)

    links = deduped_links
    assert all(l["source"] in node_ids and l["target"] in node_ids for l in links)
    assert all(l["source"] != l["target"] for l in links)
    assert len({(l["source"], l["target"], l["type"]) for l in links}) == len(links)

    elapsed_sec = time.perf_counter() - t_start
    events_detected = sum(1 for v in event_buckets.values() if len(v) >= 2)
    return (
        _build_graph_payload(
            nodes=nodes,
            links=links,
            source_found=True,
            source_files_info=source_files_info,
            source_bytes=source_bytes,
            events_detected=events_detected,
            elapsed_sec=elapsed_sec,
        ),
        0,
    )


def write_graph_outputs(graph: dict[str, Any], t0: float) -> None:
    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)

    total_elapsed = time.perf_counter() - t0
    graph["meta"]["generation_ms"] = round(total_elapsed * 1000, 1)
    graph["meta"]["generation_seconds"] = round(total_elapsed, 4)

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
        graph["meta"]["graph_bytes"] = graph_bytes
        graph["meta"]["graph_mb"] = round(graph_bytes / (1024 * 1024), 4)
    else:
        serialized = json.dumps(graph, ensure_ascii=False, indent=2)
        raw_out_bytes = serialized.encode("utf-8")

    if graph["meta"]["graph_bytes"] != len(raw_out_bytes):
        raise RuntimeError(
            f"graph_bytes nekonzistentan: meta={graph['meta']['graph_bytes']} vs stvarno={len(raw_out_bytes)}"
        )

    OUTPUT_FILE.write_bytes(raw_out_bytes)
    FALLBACK_JS_FILE.write_text(
        "window.__TVTR_WEB_GALAXY_FALLBACK__ = " + serialized + ";\n",
        encoding="utf-8",
    )


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Parsira MASTER_*.md web bukmarke u 3D graf za drugu galaksiju (Web & Nauka)."
    )
    parser.add_argument(
        "--input",
        type=str,
        default=None,
        help="Opciona putanja do ulaznog Markdown fajla (inace skenira BASE_DIR, sources/, raw/, docs/).",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")

    args = parse_args(argv)
    t0 = time.perf_counter()
    graph, exit_code = build_graph(explicit_input=args.input)
    if exit_code != 0:
        return exit_code

    write_graph_outputs(graph, t0)

    meta = graph["meta"]
    c = meta["counts"]
    actual_bytes = OUTPUT_FILE.stat().st_size
    actual_mb = actual_bytes / (1024 * 1024)

    print(f"[3/3] Zapisivanje izlaznog grafa: {OUTPUT_FILE.relative_to(BASE_DIR)}")
    print(
        f"  • Ulazni Markdown     : {len(meta['source_files'])} fajlova, "
        f"{meta['source_mb']:.3f} MB ({meta['source_bytes']:,} B) | source_found={meta['source_found']}"
    )
    print(f"  • Izlazni JSON        : {actual_mb:.3f} MB ({actual_bytes:,} B)")
    print(
        f"  • Cvorovi ({meta['node_count']})      : "
        f"bukmarci={c['items']}, teme={c['topics']}, domeni={c['domains']}"
    )
    print(
        f"  • Veze ({meta['link_count']})         : "
        f"topic={c['topic_links']}, same-event={c['same_event_links']}, similarity={c['similarity_links']}"
    )
    print(f"  • Vreme generisanja   : {meta['generation_ms']} ms")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
