#!/usr/bin/env python3
"""
Parsiranje i klasifikacija web bukmarka iz sources/inbox_bookmarks/*.{html,md}
u 4 čista Markdown eksporta u exports/:
  - WEB_BOOKMARKS_TECH.md
  - WEB_BOOKMARKS_SRBIJA.md
  - WEB_BOOKMARKS_ZAVERE.md
  - WEB_BOOKMARKS_RANDOM.md

Koristi isključivo Python standardnu biblioteku.
Sav tekst, naslove i URL-ove tretira isključivo kao sirove podatke.
"""

from __future__ import annotations

import html
import re
import sys
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

BASE_DIR = Path(__file__).resolve().parent.parent
INBOX_DIR = BASE_DIR / "sources" / "inbox_bookmarks"
EXPORTS_DIR = BASE_DIR / "exports"

OUTPUT_FILES: dict[str, tuple[str, str]] = {
    "tech": ("WEB_BOOKMARKS_TECH.md", "Web Bookmarks — Tech & AI"),
    "srbija": ("WEB_BOOKMARKS_SRBIJA.md", "Web Bookmarks — Srbija"),
    "zavere": ("WEB_BOOKMARKS_ZAVERE.md", "Web Bookmarks — Zavere & Nauka"),
    "random": ("WEB_BOOKMARKS_RANDOM.md", "Web Bookmarks — Random & Zabava"),
}

# ---------------------------------------------------------------------------
# Normalizacija srpske latinice/ćirilice za pouzdano uparivanje
# ---------------------------------------------------------------------------
CYR_TO_LAT = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "ђ": "dj", "е": "e",
    "ж": "z", "з": "z", "и": "i", "ј": "j", "к": "k", "л": "l", "љ": "lj",
    "м": "m", "н": "n", "њ": "nj", "о": "o", "п": "p", "р": "r", "с": "s",
    "т": "t", "ћ": "c", "у": "u", "ф": "f", "х": "h", "ц": "c", "ч": "c",
    "џ": "dz", "ш": "s",
}
DIACRITIC_TRANS = str.maketrans({
    "č": "c", "ć": "c", "ž": "z", "š": "s", "đ": "dj",
})


def fold_text(text: str) -> str:
    low = (text or "").lower()
    mapped = "".join(CYR_TO_LAT.get(ch, ch) for ch in low)
    return mapped.translate(DIACRITIC_TRANS)


def clean_whitespace(text: str) -> str:
    cleaned = re.sub(r"[\x00-\x1f\x7f]+", " ", text or "")
    return re.sub(r"\s+", " ", cleaned).strip()


def escape_md_title(title: str) -> str:
    t = clean_whitespace(title)
    t = t.replace("\\", "\\\\").replace("[", "\\[").replace("]", "\\]")
    return t


# ---------------------------------------------------------------------------
# Pravila preskakanja, čišćenja URL-ova i klasifikacije
# ---------------------------------------------------------------------------
NON_WEB_PREFIXES = (
    "javascript:",
    "chrome:",
    "chrome-extension:",
    "file:",
    "about:",
    "data:",
    "edge:",
    "opera:",
    "brave:",
    "view-source:",
    "mailto:",
    "tel:",
)

GENERIC_FOLDERS = {
    "",
    "(root)",
    "bookmarks bar",
    "bookmarks bar (chrome)",
    "bookmarks bar (chrome) (1)",
    "other bookmarks",
    "mobile bookmarks",
    "unsorted bookmarks",
    "unsynchronized pinboard",
    "pinboard",
    "speed dials",
    "comp",
    "mycomp",
    "trash",
    "new folder",
    "ostalo",
    "za posle",
    "za citanje",
    "za nimljivo",
    "zza",
}

ZAVERE_FOLDERS = {
    "vakcine",
    "debunk i argumentacija",
    "radijacija",
    "medicina",
    "logika",
    "nauka",
    "religija",
    "gmo",
    "hemija",
    "astronomija",
    "zavere",
    "evolucija",
    "korona",
}

TECH_FOLDERS = {
    "software/ telefon",
    "software/telefon",
    "ai",
}

SRBIJA_FOLDERS = {
    "srbija",
    "politika",
    "kragujevac",
}

ZAVERE_DOMAINS = (
    "snopes.com",
    "quackwatch.org",
    "sciencebasedmedicine.org",
    "skepticalraptor.com",
    "skepticalscience.com",
    "respectfulinsolence.com",
    "skeptikispituje.wordpress.com",
    "scibabe.com",
    "csicop.org",
    "centerforinquiry.org",
    "allianceforscience.cornell.edu",
    "realclearscience.com",
    "worldtruth.tv",
    "naturalnews.com",
    "infowars.com",
    "ncbi.nlm.nih.gov",
    "pubmed.ncbi.nlm.nih.gov",
    "nature.com",
    "sciencemag.org",
    "science.org",
    "thelancet.com",
    "nejm.org",
    "bmj.com",
    "cdc.gov",
    "who.int",
    "nasa.gov",
)

TECH_DOMAINS = (
    "github.com",
    "gist.github.com",
    "gitlab.com",
    "stackoverflow.com",
    "superuser.com",
    "serverfault.com",
    "huggingface.co",
    "openai.com",
    "chatgpt.com",
    "anthropic.com",
    "claude.ai",
    "python.org",
    "pypi.org",
    "npmjs.com",
    "developer.mozilla.org",
    "learn.microsoft.com",
    "archlinux.org",
    "ubuntu.com",
    "xda-developers.com",
    "apkmirror.com",
    "f-droid.org",
    "cloudflare.com",
    "1.1.1.1",
    "dns.google",
    "protonvpn.com",
    "mullvad.net",
    "wireguard.com",
    "ollama.com",
    "kaggle.com",
    "arxiv.org",
    "techcrunch.com",
    "arstechnica.com",
    "theverge.com",
    "bleepingcomputer.com",
    "howtogeek.com",
    "portableapps.com",
    "ninite.com",
    "alternativeto.net",
    "nirsoft.net",
)

SRBIJA_DOMAINS = (
    "danas.rs",
    "pescanik.net",
    "n1info.rs",
    "n1info.com",
    "n1info.ba",
    "rs.n1info.com",
    "gerila.rs",
    "infokg.rs",
    "efektiva.rs",
    "euprava.gov.rs",
    "nova.rs",
    "insajder.net",
    "krik.rs",
    "cins.rs",
    "birn.rs",
    "istinomer.rs",
    "raskrikavanje.rs",
    "vreme.com",
    "nin.co.rs",
    "nedeljnik.rs",
    "021.rs",
    "juznevesti.com",
    "glas-sumadije.rs",
    "kragujevac.rs",
    "rts.rs",
    "rtv.rs",
    "blic.rs",
    "kurir.rs",
    "politika.rs",
    "novosti.rs",
    "b92.net",
    "beta.rs",
    "fonet.rs",
    "tanjug.rs",
    "autonomija.info",
    "masina.rs",
    "radar.nova.rs",
    "nbs.rs",
    "apr.gov.rs",
    "parlament.gov.rs",
    "srbija.gov.rs",
    "mup.gov.rs",
    "poverenik.rs",
    "ombudsman.rs",
    "crta.rs",
    "koglasa.com",
    "kupujemprodajem.com",
    "polovniautomobili.com",
    "halooglasi.com",
    "infostud.com",
    "benchmark.rs",
    "sk.rs",
)

ZAVERE_KEYWORDS_RE = re.compile(
    r"\b("
    r"vakcin\w*|vaccine\w*|vaccination|antivax\w*|anti-vax\w*|autis[mt]\w*|"
    r"gmo|glyphosate|glifosat|monsanto|pseudonauk\w*|pseudoscien\w*|"
    r"debunk\w*|skeptik\w*|skeptic\w*|quack\w*|homeopat\w*|chemtrail\w*|"
    r"flat\s*earth|ravna\s*zemlj\w*|teorij\w*\s+zaver\w*|conspirac\w*|"
    r"radijacij\w*|radiation|chernobyl|cernobil\w*|fukushim\w*|"
    r"evolucij\w*|evolution|kreacioniz\w*|creationis\w*|religij\w*|ateiz\w*|"
    r"logick\w*\s+zablud\w*|fallac\w*|kovid|covid|korona|pfizer|ivermectin|"
    r"bil\s+gejts|bill\s+gates\s+microchip|5g\s+zracenj\w*|haar[p]?"
    r")\b",
    re.I,
)

TECH_KEYWORDS_RE = re.compile(
    r"\b("
    r"ai|llm|gpt|chatgpt|openai|claude|anthropic|gemini|deepseek|ollama|"
    r"machine\s+learning|neural\s+network|deep\s+learning|stable\s+diffusion|"
    r"github|gitlab|python|javascript|typescript|rust|golang|docker|linux|ubuntu|"
    r"android|apk|ios|windows\s+1[01]|powershell|bash|terminal|regex|"
    r"vpn|dns|wireguard|openvpn|proxy|firewall|ssh|ssl|tls|"
    r"softver|software|programiranj\w*|kodiranj\w*|browser\s+extension|"
    r"chrome\s+extension|ekstenzij\w*|router|ruter|bios|uefi|ssd|gpu|cpu|nvidia|amd|"
    r"osint|cybersecurity|password\s+manager|bitwarden|keepass"
    r")\b",
    re.I,
)

SRBIJA_KEYWORDS_RE = re.compile(
    r"\b("
    r"srbij\w*|serbia\w*|beograd\w*|kragujev\w*|novi\s+sad|nis\b|sumadij\w*|"
    r"sns\b|vucic\w*|skupstin\w*|vlada\s+srbije|euprava|pio\s+fond|"
    r"efektiva|infokg|pescanik|gerila|n1info|danas\.rs|izbori\s+u\s+srbiji|"
    r"rio\s+tinto|jadar|protest\w*\s+u\s+(beogradu|srbiji|kragujevcu)|"
    r"dinar\w*|eps\b|telekom\s+srbija|infostan"
    r")\b",
    re.I,
)


@dataclass
class BookmarkItem:
    title: str
    url: str
    folder: str
    category: str = "random"


@dataclass
class Stats:
    total_raw: int = 0
    skipped_non_web: int = 0
    skipped_licno: int = 0
    duplicates_removed: int = 0


def is_non_web_url(url: str) -> bool:
    low = (url or "").strip().lower()
    if not low:
        return True
    if any(low.startswith(p) for p in NON_WEB_PREFIXES):
        return True
    parsed = urlsplit(low)
    return parsed.scheme not in ("http", "https") or not parsed.netloc


def clean_url_and_dedup_key(raw_url: str) -> tuple[str, str]:
    """Uklanja fbclid i utm_* parametre i gradi kanonski ključ za deduplikaciju."""
    trimmed = clean_whitespace(raw_url)
    parts = urlsplit(trimmed)
    scheme = parts.scheme.lower()
    netloc = parts.netloc.lower()

    # Ukloni podrazumevane portove
    if scheme == "http" and netloc.endswith(":80"):
        netloc = netloc[:-3]
    elif scheme == "https" and netloc.endswith(":443"):
        netloc = netloc[:-4]

    # Ukloni fbclid i sve utm_* parametre
    kept_query: list[tuple[str, str]] = []
    for k, v in parse_qsl(parts.query, keep_blank_values=True):
        kl = k.lower()
        if kl == "fbclid" or kl.startswith("utm_"):
            continue
        kept_query.append((k, v))

    clean_query = urlencode(kept_query, doseq=True)
    fragment = parts.fragment
    if fragment and ("utm_" in fragment.lower() or "fbclid" in fragment.lower()):
        frag_kept = [
            (k, v)
            for k, v in parse_qsl(fragment, keep_blank_values=True)
            if k.lower() != "fbclid" and not k.lower().startswith("utm_")
        ]
        fragment = urlencode(frag_kept, doseq=True)

    path = parts.path or "/"
    cleaned_url = urlunsplit((scheme, netloc, path, clean_query, fragment))

    # Deduplikacioni ključ spaja http/https i www/non-www varijante istog resursa
    host_key = netloc[4:] if netloc.startswith("www.") else netloc
    path_key = path.rstrip("/") or "/"
    dedup_key = urlunsplit(("https", host_key, path_key, clean_query, ""))
    return cleaned_url, dedup_key


def is_licno_folder(folder_path: list[str]) -> bool:
    for seg in folder_path:
        if fold_text(seg).strip() == "licno":
            return True
    return False


def domain_matches(host: str, domain_list: tuple[str, ...]) -> bool:
    h = host.lower()
    if h.startswith("www."):
        h = h[4:]
    for d in domain_list:
        if h == d or h.endswith("." + d):
            return True
    return False


def classify_item(title: str, url: str, folder: str) -> str:
    """Klasifikacija po prioritetu: folder -> domen -> ključne reči -> random."""
    f_fold = fold_text(folder).strip()
    parsed = urlsplit(url)
    host = parsed.hostname or ""

    # 1) Folder prioritet (uz izuzetak eksplicitnih domaćih institucija/medija)
    if f_fold in ZAVERE_FOLDERS:
        return "zavere"
    if domain_matches(host, SRBIJA_DOMAINS) or host.endswith(".gov.rs"):
        return "srbija"
    if f_fold in TECH_FOLDERS:
        return "tech"
    if f_fold in SRBIJA_FOLDERS:
        return "srbija"

    # 2) Domen prioritet
    if domain_matches(host, ZAVERE_DOMAINS):
        return "zavere"
    if domain_matches(host, TECH_DOMAINS):
        return "tech"

    # 3) Ključne reči u folderu, naslovu i URL-u (bez http/https šeme)
    url_no_scheme = f"{parsed.netloc}{parsed.path}?{parsed.query}"
    haystack = fold_text(f"{folder} {title} {url_no_scheme}")
    if ZAVERE_KEYWORDS_RE.search(haystack):
        return "zavere"
    if SRBIJA_KEYWORDS_RE.search(haystack):
        return "srbija"
    if TECH_KEYWORDS_RE.search(haystack):
        return "tech"

    # 4) Sve ostalo -> random
    return "random"


# ---------------------------------------------------------------------------
# Parseri: Chrome Netscape HTML i Markdown
# ---------------------------------------------------------------------------
class NetscapeBookmarkParser(HTMLParser):
    """Striming HTML parser za Netscape/Chrome bukmark fajlove (ignoriše ICON)."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.folder_stack: list[str] = []
        self.pending_folder: str | None = None
        self._in_h3 = False
        self._h3_chunks: list[str] = []
        self._in_a = False
        self._a_href = ""
        self._a_chunks: list[str] = []
        self.entries: list[tuple[str, str, list[str]]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t == "h3":
            self._in_h3 = True
            self._h3_chunks.clear()
        elif t == "dl":
            label = self.pending_folder if self.pending_folder is not None else (
                self.folder_stack[-1] if self.folder_stack else "(root)"
            )
            self.folder_stack.append(label)
            self.pending_folder = None
        elif t == "a":
            self._in_a = True
            self._a_chunks.clear()
            href = ""
            for k, v in attrs:
                # Namerno ignorišemo ICON / ICON_URI / ADD_DATE / itd.
                if k and k.lower() == "href" and v is not None:
                    href = v
                    break
            self._a_href = href

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t == "h3" and self._in_h3:
            self._in_h3 = False
            name = clean_whitespace("".join(self._h3_chunks))
            self.pending_folder = name or "Ostalo"
        elif t == "dl":
            if self.folder_stack:
                self.folder_stack.pop()
            self.pending_folder = None
        elif t == "a" and self._in_a:
            self._in_a = False
            title = clean_whitespace("".join(self._a_chunks))
            path_snapshot = list(self.folder_stack) if self.folder_stack else ["Ostalo"]
            self.entries.append((title, self._a_href, path_snapshot))
            self._a_href = ""

    def handle_data(self, data: str) -> None:
        if self._in_h3:
            self._h3_chunks.append(data)
        elif self._in_a:
            self._a_chunks.append(data)


def parse_html_bookmarks(path: Path) -> list[tuple[str, str, list[str]]]:
    raw = path.read_text(encoding="utf-8", errors="replace")
    parser = NetscapeBookmarkParser()
    parser.feed(raw)
    parser.close()
    return parser.entries


def extract_md_links_from_line(line: str) -> list[tuple[str, str]]:
    """Bezbedno izdvaja [Naslov](URL) linkove uz podršku za zagrade u URL-u i zagradama u naslovu."""
    results: list[tuple[str, str]] = []
    n = len(line)
    i = 0
    while i < n:
        if line[i] != "[":
            i += 1
            continue
        # Pronađi odgovarajuću ']' praćenjem dubine uglastih zagrada
        depth = 1
        j = i + 1
        while j < n and depth > 0:
            ch = line[j]
            if ch == "\\" and j + 1 < n:
                j += 2
                continue
            if ch == "[":
                depth += 1
            elif ch == "]":
                depth -= 1
                if depth == 0:
                    break
            j += 1

        if depth != 0 or j + 1 >= n or line[j + 1] != "(":
            i += 1
            continue

        title = line[i + 1 : j]
        # Pronađi odgovarajuću ')' za URL
        p_depth = 1
        k = j + 2
        while k < n and p_depth > 0:
            ch = line[k]
            if ch == "(":
                p_depth += 1
            elif ch == ")":
                p_depth -= 1
                if p_depth == 0:
                    break
            k += 1

        if p_depth == 0:
            url = line[j + 2 : k].strip()
            results.append((html.unescape(title), url))
            i = k + 1
        else:
            i += 1
    return results


def parse_markdown_bookmarks(path: Path) -> list[tuple[str, str, list[str]]]:
    raw = path.read_text(encoding="utf-8", errors="replace")
    entries: list[tuple[str, str, list[str]]] = []
    current_folder = "Ostalo"
    heading_re = re.compile(r"^\s{0,3}(#{1,6})\s+(.+?)\s*$")

    for line in raw.splitlines():
        hm = heading_re.match(line)
        if hm:
            current_folder = clean_whitespace(hm.group(2)) or "Ostalo"
            continue

        links = extract_md_links_from_line(line)
        for title, url in links:
            entries.append((clean_whitespace(title), url, [current_folder]))

    return entries


def choose_better_folder(existing: str, candidate: str) -> str:
    ex_gen = fold_text(existing).strip() in GENERIC_FOLDERS
    ca_gen = fold_text(candidate).strip() in GENERIC_FOLDERS
    if ex_gen and not ca_gen:
        return candidate
    return existing


def process_inbox() -> tuple[dict[str, list[BookmarkItem]], Stats]:
    if not INBOX_DIR.exists():
        raise FileNotFoundError(f"Ne postoji direktorijum: {INBOX_DIR}")

    # HTML fajlove obrađujemo od najnovijeg ka starijem, zatim MD fajlove
    html_files = sorted(INBOX_DIR.glob("*.html"), reverse=True)
    md_files = sorted(INBOX_DIR.glob("*.md"))
    input_files = html_files + md_files

    stats = Stats()
    by_key: dict[str, BookmarkItem] = {}

    for fpath in input_files:
        raw_entries = (
            parse_html_bookmarks(fpath)
            if fpath.suffix.lower() == ".html"
            else parse_markdown_bookmarks(fpath)
        )

        for raw_title, raw_url, folder_path in raw_entries:
            stats.total_raw += 1

            if is_licno_folder(folder_path):
                stats.skipped_licno += 1
                continue

            if is_non_web_url(raw_url):
                stats.skipped_non_web += 1
                continue

            cleaned_url, dedup_key = clean_url_and_dedup_key(raw_url)
            folder_name = clean_whitespace(folder_path[-1] if folder_path else "Ostalo") or "Ostalo"
            title = clean_whitespace(raw_title) or (urlsplit(cleaned_url).netloc or cleaned_url)

            if dedup_key in by_key:
                stats.duplicates_removed += 1
                existing = by_key[dedup_key]
                # Preferiraj https i specifičniji folder/duži naslov
                if existing.url.startswith("http://") and cleaned_url.startswith("https://"):
                    existing.url = cleaned_url
                better_folder = choose_better_folder(existing.folder, folder_name)
                if better_folder != existing.folder:
                    existing.folder = better_folder
                if len(title) > len(existing.title) and not title.startswith("http"):
                    existing.title = title
                continue

            by_key[dedup_key] = BookmarkItem(
                title=title,
                url=cleaned_url,
                folder=folder_name,
            )

    grouped: dict[str, list[BookmarkItem]] = {k: [] for k in OUTPUT_FILES}
    for item in by_key.values():
        item.category = classify_item(item.title, item.url, item.folder)
        grouped[item.category].append(item)

    # Stabilno sortiranje po folderu pa naslovu
    for cat_items in grouped.values():
        cat_items.sort(key=lambda x: (fold_text(x.folder), fold_text(x.title), x.url))

    return grouped, stats


def write_exports(grouped: dict[str, list[BookmarkItem]]) -> None:
    EXPORTS_DIR.mkdir(parents=True, exist_ok=True)
    for cat, (filename, heading) in OUTPUT_FILES.items():
        items = grouped.get(cat, [])
        lines = [f"# {heading}", ""]
        for item in items:
            safe_title = escape_md_title(item.title)
            safe_folder = clean_whitespace(item.folder)
            lines.append(f"- [{safe_title}]({item.url}) — folder: {safe_folder}")
        out_path = EXPORTS_DIR / filename
        out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    grouped, stats = process_inbox()
    write_exports(grouped)

    print("=== TVTR Web Bookmarks Export Summary ===")
    print(f"Ukupno sirovih unosa : {stats.total_raw}")
    print(f"Preskočeno (Licno)   : {stats.skipped_licno}")
    print(f"Preskočeno (ne-web)  : {stats.skipped_non_web}")
    print(f"Uklonjeno duplikata  : {stats.duplicates_removed}")
    total_unique = sum(len(v) for v in grouped.values())
    print(f"Ukupno jedinstvenih  : {total_unique}")
    print("-" * 46)
    for cat, (filename, _) in OUTPUT_FILES.items():
        print(f"{filename:<28} : {len(grouped[cat])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
