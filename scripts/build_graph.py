#!/usr/bin/env python3
"""
Izgradnja 3D grafa znanja (mind-mape) iz lokalnih X/Twitter JSON bukmarka.
- Cita sve *.json bukmark fajlove u raw/ (bez menjanja sirovih fajlova)
- Tretira sav tekst iskljucivo kao sirove stringove (bez izvrsavanja koda)
- Deduplikuje po status ID-u / tweet_url i spaja najpotpuniji tekst (note_tweet_text > full_text) i medije
- Rekonstruise viselinijske linkove iz DOM eksporta i izvlaci eksterne domene
- Generise visualizer/data/graph.json sa cvorovima (tweet, topic, domain) i vezama (topic, same-event, similarity)
"""

from __future__ import annotations

import collections
import hashlib
import html
import json
import math
import re
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlparse, urlsplit, urlunsplit

BASE_DIR = Path(__file__).resolve().parent.parent
RAW_DIR = BASE_DIR / "raw"
EXPORTS_DIR = BASE_DIR / "exports"
CONFIG_FILE = BASE_DIR / "config" / "rules.json"
DELETED_URLS_FILE = BASE_DIR / "logs" / "deleted_urls.json"
OUTPUT_FILE = BASE_DIR / "visualizer" / "data" / "graph.json"
FALLBACK_JS_FILE = BASE_DIR / "visualizer" / "data" / "graph_fallback.js"

GALAXY_SPECS: list[dict[str, str]] = [
    {
        "id": "tech",
        "title": "Tech & AI",
        "output": "graph_tech.json",
        "fallback_js": "graph_tech_fallback.js",
        "fallback_global": "__TVTR_TECH_GALAXY_FALLBACK__",
    },
    {
        "id": "zavere",
        "title": "Zavere & Nauka",
        "output": "graph_zavere.json",
        "fallback_js": "graph_zavere_fallback.js",
        "fallback_global": "__TVTR_ZAVERE_GALAXY_FALLBACK__",
    },
    {
        "id": "srbija",
        "title": "Srbija & Politika",
        "output": "graph_srbija.json",
        "fallback_js": "graph_srbija_fallback.js",
        "fallback_global": "__TVTR_SRBIJA_GALAXY_FALLBACK__",
    },
    {
        "id": "random",
        "title": "Random & Zanimljivosti",
        "output": "graph_random.json",
        "fallback_js": "graph_random_fallback.js",
        "fallback_global": "__TVTR_RANDOM_GALAXY_FALLBACK__",
    },
]

GALAXY_NODE_PALETTES: dict[str, dict[str, str]] = {
    "tech": {"primary": "#00f5d4", "secondary": "#a8ff00"},
    "zavere": {"primary": "#b84dff", "secondary": "#00e5c3"},
    "srbija": {"primary": "#38bdf8", "secondary": "#ef4444"},
    "random": {"primary": "#14b8a6", "secondary": "#ff9500"},
}

WEB_EXPORT_FILES: dict[str, Path] = {
    "tech": EXPORTS_DIR / "WEB_BOOKMARKS_TECH.md",
    "srbija": EXPORTS_DIR / "WEB_BOOKMARKS_SRBIJA.md",
    "zavere": EXPORTS_DIR / "WEB_BOOKMARKS_ZAVERE.md",
    "random": EXPORTS_DIR / "WEB_BOOKMARKS_RANDOM.md",
}
MAX_SIM_PER_NEW_WEB_NODE = 4
_LAST_INGEST_REPORT: dict[str, dict[str, Any]] = {}

# ---------------------------------------------------------------------------
# Ćirilica -> Latinica za uparivanje ključnih reči i sličnosti (ne menja originalni tekst)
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
        if ch in CYR_TO_LAT_MAP:
            out.append(CYR_TO_LAT_MAP[ch])
        else:
            out.append(ch)
    return "".join(out).translate(DIACRITIC_FOLD)


# ---------------------------------------------------------------------------
# Kurirane teme (hub čvorovi) sa Neon Turquoise & Lime Green paletom boja
# ---------------------------------------------------------------------------
LIME_TOPIC_IDS = {
    "topic:ai-agenti",
    "topic:mediji-dezinformacije",
    "topic:pravosudje",
    "topic:gak-visegradska",
    "topic:afera-krusik",
    "topic:zvucni-top",
}

CURATED_TOPICS: list[dict[str, Any]] = [
    {
        "id": "topic:ai-llm",
        "label": "AI & LLM",
        "color": "#00f5d4",
        "accent": "turquoise",
        "group": "tech",
        "patterns": [
            r"\bllms?\b", r"\bgpt[-\s]?\d", r"\bclaude\b", r"\bopus\b", r"\bsonnet\b",
            r"\bgemini\b", r"\bdeepseek\b", r"\bglm[-\s]?\d", r"\bmultimodal\b",
            r"\bprompt\b", r"\binference\b", r"\bbenchmark", r"\bartificial intelligence\b",
        ],
        "authors": {"valeriocapraro", "commandcodeai", "babayagatwt", "numes_ai", "opencode", "exm7777"},
    },
    {
        "id": "topic:lokalni-modeli",
        "label": "Lokalni modeli",
        "color": "#14f1d9",
        "accent": "turquoise",
        "group": "tech",
        "patterns": [
            r"\bqwen", r"\bgemma\s*4\b", r"\bgguf\b", r"\bllama\.cpp\b", r"\bollama\b",
            r"\blm\s*studio\b", r"\bvram\b", r"\bnvfp4\b", r"\bfp8\b", r"\bunsloth\b",
            r"\babliterated\b", r"\buncensored\b", r"\bdecensored\b", r"\bbonsai\s*2\b",
            r"\blocal\s+ai\b", r"\blocal\s+model", r"\bfreetoken\b", r"\bopen\s+weight",
            r"\bspeculative\s+decoding\b", r"\bliter?t\b", r"\bq4_k_m\b",
        ],
        "authors": {
            "akasheth_", "deronin_", "huggingmodels", "orcarouter", "0xsero",
            "oluwaphilemon1", "bebuu_ai", "teksedge", "itsharmanjot", "27_bishal", "zazzy_stardust",
        },
    },
    {
        "id": "topic:ai-agenti",
        "label": "AI Agenti & Coding",
        "color": "#a8ff00",
        "accent": "lime",
        "group": "tech",
        "patterns": [
            r"\bjev\b", r"\bclaude\s+code\b", r"\bcodex\b", r"\bopencode\b", r"\bcursor\b",
            r"\bcoding\s+agent", r"\bai\s+agent", r"\bagent\s+harness", r"\bharness",
            r"\bclaude\.md\b", r"\bskills?\b.*\bagent", r"\bolore\b", r"\bobsidian\s+mind\b",
            r"\bleviathan\b", r"\bponytail\b", r"\bvibe\s+coder", r"\btypesafe\.ai\b",
        ],
        "authors": {
            "typesafeai", "0xmovez", "0xcodila", "0x_rody", "socialwithaayan",
            "lavishgupta21", "altryne", "aisearchio", "chshersh", "akshay_pachaar",
            "dankornas", "natebjones", "danielmiessler",
        },
    },
    {
        "id": "topic:github-alati",
        "label": "GitHub & Alati",
        "color": "#00e5cc",
        "accent": "turquoise",
        "group": "tech",
        "patterns": [
            r"\bgithub\.com\b", r"\bopen[- ]source\b", r"\bself[- ]hosted\b",
            r"\banime\.js\b", r"\bupscayl\b", r"\bfirecrawl\b", r"\bmarkitdown\b",
            r"\blangextract\b", r"\blightonocr\b", r"\bkillerpdf\b", r"\bmdflux\b",
            r"\bmarker\b.*\bpdf", r"\bopenvector\b", r"\bcloudflare\b", r"\bhetzner\b",
            r"\bvps\b", r"\bmarginalia\b", r"\bphonebox\b", r"\bundroid\b", r"\btitanium\s+browser\b",
        ],
        "authors": {"githubprojects", "tom_doerr", "juliangarnier", "alternativeto", "mdancho84", "braydenwilmoth"},
    },
    {
        "id": "topic:osint-bezbednost",
        "label": "OSINT & Bezbednost",
        "color": "#26ffe6",
        "accent": "turquoise",
        "group": "tech",
        "patterns": [
            r"\bosint\b", r"\barchive\.org\b", r"\bdigital\s*archives?\b", r"\bsafetycore\b",
            r"\bdegoogle\b", r"\bprivacytools", r"\bawesome\s+privacy\b", r"\bfieldwatch\b",
            r"\bcyber[- ]?attack", r"\bcyber[- ]?offensive", r"\bhackers?\b", r"\bhacktivism\b",
            r"\bsystem\s+prompt\s+leak\b", r"\bprivacy\s+leak", r"\bgeolocation\b",
            r"\belection\s+system\b.*\bhack", r"\bred\s+team",
        ],
        "authors": {"osintnewsletter", "techniquesosint", "maxdeg0", "sans_google", "cr1337", "elder_plinius", "lukolejnik"},
    },
    {
        "id": "topic:izbori-politika",
        "label": "Izbori & Politika",
        "color": "#00d8c8",
        "accent": "turquoise",
        "group": "srbija",
        "patterns": [
            r"\bizbor", r"\bbirac", r"\brik\b", r"\bskupstin", r"\bsns\b", r"\bvucic",
            r"\bbrnab", r"\bnotar", r"\boveritelj", r"\bpotpis", r"\bposlanik",
            r"\bopozicij", r"\brezim", r"\bcrta\b", r"\bsendvicar", r"\bmiting\b",
            r"\bizlaznost", r"\bbirack",
        ],
        "authors": {
            "mojstatisticar", "o_parlament", "crtars", "kuburicao31", "radoholicar",
            "skalikg", "srdjanmil037", "ivanastradner", "dejvas011", "slavicapetrovs1",
        },
    },
    {
        "id": "topic:studenti-protesti",
        "label": "Studenti & Blokade",
        "color": "#14f1d9",
        "accent": "turquoise",
        "group": "srbija",
        "patterns": [
            r"\bstudent", r"\bblokad", r"\bfdu\b", r"\bslavij", r"\bresavsk",
            r"\bprotest", r"\brevolucij", r"\bmedicinskom\s+fakultetu\b",
        ],
        "authors": {"blokada_mfub", "vggsblokada", "studentigm", "intelektualnost", "vanjagator", "tired_pegasus"},
    },
    {
        "id": "topic:mediji-dezinformacije",
        "label": "Mediji & Dezinformacije",
        "color": "#b8ff2c",
        "accent": "lime",
        "group": "zavere",
        "patterns": [
            r"\bbirodi\b", r"\binformer\b", r"\btabloid", r"\bdisinfo", r"\bmisinformation\b",
            r"\bpropagand", r"\bvisegrad24\b", r"\bbot(?:ov|ovsk|s)?\b", r"\bx\s+algorit",
            r"\brts\b", r"\bn1\b", r"\bmedijsk", r"\brage\s+bait\b", r"\bwired\.com\b",
        ],
        "authors": {"birodirs", "osmatracnicars", "mediaintegrity_", "alanrmacleod", "misstessowen", "derjamesjackson", "sonjapernat76"},
    },
    {
        "id": "topic:pravosudje",
        "label": "Pravosuđe & Institucije",
        "color": "#94f500",
        "accent": "lime",
        "group": "srbija",
        "patterns": [
            r"\btuzilastv", r"\bvjt\b", r"\bbia\b", r"\bmup\b", r"\bpolicij",
            r"\bpalat[ae]\s+pravde\b", r"\bpomilovanj", r"\bhapsenj", r"\bkrivicn",
            r"\bustav", r"\bfatf\b", r"\bsloboda\s+za\b", r"\busaid\b", r"\bbirn\b",
        ],
        "authors": {"misamajic", "rodoljubsabic", "ininic", "fight_4_right_s", "birnsrbija", "darinkaimila", "sarah_el_sarag"},
    },
    {
        "id": "topic:gak-visegradska",
        "label": "GAK Višegradska",
        "color": "#76ff03",
        "accent": "lime",
        "group": "srbija",
        "patterns": [
            r"\bvisegradsk", r"\bgak\b", r"\btirsov", r"\bnovkol\b", r"\bporodilist",
        ],
        "authors": set(),
    },
    {
        "id": "topic:afera-krusik",
        "label": "Afera Krušik & Namenska",
        "color": "#a8ff00",
        "accent": "lime",
        "group": "srbija",
        "patterns": [
            r"\bkrusik", r"\bprvi\s+partizan\b", r"\bprvog\s+partizana\b",
            r"\bjugoimport\b", r"\bvojne\s+industrije\b", r"\btrgovci\s+oruzjem\b",
        ],
        "authors": set(),
    },
    {
        "id": "topic:zvucni-top",
        "label": "Zvučni top",
        "color": "#b8ff2c",
        "accent": "lime",
        "group": "srbija",
        "patterns": [
            r"\bzvucn[a-z]*\s+top", r"\b154\s+gradjan", r"\bearsho+t\b", r"\bradio\s+grock",
        ],
        "authors": set(),
    },
    {
        "id": "topic:geopolitika-svet",
        "label": "Geopolitika & Svet",
        "color": "#00e5cc",
        "accent": "turquoise",
        "group": "zavere",
        "patterns": [
            r"\bisrael", r"\bidf\b", r"\biran\b", r"\bdirty\s+bomb\b", r"\brusij",
            r"\brussia", r"\bputin", r"\btramp", r"\btariff", r"\bhedge\s+fund\b",
            r"\bmonopol", r"\bfdc\s+miami\b", r"\bluigi\s+mangione\b", r"\bhyperborea\b",
            r"\bsatellite\s+frequenc", r"\bafd\b", r"\brafinerij", r"\bmossad\b",
        ],
        "authors": {"receipts_lol", "davidgross_man", "realrobdurden", "hyperborea576"},
    },
    {
        "id": "topic:kultura-nauka-razno",
        "label": "Kultura, Nauka & Mimovi",
        "color": "#00d8c8",
        "accent": "turquoise",
        "group": "ostalo",
        "patterns": [
            r"\bspomenik", r"\bjugoslovensk", r"\bustask", r"\bboeing\b",
            r"\bequinox\b", r"\bfourth\s+dimension\b", r"\buniverse\s+in\s+your\s+browser\b",
            r"\bgif(?:ovi)?\b", r"\bmim\b",
        ],
        "authors": {"drugjarni", "sidikat101"},
    },
]

# ---------------------------------------------------------------------------
# Konkretni događaji / priče / alati za `same-event` veze
# ---------------------------------------------------------------------------
CONCRETE_EVENTS: list[dict[str, Any]] = [
    {
        "id": "event:gak-visegradska",
        "label": "GAK Višegradska i potkopavanje Tiršove 2",
        "patterns": [r"\bvisegradsk", r"\bgak\b", r"\btirsov", r"\bnovkol\b", r"\bporodilist.*potkopa|potkopa.*porodilist"],
    },
    {
        "id": "event:zvucni-top",
        "label": "Zvučni top — snimci i istraga 154 građanina",
        "patterns": [r"\bzvucn[a-z]*\s+top", r"\b154\s+gradjan", r"\bearsho+t\b", r"\bradio\s+grock"],
    },
    {
        "id": "event:krusik-namenska",
        "label": "Afera Krušik i Prvi partizan (Namenska industrija)",
        "patterns": [r"\bkrusik", r"\bprvi\s+partizan", r"\bprvog\s+partizana", r"\bvojne\s+industrije"],
    },
    {
        "id": "event:visegrad24-wired",
        "label": "Visegrad24 / WIRED istraga o finansiranju",
        "patterns": [r"\bvisegrad24\b", r"\bderjamesjackson\b", r"\bwired\.com/story/leaked"],
    },
    {
        "id": "event:qwen38-bonsai",
        "label": "Qwen3.8-27B & Bonsai 2 kompresija / lokalno pokretanje",
        "patterns": [r"\bqwen\s*3\.8[-\s\(]*27b\b", r"\bbonsai\s*2\b", r"\b55\.6\s*gb.*\b5\.9\s*gb\b"],
    },
    {
        "id": "event:qwen-image-21",
        "label": "Qwen Image 2.1 Uncensored (4.4GB lokalni image model)",
        "patterns": [r"\bqwen[-\s]+image[-\s]+2\.1\b"],
    },
    {
        "id": "event:jev-harness",
        "label": "Jev Harness & TypeSafe AI ekosistem",
        "patterns": [r"\bjev\b", r"\bjev-ultrafast\b", r"\btypesafe\.ai\b", r"\btypesafeai\b"],
    },
    {
        "id": "event:deepseek-v4-flash",
        "label": "DeepSeek V4 / V4.1 Flash serija",
        "patterns": [r"\bdeepseek[-\s]+v4(?:\.1)?[-\s]+flash\b", r"\bv4-flash-vision-exp\b"],
    },
    {
        "id": "event:glm-53-flash",
        "label": "GLM-5.3-Flash Uncensored (NVFP4 / FP8)",
        "patterns": [r"\bglm[-\s]*5\.3[-\s]*flash\b"],
    },
    {
        "id": "event:gpt6-astra",
        "label": "GPT-6 Astra / Sol curenje i demoi",
        "patterns": [r"\bgpt[-\s]*6\s+astra\b", r"\bgpt[-\s]*6\s+sol\b"],
    },
    {
        "id": "event:gemma4-local",
        "label": "Gemma 4 lokalno pokretanje (GGUF & LiteRT)",
        "patterns": [r"\bgemma[-\s]*4\b"],
    },
    {
        "id": "event:claude-opus-55",
        "label": "Claude Opus 5.5 eksperimenti",
        "patterns": [r"\bopus\s+5\.5\b"],
    },
    {
        "id": "event:notari-potpisi",
        "label": "Notari i overa potpisa za izborne liste",
        "patterns": [r"\bnotar", r"\boveritelj", r"\b1519\s+potpisa\b"],
    },
    {
        "id": "event:izborna-forenzika-rik",
        "label": "Izborna forenzika i otvaranje RIK podataka",
        "patterns": [
            r"\bizborna\s+forenzika\b", r"\belection\s+forensics\b",
            r"\brik\s+objavljuje\b", r"\brik\.parlament\.gov\.rs\b",
            r"\bmonte\s+carlo\b.*\bizborn", r"\bizborise2026\b",
        ],
    },
    {
        "id": "event:birodi-monitoring",
        "label": "BIRODI monitoring televizija i Informer TV",
        "patterns": [r"\bbirodi\.rs\b", r"\b257\s+sati\s+promocije\b", r"\bkvanti[a-z]*\s+analiz[a-z]*\s+pojavljivanja\b"],
    },
    {
        "id": "event:bot-mreze-x-algoritam",
        "label": "Analiza SNS bot mreže i X algoritma",
        "patterns": [
            r"\bx\s+algorit", r"\bmreza\s+posle\s+izbora\b",
            r"\bstare\s+naloge\s+koji\s+su\s+se\s+iznenada\b",
            r"\bmajka\s+svih\s+botova\b", r"\bsns\s+bot\s+se\s+nalazi\b",
        ],
    },
    {
        "id": "event:archive-org-video",
        "label": "Internet Archive (archive.org) pretraga videa i TV arhive",
        "patterns": [r"\barchive\.org\b", r"\bremoved\s+by\s+youtube\b.*\barchive\b"],
    },
    {
        "id": "event:pdf-markdown-ai",
        "label": "Alati za ekstrakciju PDF/dokumenata u Markdown (Marker, MarkItDown, LightOnOCR)",
        "patterns": [r"\bmarkitdown\b", r"\blangextract\b", r"\blightonocr\b", r"\bmdflux\b", r"\bmarker\s+beats\s+mineru\b", r"\bkillerpdf\b"],
    },
    {
        "id": "event:android-privacy-safetycore",
        "label": "Android privatnost, SafetyCore i zaštita od nadzora",
        "patterns": [r"\bsafetycore\b", r"\bfieldwatch\b", r"\bprivacytools\.io\b", r"\bawesome\s+privacy\b"],
    },
    {
        "id": "event:opengym-selfhosted",
        "label": "Open-source self-hosted Gym Tracker (openGym)",
        "patterns": [r"\bopengym\b", r"\bopen-source\s+gym\s+tracker\b"],
    },
]

# Kurirani važni domeni (čak i ako imaju 1 pojavljivanje, zaslužuju čvor domena ako su značajni izvori)
CURATED_NOTABLE_DOMAINS = {
    "github.com",
    "github.io",
    "huggingface.co",
    "archive.org",
    "wired.com",
    "birodi.rs",
    "crta.rs",
    "rik.parlament.gov.rs",
    "cloudflare.com",
    "ollama.com",
    "typesafe.ai",
    "osintnewsletter.com",
    "orcarouter.ai",
    "privacytools.io",
    "lmstudio.ai",
    "hetzner.com",
}

DOMAIN_ALIASES = {
    "hf.co": "huggingface.co",
    "www.github.com": "github.com",
    "gist.github.com": "github.com",
    "blog.cloudflare.com": "cloudflare.com",
    "try.cloudflare.com": "cloudflare.com",
    "workers.cloudflare.com": "cloudflare.com",
    "donacije.crta.rs": "crta.rs",
    "console.typesafe.ai": "typesafe.ai",
}

IGNORED_DOMAINS = {
    "t.co",
    "x.com",
    "twitter.com",
    "pic.x.com",
    "pic.twitter.com",
    "pbs.twimg.com",
    "video.twimg.com",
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
    # Engleski
    "this", "that", "these", "those", "with", "from", "your", "have", "just",
    "into", "more", "than", "what", "when", "where", "which", "while", "will",
    "would", "could", "should", "about", "after", "before", "there", "their",
    "they", "them", "then", "some", "such", "only", "also", "very", "most",
    "make", "made", "makes", "using", "used", "uses", "like", "good", "best",
    "free", "open", "need", "needs", "want", "even", "still", "over", "under",
    "every", "other", "first", "last", "been", "were", "here", "does", "dont",
    "cant", "without", "built", "build", "runs", "running", "work", "works",
    "http", "https", "status", "video", "photo",
}


def normalize_tweet_url(raw_url: str) -> str:
    u = str(raw_url or "").strip()
    if not u:
        return ""
    u = re.sub(r"^https?://(?:www\.)?twitter\.com/", "https://x.com/", u, flags=re.IGNORECASE)
    u = u.split("?")[0].rstrip("/")
    return u


def extract_status_id(url: str) -> str:
    m = re.search(r"/status/(\d+)", url)
    return m.group(1) if m else url


def reconstruct_dom_links(raw_text: str) -> str:
    """
    Spaja linkove koje je X DOM skraper prelomio u 2 ili 3 reda sa '…' na kraju:
      https://\\ndomain.com/path1\\npath2\\n…  -> https://domain.com/path1path2
      https://\\ndomain.com/path               -> https://domain.com/path
    """
    txt = html.unescape(str(raw_text or "")).replace("\r\n", "\n").replace("\r", "\n")

    # Slucaj 1: 3 preloma sa elipsom na kraju
    txt = re.sub(
        r"(https?://)[ \t]*\n([^\s\n]+)\n([^\s\n…]+)\n…",
        r"\1\2\3",
        txt,
    )
    # Slucaj 2: 2 preloma sa elipsom na kraju
    txt = re.sub(
        r"(https?://)[ \t]*\n([^\s\n…]+)\n…",
        r"\1\2",
        txt,
    )
    # Slucaj 3: protokol u posebnom redu ispred domena (npr. http://\narchive.org ili https://\ngithub.com/...)
    txt = re.sub(
        r"(https?://)[ \t]*\n([A-Za-z0-9][^\s\n]*)",
        lambda m: m.group(1) + m.group(2).rstrip(".,;:!?"),
        txt,
    )
    # Slucaj 4: jednoredni razmak unutar DOM linka sa elipsom (npr. https:// github.com/foo/ba r …)
    def _join_inline_broken_url(match: re.Match[str]) -> str:
        proto = match.group(1)
        part1 = match.group(2)
        part2 = match.group(3) or ""
        return f"{proto}{part1}{part2}"

    txt = re.sub(
        r"(https?://)\s+([A-Za-z0-9][^\s]+?)(?:\s+([^\s…]+))?\s+…",
        _join_inline_broken_url,
        txt,
    )
    txt = re.sub(r"(https?://)\s+([A-Za-z0-9][^\s]+)", r"\1\2", txt)

    # Uredi usamljene @mention redove nastale iz DOM spanova
    txt = re.sub(r"\n(@[A-Za-z0-9_]+)\n([.,:;!?])", r" \1\2", txt)
    txt = re.sub(r"\n{3,}", "\n\n", txt)
    return txt.strip()


def extract_external_urls(text: str) -> list[str]:
    urls: list[str] = []
    seen: set[str] = set()

    for m in re.finditer(r"https?://[^\s\)\]>\"'<]+", text):
        u = m.group(0).rstrip(".,;:!?)…")
        try:
            host = (urlparse(u).hostname or "").lower()
        except ValueError:
            continue
        if not host or host in IGNORED_DOMAINS:
            continue
        if u not in seen:
            seen.add(u)
            urls.append(u)

    # Uhvati i ciste bare domene/putanje ako nemaju protokol
    for m in re.finditer(
        r"(?<![/@\w])([a-z0-9-]+(?:\.[a-z0-9-]+)*\.(?:com|org|rs|io|ai|dev|net|co|app|me))(/[^\s\)\]>\"'<.,;:]*)?",
        text,
        flags=re.IGNORECASE,
    ):
        host = m.group(1).lower()
        path = (m.group(2) or "").rstrip(".,;:!?)…")
        if host in IGNORED_DOMAINS or host.endswith(".twimg.com"):
            continue
        candidate = f"https://{host}{path}"
        if all(host not in existing.lower() or (path and path not in existing) for existing in urls):
            if candidate not in seen:
                seen.add(candidate)
                urls.append(candidate)

    return urls


def normalize_domain(url: str) -> str:
    try:
        host = (urlparse(url).hostname or "").lower()
    except ValueError:
        return ""
    if host.startswith("www."):
        host = host[4:]
    if host in DOMAIN_ALIASES:
        return DOMAIN_ALIASES[host]
    if host.endswith(".github.io"):
        return "github.io"
    if host.endswith(".osintnewsletter.com"):
        return "osintnewsletter.com"
    return host


def normalize_media_url(raw_media_url: str) -> tuple[str, str]:
    """Vraća (canonical_key, clean_url) da se izbegnu duplikati ?format=jpg&name=small i .jpg."""
    u = str(raw_media_url or "").strip()
    if not u or not u.startswith(("http://", "https://")):
        return "", ""
    m = re.match(r"^https?://pbs\.twimg\.com/media/([A-Za-z0-9_-]+)(?:\.([a-zA-Z0-9]+))?", u)
    if m:
        asset_id = m.group(1)
        ext = m.group(2)
        if not ext:
            fmt = re.search(r"[?&]format=([a-zA-Z0-9]+)", u)
            ext = fmt.group(1) if fmt else "jpg"
        clean = f"https://pbs.twimg.com/media/{asset_id}.{ext}"
        return f"media:{asset_id}", clean

    base = u.split("?")[0]
    return base, u


def extract_media_from_record(row: dict[str, Any]) -> list[str]:
    found: list[str] = []
    for mu in row.get("media_urls") or []:
        if isinstance(mu, str) and mu.strip():
            found.append(mu.strip())

    for em in row.get("extended_media") or []:
        if not isinstance(em, dict):
            continue
        m_https = str(em.get("media_url_https") or "").strip()
        if m_https:
            found.append(m_https)
    return found


def clean_title(text: str, screen_name: str, has_media: bool, max_len: int = 70) -> str:
    cleaned = re.sub(r"https?://t\.co/\S+", "", text)
    cleaned = re.sub(r"https?://\S+", "", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" -–—•|>:\n\t")
    if not cleaned:
        suffix = " (medij)" if has_media else ""
        return f"Objava @{screen_name}{suffix}"
    if len(cleaned) <= max_len:
        return cleaned
    cut = cleaned[: max_len - 1].rsplit(" ", 1)[0]
    if len(cut) < max_len // 2:
        cut = cleaned[: max_len - 1]
    return cut.rstrip(".,;:- ") + "…"


def format_date(iso_str: str) -> str:
    s = str(iso_str or "").strip()
    if not s:
        return ""
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        return dt.strftime("%Y-%m-%d %H:%M")
    except ValueError:
        return s[:16]


def discover_bookmark_json_files() -> list[Path]:
    files: list[Path] = []
    if RAW_DIR.is_dir():
        files.extend(sorted(RAW_DIR.glob("*.json")))
    if EXPORTS_DIR.is_dir():
        files.extend(sorted(EXPORTS_DIR.glob("*.json")))
    return files


def extract_records_from_json(data: Any) -> list[dict[str, Any]]:
    if isinstance(data, list):
        return [x for x in data if isinstance(x, dict)]
    if isinstance(data, dict):
        for key in ("bookmarks", "items", "tweets", "data"):
            if isinstance(data.get(key), list):
                return [x for x in data[key] if isinstance(x, dict)]
    return []


def score_text_candidate(text: str) -> tuple[int, int]:
    """Broj ne-t.co karaktera i broj pravih eksternih linkova."""
    without_tco = re.sub(r"https?://t\.co/\S+", "", text).strip()
    ext_count = len(extract_external_urls(text))
    return (len(without_tco), ext_count)


def _load_deleted_url_keys() -> set[str]:
    """Ucitava trajno obrisane URL-ove iz logs/deleted_urls.json kao normalizovane kljuceve."""
    if not DELETED_URLS_FILE.is_file():
        return set()
    try:
        raw = json.loads(DELETED_URLS_FILE.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return set()

    if isinstance(raw, list):
        urls = [u for u in raw if isinstance(u, str)]
    elif isinstance(raw, dict) and isinstance(raw.get("urls"), list):
        urls = [u for u in raw["urls"] if isinstance(u, str)]
    else:
        return set()

    keys: set[str] = set()
    for u in urls:
        _, dkey = _normalize_web_url(u)
        if dkey:
            keys.add(dkey)
        ntu = normalize_tweet_url(u)
        if ntu:
            keys.add(ntu.lower())
    return keys


def load_and_merge_bookmarks() -> tuple[list[dict[str, Any]], list[dict[str, Any]], int]:
    deleted_keys = _load_deleted_url_keys()
    json_files = discover_bookmark_json_files()
    by_id: dict[str, dict[str, Any]] = {}
    source_files_info: list[dict[str, Any]] = []
    total_source_bytes = 0

    print(f"[1/3] Pronadjeno ulaznih JSON fajlova: {len(json_files)}")

    for idx, jf in enumerate(json_files, 1):
        try:
            file_bytes = jf.stat().st_size
            raw_text_content = jf.read_text(encoding="utf-8-sig")
            raw_data = json.loads(raw_text_content)
        except (OSError, json.JSONDecodeError) as exc:
            print(f"  [!] Preskacem neispravan JSON {jf}: {exc}", file=sys.stderr)
            continue

        rows = extract_records_from_json(raw_data)
        rel_path = str(jf.relative_to(BASE_DIR))
        total_source_bytes += file_bytes
        file_mb = file_bytes / (1024 * 1024)
        source_files_info.append({
            "path": rel_path,
            "bytes": file_bytes,
            "mb": round(file_mb, 4),
            "records": len(rows),
        })
        print(f"  • [{idx}/{len(json_files)}] {rel_path} — {file_mb:.3f} MB ({file_bytes:,} B), {len(rows)} zapisa")

        for row in rows:
            url = normalize_tweet_url(str(row.get("tweet_url") or row.get("url") or ""))
            if not url:
                continue
            _, url_dkey = _normalize_web_url(url)
            if (url_dkey and url_dkey in deleted_keys) or url.lower() in deleted_keys:
                continue
            sid = extract_status_id(url)

            screen_name = str(row.get("screen_name") or row.get("username") or "").strip().lstrip("@")
            name = str(row.get("name") or row.get("author_name") or "").strip()
            tweeted_at = str(row.get("tweeted_at") or row.get("created_at") or "").strip()
            bookmark_date = str(row.get("bookmark_date") or "").strip()
            avatar = str(row.get("profile_image_url_https") or "").strip()

            raw_note = str(row.get("note_tweet_text") or "").strip()
            raw_full = str(row.get("full_text") or row.get("text") or "").strip()
            note_clean = reconstruct_dom_links(raw_note) if raw_note else ""
            full_clean = reconstruct_dom_links(raw_full) if raw_full else ""

            # Prioritet ima note_tweet_text kada postoji, osim ako drugi izvor ima duži pun tekst
            preferred = note_clean if note_clean else full_clean

            media_candidates = extract_media_from_record(row)

            if sid not in by_id:
                by_id[sid] = {
                    "status_id": sid,
                    "tweet_url": url,
                    "screen_name": screen_name,
                    "name": name or screen_name,
                    "tweeted_at": tweeted_at,
                    "bookmark_date": bookmark_date,
                    "avatar": avatar,
                    "note_text": note_clean,
                    "full_text": full_clean,
                    "best_text": preferred,
                    "all_texts": [t for t in (note_clean, full_clean) if t],
                    "media_map": {},
                }
            else:
                cur = by_id[sid]
                if screen_name and not cur["screen_name"]:
                    cur["screen_name"] = screen_name
                if name and (not cur["name"] or cur["name"] == cur["screen_name"]):
                    cur["name"] = name
                if tweeted_at and not cur["tweeted_at"]:
                    cur["tweeted_at"] = tweeted_at
                if bookmark_date and not cur["bookmark_date"]:
                    cur["bookmark_date"] = bookmark_date
                if avatar and not cur["avatar"]:
                    cur["avatar"] = avatar

                if note_clean:
                    if not cur["note_text"] or score_text_candidate(note_clean) > score_text_candidate(cur["note_text"]):
                        cur["note_text"] = note_clean
                    cur["all_texts"].append(note_clean)
                if full_clean:
                    if not cur["full_text"] or score_text_candidate(full_clean) > score_text_candidate(cur["full_text"]):
                        cur["full_text"] = full_clean
                    cur["all_texts"].append(full_clean)

            cur_media = by_id[sid]["media_map"]
            for m_url in media_candidates:
                m_key, m_clean = normalize_media_url(m_url)
                if m_key and m_key not in cur_media:
                    cur_media[m_key] = m_clean

    # Izaberi najbolji tekst i spoji sve eksterne linkove iz svih verzija
    records: list[dict[str, Any]] = []
    for sid, rec in by_id.items():
        nt = rec["note_text"]
        ft = rec["full_text"]
        if nt and ft:
            # Ako full_text iz DOM eksporta ima proširene prave linkove a iste je sadržine kao note_tweet_text sa t.co, uzmi bolji
            nt_score = score_text_candidate(nt)
            ft_score = score_text_candidate(ft)
            if ft_score[0] >= nt_score[0] - 8 and ft_score[1] > nt_score[1]:
                chosen_text = ft
            else:
                chosen_text = nt
        else:
            chosen_text = nt or ft or ""

        ext_urls: list[str] = []
        seen_ext: set[str] = set()
        for candidate_txt in [chosen_text] + rec["all_texts"]:
            for u in extract_external_urls(candidate_txt):
                if u not in seen_ext:
                    seen_ext.add(u)
                    ext_urls.append(u)

        # Ako izabrani tekst ima samo jedan t.co link na kraju a znamo pravi eksterni URL, očisti suvišni t.co
        display_text = chosen_text
        if ext_urls:
            display_text = re.sub(r"\s*https?://t\.co/\S+", "", display_text).strip()

        media_list = list(rec["media_map"].values())
        records.append({
            "status_id": sid,
            "tweet_url": rec["tweet_url"],
            "screen_name": rec["screen_name"] or "unknown",
            "name": rec["name"] or rec["screen_name"] or "Unknown",
            "tweeted_at": rec["tweeted_at"],
            "bookmark_date": rec["bookmark_date"],
            "date": format_date(rec["tweeted_at"] or rec["bookmark_date"]),
            "avatar": rec["avatar"],
            "text": display_text,
            "external_urls": ext_urls,
            "media": media_list,
        })

    records.sort(key=lambda r: (r["tweeted_at"] or r["bookmark_date"], r["status_id"]), reverse=True)
    total_mb = total_source_bytes / (1024 * 1024)
    print(
        f"  -> Ukupno ulaznih podataka: {total_mb:.3f} MB ({total_source_bytes:,} B) | "
        f"Deduplikovano jedinstvenih tvitova: {len(records)}"
    )
    return records, source_files_info, total_source_bytes


def extract_hashtags(text: str) -> list[str]:
    raw_tags = re.findall(r"(?<!\w)#([A-Za-z0-9_\u00C0-\u024F\u0400-\u04FF]{2,32})", text)
    out: list[str] = []
    seen: set[str] = set()
    for t in raw_tags:
        if t.isdigit():
            continue
        low = fold_for_match(t)
        if low not in seen:
            seen.add(low)
            out.append(f"#{t}")
    return out


def extract_keywords_set(text: str, handle: str) -> set[str]:
    folded = fold_for_match(re.sub(r"https?://\S+", " ", text))
    tokens = re.findall(r"[a-z0-9_]{4,}", folded)
    out: set[str] = set()
    for tok in tokens:
        if tok.isdigit() or tok in STOPWORDS:
            continue
        # Blaga normalizacija padeža za srpske reči >= 6 slova
        stem = tok[:7] if len(tok) >= 8 else (tok[:6] if len(tok) >= 7 else tok)
        out.add(stem)
    if handle and handle != "unknown":
        out.add(f"author:{handle.lower()}")
    # Izvuci @mentions kao entitete
    for m in re.findall(r"@([a-z0-9_]{3,})", folded):
        out.add(f"mention:{m}")
    return out


def _build_graph_payload(
    nodes: list[dict[str, Any]],
    links: list[dict[str, Any]],
    source_files_info: list[dict[str, Any]],
    source_bytes: int,
    events_detected: int,
    elapsed_sec: float,
    galaxy_id: str = "all",
    galaxy_title: str = "Sve X objave",
) -> dict[str, Any]:
    """Sastavlja konačni JSON payload grafa sa svim meta podacima i brojačima."""
    node_counts = collections.Counter(n["type"] for n in nodes)
    link_counts = collections.Counter(l["type"] for l in links)
    item_count = node_counts["tweet"] + node_counts["bookmark"]
    return {
        "meta": {
            "galaxy_id": galaxy_id,
            "galaxy_title": galaxy_title,
            "theme": galaxy_id if galaxy_id in GALAXY_NODE_PALETTES else "tech",
            "generated_at": datetime.now().isoformat(timespec="seconds"),
            "generation_ms": round(elapsed_sec * 1000, 1),
            "generation_seconds": round(elapsed_sec, 4),
            "source_bytes": source_bytes,
            "source_mb": round(source_bytes / (1024 * 1024), 4),
            "graph_bytes": 0,
            "graph_mb": 0.0,
            "node_count": len(nodes),
            "link_count": len(links),
            "source_files": [f["path"] for f in source_files_info],
            "source_files_detail": source_files_info,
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


def _load_rules_classification_data() -> tuple[dict[str, str], dict[str, list[re.Pattern[str]]]]:
    author_category: dict[str, str] = {}
    keyword_patterns: dict[str, list[re.Pattern[str]]] = {"srbija": [], "zavere": [], "tech": []}
    if not CONFIG_FILE.is_file():
        return author_category, keyword_patterns
    try:
        rules_raw = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        for cat in ("srbija", "zavere", "tech", "quarantine"):
            sec = rules_raw.get(cat) or {}
            for a in sec.get("authors") or []:
                handle = str(a).strip().lstrip("@").lower()
                if handle:
                    author_category[handle] = cat
            if cat in keyword_patterns:
                for kw in sec.get("keywords") or []:
                    clean = str(kw).strip()
                    if not clean:
                        continue
                    folded = fold_for_match(clean)
                    esc = re.escape(folded)
                    pat = re.compile(rf"(?i)\b{esc}\b" if len(folded) <= 4 and folded[-1].isalnum() else rf"(?i)\b{esc}")
                    keyword_patterns[cat].append(pat)
    except (OSError, json.JSONDecodeError):
        pass
    return author_category, keyword_patterns


def _classify_tweet_galaxy(
    tw: dict[str, Any],
    primary_topic: dict[str, Any],
    author_category: dict[str, str],
    keyword_patterns: dict[str, list[re.Pattern[str]]],
) -> str:
    grp = primary_topic["group"]
    if grp in ("tech", "srbija", "zavere"):
        return grp

    handle_low = tw["screen_name"].lower()
    cat_author = author_category.get(handle_low, "")
    if cat_author in ("srbija", "tech", "zavere"):
        return cat_author
    if cat_author == "quarantine":
        return "zavere"

    folded = fold_for_match(tw["text"] + " " + " ".join(tw["external_urls"]))
    scores = {
        cat: sum(1 for rx in pats if rx.search(folded))
        for cat, pats in keyword_patterns.items()
    }
    best_cat = max(scores, key=lambda k: scores[k])
    if scores[best_cat] > 0:
        return best_cat
    return "zavere"


def _merge_web_zavere_into_graph(
    nodes: list[dict[str, Any]],
    links: list[dict[str, Any]],
    source_files_info: list[dict[str, Any]],
    source_bytes: int,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]], int, int]:
    """Ako u radnom folderu postoji MASTER_*.md (npr. MASTER_02_TEORIJE_ZAVERA_I_KULTURA.md), spaja web bukmarke u zavere graf."""
    try:
        import build_web_galaxy  # type: ignore[import-not-found]
    except ImportError:
        try:
            from scripts import build_web_galaxy  # type: ignore[import-not-found]
        except ImportError:
            return nodes, links, source_files_info, source_bytes, 0

    web_sources, input_err = build_web_galaxy.discover_source_files(None)
    if input_err or not web_sources:
        return nodes, links, source_files_info, source_bytes, 0

    web_payload, exit_code = build_web_galaxy.build_graph(None)
    if exit_code != 0 or not web_payload.get("nodes"):
        return nodes, links, source_files_info, source_bytes, 0

    web_meta = web_payload["meta"]
    merged_sources = list(source_files_info) + list(web_meta.get("source_files_detail") or [])
    merged_bytes = source_bytes + int(web_meta.get("source_bytes") or 0)
    extra_events = int((web_meta.get("counts") or {}).get("events_detected") or 0)

    deleted_keys = _load_deleted_url_keys()
    blocked_web_ids: set[str] = set()
    nodes_by_id: dict[str, dict[str, Any]] = {n["id"]: n for n in nodes}
    for wn in web_payload["nodes"]:
        nid = wn["id"]
        if wn.get("type") == "bookmark" and wn.get("url"):
            _, dkey = _normalize_web_url(wn["url"])
            if dkey and dkey in deleted_keys:
                blocked_web_ids.add(nid)
                continue
        if nid not in nodes_by_id:
            nodes_by_id[nid] = wn
        elif wn.get("type") in ("topic", "domain"):
            existing = nodes_by_id[nid]
            existing["count"] = int(existing.get("count") or 0) + int(wn.get("count") or 0)
            existing["val"] = 12.0 + math.sqrt(existing["count"]) * 3.2 if existing["type"] == "topic" else 6.5 + math.sqrt(existing["count"]) * 2.4

    merged_nodes = list(nodes_by_id.values())
    filtered_web_links = [
        l for l in (web_payload.get("links") or [])
        if l.get("source") not in blocked_web_ids and l.get("target") not in blocked_web_ids
    ]
    merged_links = list(links) + filtered_web_links
    return merged_nodes, merged_links, merged_sources, merged_bytes, extra_events


WEB_URL_NOISE_TOKENS = {
    "html", "htm", "php", "aspx", "jsp", "index", "watch", "view", "page",
    "post", "article", "wiki", "blog", "news", "docs", "home", "item",
    "detail", "details", "default", "search", "category", "thread", "story",
}

WEB_DOMAIN_EXTRA_ALIASES = {
    "youtu.be": "youtube.com",
    "m.youtube.com": "youtube.com",
    "music.youtube.com": "youtube.com",
    "youtube-nocookie.com": "youtube.com",
    "old.reddit.com": "reddit.com",
    "np.reddit.com": "reddit.com",
    "m.facebook.com": "facebook.com",
    "mbasic.facebook.com": "facebook.com",
}

RANDOM_HIGHLIGHT_SLUGS = {"video", "muzika", "za-nimljivo", "zanimljivo", "ai", "nauka"}
RANDOM_BASE_COLORS = ("#14b8a6", "#0ea5a4", "#38bdf8")
RANDOM_HIGHLIGHT_COLORS = ("#ff6b00", "#ff9500")


def _is_valid_http_url(raw_url: str) -> bool:
    u = str(raw_url or "").strip()
    if not u or any(ch.isspace() for ch in u):
        return False
    try:
        parsed = urlsplit(u)
    except ValueError:
        return False
    return parsed.scheme.lower() in ("http", "https") and bool(parsed.netloc) and bool(parsed.hostname)


def _extract_youtube_video_id(url: str) -> str:
    try:
        parsed = urlsplit(url)
    except ValueError:
        return ""
    host = (parsed.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]

    vid = ""
    if host == "youtu.be":
        vid = parsed.path.strip("/").split("/")[0]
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


def _normalize_web_url(raw_url: str) -> tuple[str, str]:
    """
    Validira http/https i vraca (canonical_url, dedup_key).
    Normalizuje www., zavrsni /, utm_*, fbclid i prazne/tracking fragmente.
    """
    u = str(raw_url or "").strip()
    if not _is_valid_http_url(u):
        return "", ""

    parsed = urlsplit(u)
    scheme = parsed.scheme.lower()
    hostname = (parsed.hostname or "").lower()
    port = parsed.port

    filtered_q = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=True)
        if not k.lower().startswith("utm_") and k.lower() != "fbclid"
    ]
    clean_query = urlencode(filtered_q, doseq=True)
    clean_path = parsed.path.rstrip("/")

    frag = parsed.fragment.strip()
    if not frag or frag.lower().startswith(("utm_", "fbclid", ":~:text=")):
        clean_frag = ""
    else:
        clean_frag = frag

    if port and ((scheme == "http" and port == 80) or (scheme == "https" and port == 443)):
        canonical_netloc = hostname
    elif port:
        canonical_netloc = f"{hostname}:{port}"
    else:
        canonical_netloc = hostname

    canonical_url = urlunsplit((scheme, canonical_netloc, clean_path, clean_query, clean_frag))

    yt_id = _extract_youtube_video_id(canonical_url)
    if yt_id:
        return canonical_url, f"yt:{yt_id}"

    dedup_host = hostname[4:] if hostname.startswith("www.") else hostname
    if dedup_host in ("twitter.com", "mobile.twitter.com"):
        dedup_host = "x.com"
    sorted_q = urlencode(sorted(filtered_q), doseq=True)
    dedup_key = f"{dedup_host}{clean_path}"
    if sorted_q:
        dedup_key = f"{dedup_key}?{sorted_q}"
    return canonical_url, dedup_key


def _normalize_web_domain(url: str) -> str:
    try:
        host = (urlsplit(url).hostname or "").lower()
    except ValueError:
        return ""
    if not host:
        return ""
    if host.startswith("www."):
        host = host[4:]
    if host in WEB_DOMAIN_EXTRA_ALIASES:
        return WEB_DOMAIN_EXTRA_ALIASES[host]
    if host in DOMAIN_ALIASES:
        return DOMAIN_ALIASES[host]
    if host.endswith(".wikipedia.org"):
        return "wikipedia.org"
    if host.endswith(".github.io"):
        return "github.io"
    if host.endswith(".osintnewsletter.com"):
        return "osintnewsletter.com"
    return host


def _extract_md_link_and_folder(line: str) -> tuple[str, str, str] | None:
    """
    Bezbedno parsira `- [Naslov](URL) — folder: <naziv_foldera>` kao sirove stringove.
    Podrzava balansirane zagrade u URL-u, escapovane zagrade u naslovu i fallback na 'Ostalo'.
    """
    stripped = re.sub(r"^\s*(?:[-*+]|\d+[.)])\s+", "", line)
    if not stripped.startswith("["):
        return None

    i = 1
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

    raw_title = (
        stripped[1 : i - 1]
        .replace("\\[", "[")
        .replace("\\]", "]")
        .replace("\\\\", "\\")
        .strip()
    )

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
        # Fallback za URL-ove sa nebalansiranom zagradom (npr. #:~:text=...(110m...)
        tail = stripped[i + 1 :]
        m_unbal = re.search(r"\)\s*(?:—|–|--|-)\s*folder\s*:\s*(.+)$", tail, flags=re.IGNORECASE)
        if m_unbal:
            raw_url_part = tail[: m_unbal.start()].strip()
            rest = tail[m_unbal.start() + 1 :].strip()
        elif tail.endswith(")"):
            raw_url_part = tail[:-1].strip()
            rest = ""
        else:
            return None
    else:
        raw_url_part = stripped[i + 1 : j - 1].strip()
        rest = stripped[j:].strip()

    raw_url = re.split(r"""\s+(?=["'])""", raw_url_part, maxsplit=1)[0].strip()
    if raw_url.startswith("<") and raw_url.endswith(">"):
        raw_url = raw_url[1:-1].strip()

    folder = "Ostalo"
    m_folder = re.match(r"^(?:—|–|--|-)\s*folder\s*:\s*(.+)$", rest, flags=re.IGNORECASE)
    if m_folder:
        cand_folder = m_folder.group(1).strip()
        if cand_folder:
            folder = cand_folder

    return raw_title, raw_url, folder


def _load_web_bookmarks_md(md_path: Path) -> list[dict[str, Any]]:
    """Ucitava web bukmarke iz exports/WEB_BOOKMARKS_*.md iskljucivo kao sirove stringove."""
    if not md_path.is_file():
        return []

    raw_content = md_path.read_text(encoding="utf-8-sig")
    items: list[dict[str, Any]] = []
    in_code_fence = False

    for raw_line in raw_content.splitlines():
        line = raw_line.rstrip("\r\n")
        stripped = line.strip()
        if stripped.startswith("```"):
            in_code_fence = not in_code_fence
            continue
        if in_code_fence or not stripped or stripped.startswith("#"):
            continue

        parsed = _extract_md_link_and_folder(line)
        if not parsed:
            continue

        raw_title, raw_url, folder_name = parsed
        canonical_url, dedup_key = _normalize_web_url(raw_url)
        if not canonical_url or not dedup_key:
            continue

        yt_id = _extract_youtube_video_id(canonical_url)
        media = [f"https://i.ytimg.com/vi/{yt_id}/hqdefault.jpg"] if yt_id else []
        title_clean = re.sub(r"\s+", " ", raw_title).strip()
        if not title_clean:
            title_clean = _normalize_web_domain(canonical_url) or "Web bookmark"

        items.append({
            "title": title_clean,
            "url": canonical_url,
            "dedup_key": dedup_key,
            "folder": folder_name,
            "media": media,
        })

    return items


def _clean_web_title(raw_title: str, url: str, max_len: int = 70) -> str:
    txt = re.sub(r"\s+", " ", str(raw_title or "")).strip(" -–—•|>:\n\t")
    if not txt:
        txt = _normalize_web_domain(url) or "Web bookmark"
    if len(txt) <= max_len:
        return txt
    cut = txt[: max_len - 1].rsplit(" ", 1)[0]
    if len(cut) < max_len // 2:
        cut = txt[: max_len - 1]
    return cut.rstrip(".,;:- ") + "…"


def _extract_web_keywords_set(title: str, url: str) -> set[str]:
    try:
        parsed = urlsplit(url)
        url_surface = f"{parsed.path} {parsed.query}"
    except ValueError:
        url_surface = ""
    folded = fold_for_match(f"{title} {url_surface}")
    tokens = re.findall(r"[a-z0-9_]{4,}", folded)
    out: set[str] = set()
    for tok in tokens:
        if tok.isdigit() or tok in STOPWORDS or tok in WEB_URL_NOISE_TOKENS:
            continue
        stem = tok[:7] if len(tok) >= 8 else (tok[:6] if len(tok) >= 7 else tok)
        out.add(stem)
    return out


def _resolve_web_folder_topic(
    folder_name: str,
    galaxy_id: str,
    existing_topics_by_id: dict[str, dict[str, Any]],
    existing_topics_by_fold: dict[str, dict[str, Any]],
    new_folder_idx: int,
) -> tuple[dict[str, Any], bool]:
    """Vraca (topic_node_dict, is_new). Ponovo koristi postojece hubove ako se poklapaju."""
    cleaned = re.sub(r"\s+", " ", str(folder_name or "")).strip() or "Ostalo"
    folded = re.sub(r"[^a-z0-9]+", " ", fold_for_match(cleaned)).strip()
    slug = re.sub(r"[^a-z0-9]+", "-", folded).strip("-") or "ostalo"

    # 1. Direktno podudaranje sa postojecim topic hubovima (ukljucujuci topic:folder-* u zavere)
    if folded in existing_topics_by_fold:
        return existing_topics_by_fold[folded], False
    for cand_id in (f"topic:{slug}", f"topic:folder-{slug}"):
        if cand_id in existing_topics_by_id:
            return existing_topics_by_id[cand_id], False
    if galaxy_id == "tech" and slug == "ai" and "topic:ai-llm" in existing_topics_by_id:
        return existing_topics_by_id["topic:ai-llm"], False

    # 2. Novi folder hub sa kohezivnom neon paletom za galaksiju
    display_label = cleaned
    if display_label == display_label.lower() and len(display_label) > 1:
        display_label = display_label[0].upper() + display_label[1:]

    if galaxy_id == "random":
        is_highlight = slug in RANDOM_HIGHLIGHT_SLUGS
        color = (
            RANDOM_HIGHLIGHT_COLORS[new_folder_idx % len(RANDOM_HIGHLIGHT_COLORS)]
            if is_highlight
            else RANDOM_BASE_COLORS[new_folder_idx % len(RANDOM_BASE_COLORS)]
        )
        accent = "lime" if is_highlight else "turquoise"
    elif galaxy_id == "srbija":
        is_highlight = slug in {"ai", "posao-struka", "za-citanje", "za-nimljivo"}
        color = "#ef4444" if is_highlight else ("#38bdf8" if new_folder_idx % 2 == 0 else "#2563eb")
        accent = "lime" if is_highlight else "turquoise"
    elif galaxy_id == "zavere":
        is_highlight = slug in {"debunk-i-argumentacija", "gmo", "radijacija", "vakcine", "korona", "nauka", "logika", "zavere"}
        color = "#00e5c3" if is_highlight else ("#b84dff" if new_folder_idx % 2 == 0 else "#9d4edd")
        accent = "lime" if is_highlight else "turquoise"
    else:  # tech
        is_highlight = slug in {"ai", "software-telefon", "za-nimljivo"}
        color = "#a8ff00" if is_highlight else ("#00f5d4" if new_folder_idx % 2 == 0 else "#14f1d9")
        accent = "lime" if is_highlight else "turquoise"

    topic_id = f"topic:{slug}"
    topic_node = {
        "id": topic_id,
        "type": "topic",
        "subtype": "hub",
        "title": display_label,
        "label": display_label,
        "group": galaxy_id,
        "color": color,
        "accent": accent,
        "pulse": True,
        "count": 0,
        "val": 12.0,
    }
    existing_topics_by_id[topic_id] = topic_node
    existing_topics_by_fold[folded] = topic_node
    return topic_node, True


def _merge_web_export_into_graph(
    nodes: list[dict[str, Any]],
    links: list[dict[str, Any]],
    source_files_info: list[dict[str, Any]],
    source_bytes: int,
    md_path: Path,
    galaxy_id: str,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]], int]:
    """
    Spaja exports/WEB_BOOKMARKS_<GALAXY>.md u postojeci graf galaksije:
    - Deduplikuje protiv postojecih URL-ova (X tvitovi + MASTER_02) i unutar samog MD fajla
    - Kreira/povezuje folder hubove, domene (freq >= 2) i brze similarity veze (<= 4 po novom cvoru)
    """
    if not md_path.is_file():
        return nodes, links, source_files_info, source_bytes

    raw_items = _load_web_bookmarks_md(md_path)
    file_bytes = md_path.stat().st_size
    try:
        rel_path = str(md_path.relative_to(BASE_DIR))
    except ValueError:
        rel_path = str(md_path)

    merged_sources = list(source_files_info) + [{
        "path": rel_path,
        "bytes": file_bytes,
        "mb": round(file_bytes / (1024 * 1024), 4),
        "records": len(raw_items),
    }]
    merged_bytes = source_bytes + file_bytes

    # 1. Prikupi sve postojece normalizovane URL-ove iz cvorova
    existing_url_keys: set[str] = set()
    existing_node_ids: set[str] = set()
    existing_topics_by_id: dict[str, dict[str, Any]] = {}
    existing_topics_by_fold: dict[str, dict[str, Any]] = {}
    existing_domains_by_name: dict[str, dict[str, Any]] = {}
    domain_counts: collections.Counter[str] = collections.Counter()

    for n in nodes:
        nid = n["id"]
        existing_node_ids.add(nid)
        ntype = n.get("type")
        if ntype in ("tweet", "bookmark"):
            urls_to_check = []
            if n.get("url"):
                urls_to_check.append(n["url"])
            urls_to_check.extend(n.get("external_urls") or [])
            seen_item_doms: set[str] = set()
            for u in urls_to_check:
                _, dkey = _normalize_web_url(u)
                if dkey:
                    existing_url_keys.add(dkey)
                if ntype == "bookmark" or u != n.get("url"):
                    dom = _normalize_web_domain(u)
                    if dom and dom not in IGNORED_DOMAINS and dom not in seen_item_doms:
                        seen_item_doms.add(dom)
                        domain_counts[dom] += 1
        elif ntype == "topic":
            existing_topics_by_id[nid] = n
            lbl_fold = re.sub(r"[^a-z0-9]+", " ", fold_for_match(n.get("label") or "")).strip()
            if lbl_fold:
                existing_topics_by_fold.setdefault(lbl_fold, n)
            if nid.startswith("topic:folder-"):
                f_fold = nid[len("topic:folder-") :].replace("-", " ").strip()
                if f_fold:
                    existing_topics_by_fold.setdefault(f_fold, n)
        elif ntype == "domain":
            dname = (n.get("label") or n.get("title") or "").lower()
            if dname:
                existing_domains_by_name[dname] = n

    # 2. Deduplikacija novih web bukmarka (ukljucujuci trajno obrisane URL-ove)
    deleted_keys = _load_deleted_url_keys()
    seen_md_keys: set[str] = set()
    unique_new_items: list[dict[str, Any]] = []
    dup_existing_count = 0
    dup_internal_count = 0

    for it in raw_items:
        dkey = it["dedup_key"]
        if dkey in deleted_keys:
            continue
        if dkey in existing_url_keys:
            dup_existing_count += 1
            continue
        if dkey in seen_md_keys:
            dup_internal_count += 1
            continue
        seen_md_keys.add(dkey)
        dom = _normalize_web_domain(it["url"])
        if dom and dom not in IGNORED_DOMAINS:
            domain_counts[dom] += 1
        unique_new_items.append({**it, "domain": dom})

    selected_domains: set[str] = {
        d for d, cnt in domain_counts.items()
        if cnt >= 2 or d in existing_domains_by_name or d in CURATED_NOTABLE_DOMAINS
    }

    new_nodes: list[dict[str, Any]] = []
    new_links: list[dict[str, Any]] = []
    new_topic_nodes: list[dict[str, Any]] = []
    new_folder_idx = 0

    # Dodaj nove domain cvorove za domene koji su presli prag >= 2
    palette = GALAXY_NODE_PALETTES.get(galaxy_id, {"primary": "#14b8a6", "secondary": "#ff9500"})
    for dom in sorted(selected_domains):
        cnt = domain_counts[dom]
        if dom in existing_domains_by_name:
            dnode = existing_domains_by_name[dom]
            dnode["count"] = cnt
            dnode["val"] = 6.5 + math.sqrt(cnt) * 2.4
        else:
            dnode = {
                "id": f"domain:{dom}",
                "type": "domain",
                "title": dom,
                "label": dom,
                "url": f"https://{dom}",
                "color": "#38bdf8" if galaxy_id == "random" else palette["primary"],
                "accent": "turquoise",
                "pulse": False,
                "count": cnt,
                "val": 6.5 + math.sqrt(cnt) * 2.4,
            }
            existing_domains_by_name[dom] = dnode
            existing_node_ids.add(dnode["id"])
            new_nodes.append(dnode)

    # Za postojece item cvorove koji sada dobijaju domain hub (npr. 1 u tvitu + 1 u web exportu = 2)
    existing_domain_link_pairs = {
        (l["source"], l["target"])
        for l in links
        if l.get("type") == "topic" and l.get("kind") == "domain"
    }
    for n in nodes:
        if n.get("type") not in ("tweet", "bookmark"):
            continue
        urls_to_check = list(n.get("external_urls") or [])
        if n.get("type") == "bookmark" and n.get("url"):
            urls_to_check.append(n["url"])
        for u in urls_to_check:
            dom = _normalize_web_domain(u)
            if dom and dom in selected_domains:
                tgt = f"domain:{dom}"
                if (n["id"], tgt) not in existing_domain_link_pairs:
                    existing_domain_link_pairs.add((n["id"], tgt))
                    new_links.append({
                        "source": n["id"],
                        "target": tgt,
                        "type": "topic",
                        "kind": "domain",
                        "label": dom,
                        "weight": 0.95,
                    })
                    if dom not in (n.get("domains") or []):
                        n.setdefault("domains", []).append(dom)

    # 3. Kreiranje novih bookmark cvorova + folder/domain veza
    new_web_meta: dict[str, dict[str, Any]] = {}
    for item in unique_new_items:
        bm_hash = hashlib.sha1(item["url"].encode("utf-8")).hexdigest()[:12]
        bm_id = f"bm:{bm_hash}"
        suffix = 1
        while bm_id in existing_node_ids:
            suffix += 1
            bm_id = f"bm:{bm_hash}_{suffix}"
        existing_node_ids.add(bm_id)

        topic_node, is_new_topic = _resolve_web_folder_topic(
            item["folder"],
            galaxy_id,
            existing_topics_by_id,
            existing_topics_by_fold,
            new_folder_idx,
        )
        if is_new_topic:
            new_folder_idx += 1
            existing_node_ids.add(topic_node["id"])
            new_topic_nodes.append(topic_node)

        topic_node["count"] = int(topic_node.get("count") or 0) + 1
        topic_node["val"] = 12.0 + math.sqrt(topic_node["count"]) * 3.2

        new_links.append({
            "source": bm_id,
            "target": topic_node["id"],
            "type": "topic",
            "kind": "folder",
            "label": topic_node["label"],
            "weight": 1.0,
        })

        dom = item["domain"]
        has_dom_node = bool(dom and dom in selected_domains)
        if has_dom_node:
            new_links.append({
                "source": bm_id,
                "target": f"domain:{dom}",
                "type": "topic",
                "kind": "domain",
                "label": dom,
                "weight": 0.95,
            })

        is_highlight = topic_node.get("accent") == "lime"
        bm_node = {
            "id": bm_id,
            "type": "bookmark",
            "title": _clean_web_title(item["title"], item["url"]),
            "author": topic_node["label"],
            "screen_name": dom or "web",
            "date": "Web bookmark",
            "text": f"{item['title']} | Folder: {topic_node['label']}",
            "url": item["url"],
            "external_urls": [item["url"]],
            "domains": [dom] if dom else [],
            "media": item["media"],
            "has_media": bool(item["media"]),
            "topics": [topic_node["label"]],
            "primary_topic": topic_node["label"],
            "primary_topic_id": topic_node["id"],
            "events": [],
            "group": topic_node.get("group") or galaxy_id,
            "color": topic_node["color"],
            "accent": "lime" if is_highlight else "turquoise",
            "pulse": False,
            "val": 3.2 + (1.4 if item["media"] else 0.0),
        }
        new_nodes.append(bm_node)

        kw_set = _extract_web_keywords_set(item["title"], item["url"])
        folder_slug = topic_node["id"].split(":", 1)[-1]
        new_web_meta[bm_id] = {
            "node": bm_node,
            "kw_set": kw_set,
            "domain": dom,
            "folder_id": topic_node["id"],
            "folder_slug": folder_slug,
        }

    # 4. Brzi inverzni indeks za similarity veze novih web cvorova (max 4 po novom cvoru)
    item_features: dict[str, dict[str, Any]] = {}
    inverted_index: dict[str, list[str]] = collections.defaultdict(list)
    domain_index: dict[str, list[str]] = collections.defaultdict(list)

    for n in nodes:
        if n.get("type") not in ("tweet", "bookmark"):
            continue
        nid = n["id"]
        n_url = n.get("url") or ((n.get("external_urls") or [""])[0])
        kw = _extract_web_keywords_set(f"{n.get('title', '')} {n.get('text', '')}", n_url)
        doms = {d for d in (n.get("domains") or []) if d and d not in IGNORED_DOMAINS}
        item_features[nid] = {
            "kw_set": kw,
            "domains": doms,
            "folder_id": n.get("primary_topic_id") or "",
        }
        for tok in kw:
            inverted_index[tok].append(nid)
        for d in doms:
            domain_index[d].append(nid)

    for nid, meta in new_web_meta.items():
        doms = {meta["domain"]} if meta["domain"] and meta["domain"] not in IGNORED_DOMAINS else set()
        item_features[nid] = {
            "kw_set": meta["kw_set"],
            "domains": doms,
            "folder_id": meta["folder_id"],
        }
        for tok in meta["kw_set"]:
            inverted_index[tok].append(nid)
        for d in doms:
            domain_index[d].append(nid)

    existing_blocked_pairs: set[tuple[str, str]] = set()
    for lnk in links:
        if lnk.get("type") in ("same-event", "similarity"):
            a, b = lnk["source"], lnk["target"]
            existing_blocked_pairs.add((a, b) if a < b else (b, a))

    candidate_pairs: set[tuple[str, str]] = set()
    new_web_ids = set(new_web_meta.keys())

    for postings in inverted_index.values():
        if len(postings) < 2 or len(postings) > 85:
            continue
        # Samo parovi gde bar jedan cvor pripada novododatim web bukmarcima
        new_in_bucket = [pid for pid in postings if pid in new_web_ids]
        if not new_in_bucket:
            continue
        for a in new_in_bucket:
            for b in postings:
                if a == b:
                    continue
                pair = (a, b) if a < b else (b, a)
                if pair not in existing_blocked_pairs:
                    candidate_pairs.add(pair)

    for postings in domain_index.values():
        if len(postings) < 2 or len(postings) > 60:
            continue
        new_in_bucket = [pid for pid in postings if pid in new_web_ids]
        if not new_in_bucket:
            continue
        for a in new_in_bucket:
            for b in postings:
                if a == b:
                    continue
                pair = (a, b) if a < b else (b, a)
                if pair not in existing_blocked_pairs:
                    candidate_pairs.add(pair)

    scored_candidates: list[tuple[float, str, str, str]] = []
    for a, b in candidate_pairs:
        fa = item_features[a]
        fb = item_features[b]
        shared_kw = fa["kw_set"] & fb["kw_set"]
        shared_doms = fa["domains"] & fb["domains"]
        same_folder = bool(
            fa["folder_id"]
            and fa["folder_id"] == fb["folder_id"]
            and fa["folder_id"] not in ("topic:ostalo", "topic:folder-ostalo")
        )
        union_len = len(fa["kw_set"] | fb["kw_set"]) or 1
        jaccard = len(shared_kw) / union_len

        qualifies = (
            len(shared_kw) >= 2
            or (len(shared_kw) >= 1 and (bool(shared_doms) or same_folder) and jaccard >= 0.12)
            or (bool(shared_doms) and same_folder)
        )
        if not qualifies:
            continue

        score = (
            len(shared_kw) * 1.1
            + jaccard * 4.5
            + (0.9 if shared_doms else 0.0)
            + (0.6 if same_folder else 0.0)
        )
        reasons: list[str] = []
        if shared_kw:
            sample = sorted(shared_kw)[:3]
            reasons.append(f"{len(shared_kw)} zajednička pojma ({', '.join(sample)})")
        if shared_doms:
            reasons.append(f"domen {sorted(shared_doms)[0]}")
        if same_folder and not shared_kw:
            reasons.append("isti folder")
        label = " — ".join(reasons) or "Slični web resursi"
        scored_candidates.append((score, a, b, label))

    scored_candidates.sort(key=lambda x: (-x[0], x[1], x[2]))

    sim_degree: collections.Counter[str] = collections.Counter()
    added_sim_links: list[dict[str, Any]] = []
    for score, a, b, label in scored_candidates:
        if a in new_web_ids and sim_degree[a] >= MAX_SIM_PER_NEW_WEB_NODE:
            continue
        if b in new_web_ids and sim_degree[b] >= MAX_SIM_PER_NEW_WEB_NODE:
            continue
        if a in new_web_ids:
            sim_degree[a] += 1
        if b in new_web_ids:
            sim_degree[b] += 1
        added_sim_links.append({
            "source": a,
            "target": b,
            "type": "similarity",
            "label": label,
            "weight": round(min(2.0, 0.65 + score * 0.14), 2),
        })

    all_nodes = list(nodes) + new_topic_nodes + new_nodes
    all_links = list(links) + new_links + added_sim_links

    # Sacuvaj primere novododatih povezanih cvorova za diff_report.txt
    nodes_lookup = {n["id"]: n for n in all_nodes}
    new_node_links_by_id: dict[str, dict[str, list[str]]] = {
        nid: {"topic": [], "similarity": []} for nid in new_web_ids
    }
    for lnk in new_links + added_sim_links:
        s, t, lt = lnk["source"], lnk["target"], lnk["type"]
        if s in new_node_links_by_id and lt in ("topic", "similarity"):
            tgt_node = nodes_lookup.get(t)
            if tgt_node:
                new_node_links_by_id[s][lt].append(tgt_node.get("label") or tgt_node.get("title") or t)
        if t in new_node_links_by_id and lt == "similarity":
            src_node = nodes_lookup.get(s)
            if src_node:
                new_node_links_by_id[t][lt].append(src_node.get("label") or src_node.get("title") or s)

    examples: list[dict[str, Any]] = []
    ranked_new = sorted(
        new_web_ids,
        key=lambda nid: (
            len(new_node_links_by_id[nid]["similarity"]),
            len(new_node_links_by_id[nid]["topic"]),
            nodes_lookup[nid]["title"],
        ),
        reverse=True,
    )
    for nid in ranked_new[:5]:
        nd = nodes_lookup[nid]
        examples.append({
            "id": nid,
            "title": nd["title"],
            "url": nd["url"],
            "folder": nd["primary_topic"],
            "topic_targets": new_node_links_by_id[nid]["topic"],
            "similarity_targets": new_node_links_by_id[nid]["similarity"],
        })

    _LAST_INGEST_REPORT[galaxy_id] = {
        "md_file": rel_path,
        "raw_items": len(raw_items),
        "dup_existing": dup_existing_count,
        "dup_internal": dup_internal_count,
        "added_bookmarks": len(unique_new_items),
        "added_topic_hubs": len(new_topic_nodes),
        "added_similarity_links": len(added_sim_links),
        "examples": examples,
    }

    return all_nodes, all_links, merged_sources, merged_bytes


def _build_graph_from_tweets(
    tweets: list[dict[str, Any]],
    source_files_info: list[dict[str, Any]],
    source_bytes: int,
    galaxy_id: str = "all",
    galaxy_title: str = "Sve X objave",
    merge_web_zavere: bool = False,
) -> dict[str, Any]:
    t_start = time.perf_counter()
    web_export_path = WEB_EXPORT_FILES.get(galaxy_id)
    has_web_export = bool(web_export_path and web_export_path.is_file())
    if not tweets and not merge_web_zavere and not has_web_export:
        return _build_graph_payload(
            nodes=[],
            links=[],
            source_files_info=source_files_info,
            source_bytes=source_bytes,
            events_detected=0,
            elapsed_sec=time.perf_counter() - t_start,
            galaxy_id=galaxy_id,
            galaxy_title=galaxy_title,
        )

    compiled_topics = []
    for t in CURATED_TOPICS:
        compiled_topics.append({
            **t,
            "regexes": [re.compile(p, flags=re.IGNORECASE) for p in t["patterns"]],
        })

    compiled_events = []
    for ev in CONCRETE_EVENTS:
        compiled_events.append({
            **ev,
            "regexes": [re.compile(p, flags=re.IGNORECASE) for p in ev["patterns"]],
        })

    author_category_fallback, _ = _load_rules_classification_data()
    galaxy_palette = GALAXY_NODE_PALETTES.get(galaxy_id)

    domain_tweet_counts: collections.Counter[str] = collections.Counter()
    hashtag_counts: collections.Counter[str] = collections.Counter()
    hashtag_display: dict[str, str] = {}

    enriched_tweets: list[dict[str, Any]] = []

    for tw in tweets:
        folded = fold_for_match(tw["text"] + " " + " ".join(tw["external_urls"]))
        handle_low = tw["screen_name"].lower()

        matched_topics: list[tuple[int, dict[str, Any]]] = []
        for ct in compiled_topics:
            hits = sum(1 for rx in ct["regexes"] if rx.search(folded))
            if handle_low in ct["authors"]:
                hits += 2
            if hits > 0:
                matched_topics.append((hits, ct))

        matched_topics.sort(key=lambda x: x[0], reverse=True)

        if not matched_topics:
            cat_fb = author_category_fallback.get(handle_low, "")
            fallback_map = {
                "srbija": "topic:izbori-politika",
                "tech": "topic:ai-llm",
                "zavere": "topic:geopolitika-svet",
                "quarantine": "topic:osint-bezbednost",
            }
            target_id = fallback_map.get(cat_fb, "topic:kultura-nauka-razno")
            for ct in compiled_topics:
                if ct["id"] == target_id:
                    matched_topics.append((1, ct))
                    break

        top_curated = [ct for _, ct in matched_topics[:4]]
        primary_topic = top_curated[0]

        hashtags = extract_hashtags(tw["text"])
        for ht in hashtags:
            key = fold_for_match(ht)
            hashtag_counts[key] += 1
            hashtag_display.setdefault(key, ht)

        tw_domains: list[str] = []
        for u in tw["external_urls"]:
            d = normalize_domain(u)
            if d and d not in IGNORED_DOMAINS and d not in tw_domains:
                tw_domains.append(d)
                domain_tweet_counts[d] += 1

        matched_events: list[dict[str, Any]] = []
        for cev in compiled_events:
            if any(rx.search(folded) for rx in cev["regexes"]):
                matched_events.append({"id": cev["id"], "label": cev["label"]})

        kw_set = extract_keywords_set(tw["text"], handle_low)

        enriched_tweets.append({
            **tw,
            "curated_topics": top_curated,
            "primary_topic": primary_topic,
            "hashtags": hashtags,
            "domains": tw_domains,
            "events": matched_events,
            "kw_set": kw_set,
        })

    selected_domains: set[str] = {
        d for d, cnt in domain_tweet_counts.items()
        if cnt >= 2 or d in CURATED_NOTABLE_DOMAINS
    }

    HASHTAG_TO_CURATED = {
        "#osint": "topic:osint-bezbednost",
        "#rik": "topic:izbori-politika",
    }

    nodes: list[dict[str, Any]] = []
    links: list[dict[str, Any]] = []

    topic_usage_counts: collections.Counter[str] = collections.Counter()
    hashtag_nodes_to_create: dict[str, dict[str, Any]] = {}

    for et in enriched_tweets:
        tweet_node_id = f"tweet:{et['status_id']}"
        topic_labels = [t["label"] for t in et["curated_topics"]]

        for t in et["curated_topics"]:
            topic_usage_counts[t["id"]] += 1
            links.append({
                "source": tweet_node_id,
                "target": t["id"],
                "type": "topic",
                "kind": "curated-topic",
                "label": t["label"],
                "weight": 1.0,
            })

        for ht in et["hashtags"]:
            ht_fold = fold_for_match(ht)
            mapped_curated = HASHTAG_TO_CURATED.get(ht_fold)
            if mapped_curated:
                if all(t["id"] != mapped_curated for t in et["curated_topics"]):
                    topic_usage_counts[mapped_curated] += 1
                    links.append({
                        "source": tweet_node_id,
                        "target": mapped_curated,
                        "type": "topic",
                        "kind": "hashtag",
                        "label": ht,
                        "weight": 0.9,
                    })
                continue

            ht_node_id = f"topic:tag-{ht_fold.lstrip('#')}"
            hashtag_nodes_to_create[ht_node_id] = {
                "id": ht_node_id,
                "label": hashtag_display.get(ht_fold, ht),
                "color": galaxy_palette["primary"] if galaxy_palette else et["primary_topic"]["color"],
                "group": et["primary_topic"]["group"],
                "subtype": "hashtag",
            }
            topic_usage_counts[ht_node_id] += 1
            if ht not in topic_labels:
                topic_labels.append(ht)
            links.append({
                "source": tweet_node_id,
                "target": ht_node_id,
                "type": "topic",
                "kind": "hashtag",
                "label": ht,
                "weight": 0.85,
            })

        active_domains = [d for d in et["domains"] if d in selected_domains]
        for dom in active_domains:
            dom_node_id = f"domain:{dom}"
            links.append({
                "source": tweet_node_id,
                "target": dom_node_id,
                "type": "topic",
                "kind": "domain",
                "label": dom,
                "weight": 0.95,
            })

        author_display = (
            f"{et['name']} (@{et['screen_name']})"
            if et["name"] and et["name"].lower() != et["screen_name"].lower()
            else f"@{et['screen_name']}"
        )

        is_lime_accent = bool(et["events"]) or et["primary_topic"]["id"] in LIME_TOPIC_IDS
        node_color = (
            (galaxy_palette["secondary"] if is_lime_accent else galaxy_palette["primary"])
            if galaxy_palette
            else et["primary_topic"]["color"]
        )

        nodes.append({
            "id": tweet_node_id,
            "type": "tweet",
            "status_id": et["status_id"],
            "title": clean_title(et["text"], et["screen_name"], bool(et["media"])),
            "author": author_display,
            "screen_name": f"@{et['screen_name']}",
            "author_name": et["name"],
            "avatar": et["avatar"],
            "date": et["date"] or "Nepoznat datum",
            "tweeted_at": et["tweeted_at"],
            "bookmark_date": et["bookmark_date"],
            "text": et["text"],
            "url": et["tweet_url"],
            "external_urls": et["external_urls"],
            "domains": active_domains,
            "media": et["media"],
            "has_media": bool(et["media"]),
            "topics": topic_labels,
            "primary_topic": et["primary_topic"]["label"],
            "primary_topic_id": et["primary_topic"]["id"],
            "events": [ev["label"] for ev in et["events"]],
            "group": et["primary_topic"]["group"],
            "color": node_color,
            "accent": "lime" if is_lime_accent else "turquoise",
            "pulse": bool(et["events"]),
            "val": 3.2 + (1.4 if et["media"] else 0.0) + min(1.5, 0.35 * len(et["events"])),
        })

    for ct in compiled_topics:
        cnt = topic_usage_counts.get(ct["id"], 0)
        if cnt == 0:
            continue
        is_sec = ct["id"] in LIME_TOPIC_IDS
        hub_color = (
            (galaxy_palette["secondary"] if is_sec else galaxy_palette["primary"])
            if galaxy_palette
            else ct["color"]
        )
        nodes.append({
            "id": ct["id"],
            "type": "topic",
            "subtype": "hub",
            "title": ct["label"],
            "label": ct["label"],
            "group": ct["group"],
            "color": hub_color,
            "accent": "lime" if is_sec else "turquoise",
            "pulse": True,
            "count": cnt,
            "val": 12.0 + math.sqrt(cnt) * 3.2,
        })

    for ht_id, ht_info in sorted(hashtag_nodes_to_create.items()):
        cnt = topic_usage_counts.get(ht_id, 0)
        if cnt == 0:
            continue
        nodes.append({
            "id": ht_id,
            "type": "topic",
            "subtype": "hashtag",
            "title": ht_info["label"],
            "label": ht_info["label"],
            "group": ht_info["group"],
            "color": ht_info["color"],
            "accent": "turquoise",
            "pulse": False,
            "count": cnt,
            "val": 5.5 + math.sqrt(cnt) * 2.0,
        })

    for dom in sorted(selected_domains):
        cnt = domain_tweet_counts[dom]
        nodes.append({
            "id": f"domain:{dom}",
            "type": "domain",
            "title": dom,
            "label": dom,
            "url": f"https://{dom}",
            "color": galaxy_palette["primary"] if galaxy_palette else "#00f5d4",
            "accent": "turquoise",
            "pulse": False,
            "count": cnt,
            "val": 6.5 + math.sqrt(cnt) * 2.4,
        })

    event_buckets: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
    event_labels: dict[str, str] = {}
    for et in enriched_tweets:
        for ev in et["events"]:
            event_buckets[ev["id"]].append(et)
            event_labels[ev["id"]] = ev["label"]

    same_event_pairs: dict[tuple[str, str], list[str]] = collections.defaultdict(list)
    for ev_id, members in event_buckets.items():
        if len(members) < 2:
            continue
        ev_name = event_labels[ev_id]
        n = len(members)
        if n <= 5:
            for i in range(n):
                for j in range(i + 1, n):
                    a = f"tweet:{members[i]['status_id']}"
                    b = f"tweet:{members[j]['status_id']}"
                    pair = (a, b) if a < b else (b, a)
                    if ev_name not in same_event_pairs[pair]:
                        same_event_pairs[pair].append(ev_name)
        else:
            for i in range(n):
                nxt = (i + 1) % n
                a = f"tweet:{members[i]['status_id']}"
                b = f"tweet:{members[nxt]['status_id']}"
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
                    b2 = f"tweet:{members[j]['status_id']}"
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

    candidate_sim: dict[str, list[tuple[float, str, str]]] = collections.defaultdict(list)
    total_tweets = len(enriched_tweets)

    for i in range(total_tweets):
        ti = enriched_tweets[i]
        id_i = f"tweet:{ti['status_id']}"
        tags_i = (
            {t["id"] for t in ti["curated_topics"]}
            | {fold_for_match(h) for h in ti["hashtags"]}
            | {f"dom:{d}" for d in ti["domains"]}
        )
        kw_i = ti["kw_set"]

        for j in range(i + 1, total_tweets):
            tj = enriched_tweets[j]
            id_j = f"tweet:{tj['status_id']}"
            pair = (id_i, id_j) if id_i < id_j else (id_j, id_i)
            if pair in same_event_pairs:
                continue

            tags_j = (
                {t["id"] for t in tj["curated_topics"]}
                | {fold_for_match(h) for h in tj["hashtags"]}
                | {f"dom:{d}" for d in tj["domains"]}
            )
            shared_tags = tags_i & tags_j
            meaningful_shared_tags = {t for t in shared_tags if t != "topic:kultura-nauka-razno"}

            kw_j = tj["kw_set"]
            shared_kw = kw_i & kw_j
            union_kw_len = len(kw_i | kw_j) or 1
            jaccard = len(shared_kw) / union_kw_len

            qualifies = False
            score = 0.0
            reasons: list[str] = []

            if len(meaningful_shared_tags) >= 2 and (len(shared_kw) >= 2 or jaccard >= 0.08):
                qualifies = True
                score = len(meaningful_shared_tags) * 1.6 + len(shared_kw) * 0.55 + jaccard * 4.0
                reasons.append(f"{len(meaningful_shared_tags)} zajedničke teme/domena")
            elif len(shared_kw) >= 4 and jaccard >= 0.14:
                qualifies = True
                score = len(meaningful_shared_tags) * 1.2 + len(shared_kw) * 0.65 + jaccard * 5.0
                reasons.append(f"{len(shared_kw)} zajedničkih pojmova")

            if qualifies:
                sample_terms = sorted(
                    [w.replace("author:", "@").replace("mention:", "@") for w in shared_kw]
                )[:4]
                if sample_terms:
                    reasons.append(", ".join(sample_terms))
                reason_str = " — ".join(reasons)
                candidate_sim[id_i].append((score, id_j, reason_str))
                candidate_sim[id_j].append((score, id_i, reason_str))

    MAX_SIM_PER_TWEET = 3
    top_for_node: dict[str, dict[str, tuple[float, str]]] = {}
    for nid, peers in candidate_sim.items():
        peers.sort(key=lambda x: x[0], reverse=True)
        top_for_node[nid] = {peer_id: (sc, rsn) for sc, peer_id, rsn in peers[:MAX_SIM_PER_TWEET]}

    added_sim_pairs: set[tuple[str, str]] = set()
    for nid, peer_map in top_for_node.items():
        for peer_id, (sc, rsn) in peer_map.items():
            reverse_ok = nid in top_for_node.get(peer_id, {}) or sc >= 4.8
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

    extra_events = 0
    if merge_web_zavere:
        nodes, links, source_files_info, source_bytes, extra_events = _merge_web_zavere_into_graph(
            nodes, links, source_files_info, source_bytes
        )

    if has_web_export and web_export_path is not None:
        nodes, links, source_files_info, source_bytes = _merge_web_export_into_graph(
            nodes,
            links,
            source_files_info,
            source_bytes,
            web_export_path,
            galaxy_id,
        )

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
    assert len({(l["source"], l["target"], l["type"]) for l in links}) == len(links)

    elapsed_sec = time.perf_counter() - t_start
    events_detected = sum(1 for v in event_buckets.values() if len(v) >= 2) + extra_events
    return _build_graph_payload(
        nodes=nodes,
        links=links,
        source_files_info=source_files_info,
        source_bytes=source_bytes,
        events_detected=events_detected,
        elapsed_sec=elapsed_sec,
        galaxy_id=galaxy_id,
        galaxy_title=galaxy_title,
    )


def build_all_galaxies() -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    """Gradi glavni kompatibilni graf i 4 odvojene galaksije (tech, zavere, srbija, random)."""
    t_start = time.perf_counter()
    tweets, source_files_info, source_bytes = load_and_merge_bookmarks()
    if not tweets:
        print(
            "[2/3] Upozorenje: Nema ucitanih tvitova (0 zapisa). "
            "Dodajte .json bukmark fajlove u raw/ i pokrenite skriptu ponovo — kreiram prazne grafove."
        )
        empty_main = _build_graph_from_tweets([], source_files_info, source_bytes)
        galaxy_graphs = {
            spec["id"]: _build_graph_from_tweets(
                [],
                source_files_info,
                source_bytes,
                galaxy_id=spec["id"],
                galaxy_title=spec["title"],
                merge_web_zavere=(spec["id"] == "zavere"),
            )
            for spec in GALAXY_SPECS
        }
        return empty_main, galaxy_graphs

    print("[2/3] Analiza tema, domena, dogadjaja i razvrstavanje po galaksijama...")

    compiled_topics = [
        {**t, "regexes": [re.compile(p, flags=re.IGNORECASE) for p in t["patterns"]]}
        for t in CURATED_TOPICS
    ]
    author_category_fallback, keyword_patterns = _load_rules_classification_data()

    buckets: dict[str, list[dict[str, Any]]] = {"tech": [], "zavere": [], "srbija": [], "random": []}
    for tw in tweets:
        folded = fold_for_match(tw["text"] + " " + " ".join(tw["external_urls"]))
        handle_low = tw["screen_name"].lower()

        matched_topics: list[tuple[int, dict[str, Any]]] = []
        for ct in compiled_topics:
            hits = sum(1 for rx in ct["regexes"] if rx.search(folded))
            if handle_low in ct["authors"]:
                hits += 2
            if hits > 0:
                matched_topics.append((hits, ct))
        matched_topics.sort(key=lambda x: x[0], reverse=True)

        if matched_topics:
            primary = matched_topics[0][1]
        else:
            cat_fb = author_category_fallback.get(handle_low, "")
            fb_map = {
                "srbija": "topic:izbori-politika",
                "tech": "topic:ai-llm",
                "zavere": "topic:geopolitika-svet",
                "quarantine": "topic:osint-bezbednost",
            }
            target_id = fb_map.get(cat_fb, "topic:kultura-nauka-razno")
            primary = next((ct for ct in compiled_topics if ct["id"] == target_id), compiled_topics[-1])

        galaxy_key = _classify_tweet_galaxy(tw, primary, author_category_fallback, keyword_patterns)
        buckets[galaxy_key].append(tw)

    main_graph = _build_graph_from_tweets(
        tweets, source_files_info, source_bytes, galaxy_id="all", galaxy_title="Sve X objave"
    )
    galaxy_graphs: dict[str, dict[str, Any]] = {}
    for spec in GALAXY_SPECS:
        gid = spec["id"]
        gid_sources = [] if gid == "random" else source_files_info
        gid_bytes = 0 if gid == "random" else source_bytes
        galaxy_graphs[gid] = _build_graph_from_tweets(
            buckets[gid],
            gid_sources,
            gid_bytes,
            galaxy_id=gid,
            galaxy_title=spec["title"],
            merge_web_zavere=(gid == "zavere"),
        )

    total_ms = round((time.perf_counter() - t_start) * 1000, 1)
    main_graph["meta"]["generation_ms"] = total_ms
    return main_graph, galaxy_graphs


def _write_converged_graph(
    graph: dict[str, Any],
    json_path: Path,
    fallback_path: Path,
    fallback_global: str,
) -> tuple[int, str]:
    json_path.parent.mkdir(parents=True, exist_ok=True)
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
            f"graph_bytes nekonzistentan za {json_path.name}: "
            f"meta={graph['meta']['graph_bytes']} vs stvarno={len(raw_out_bytes)}"
        )

    json_path.write_bytes(raw_out_bytes)
    fallback_path.write_text(
        f"window.{fallback_global} = " + serialized + ";\n",
        encoding="utf-8",
    )
    return len(raw_out_bytes), serialized


def build_graph() -> dict[str, Any]:
    main_graph, _ = build_all_galaxies()
    return main_graph


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    t0 = time.perf_counter()
    main_graph, galaxy_graphs = build_all_galaxies()

    total_elapsed = time.perf_counter() - t0
    main_graph["meta"]["generation_ms"] = round(total_elapsed * 1000, 1)
    main_graph["meta"]["generation_seconds"] = round(total_elapsed, 4)

    actual_bytes, _ = _write_converged_graph(
        main_graph, OUTPUT_FILE, FALLBACK_JS_FILE, "__TVTR_GRAPH_FALLBACK__"
    )
    meta = main_graph["meta"]
    c = meta["counts"]
    actual_mb = actual_bytes / (1024 * 1024)

    print(f"[3/3] Zapisivanje izlaznog grafa: {OUTPUT_FILE.relative_to(BASE_DIR)}")
    print(
        f"  • Ulazni JSON fajlovi : {len(meta['source_files'])} fajlova, "
        f"{meta['source_mb']:.3f} MB ({meta['source_bytes']:,} B)"
    )
    print(
        f"  • Izlazni graph.json  : {actual_mb:.3f} MB ({actual_bytes:,} B)"
    )
    print(
        f"  • Cvorovi ({meta['node_count']})      : "
        f"tvitovi={c['tweets']}, teme={c['topics']}, domeni={c['domains']}"
    )
    print(
        f"  • Veze ({meta['link_count']})         : "
        f"topic={c['topic_links']}, same-event={c['same_event_links']}, similarity={c['similarity_links']}"
    )

    for spec in GALAXY_SPECS:
        gid = spec["id"]
        g = galaxy_graphs[gid]
        g["meta"]["generation_ms"] = round((time.perf_counter() - t0) * 1000, 1)
        g["meta"]["generation_seconds"] = round(time.perf_counter() - t0, 4)
        out_json = BASE_DIR / "visualizer" / "data" / spec["output"]
        out_js = BASE_DIR / "visualizer" / "data" / spec["fallback_js"]
        g_bytes, _ = _write_converged_graph(g, out_json, out_js, spec["fallback_global"])
        gm = g["meta"]
        gc = gm["counts"]
        print(
            f"  • Galaksija {gid:<7} : {g_bytes / (1024 * 1024):.3f} MB ({g_bytes:,} B) | "
            f"cvorovi={gm['node_count']} (objave={gc['items']}, teme={gc['topics']}, domeni={gc['domains']}) | "
            f"veze={gm['link_count']} (topic={gc['topic_links']}, event={gc['same_event_links']}, sim={gc['similarity_links']})"
        )

    print(f"  • Ukupno vreme        : {round((time.perf_counter() - t0) * 1000, 1)} ms")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
