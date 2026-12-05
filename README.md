# TVTR 2D Neon Mind-Map — Galaksije Bukmarka

> **EN:** Zero-dependency, interactive HTML5 2D `<canvas>` knowledge graph for exploring X/Twitter and web bookmarks across four neon galaxies (`Tech & AI`, `Zavere & Nauka`, `Srbija`, `Random`), powered by a pure Python standard-library local server and pre-populated with an anonymized demo dataset.
>
> **SR:** Interaktivna HTML5 2D `<canvas>` mapa znanja bez eksternih zavisnosti za istraživanje X/Twitter i web bukmarka kroz četiri neonske galaksije (`Tech & AI`, `Zavere & Nauka`, `Srbija`, `Random`), uz lokalni HTTP server iz Python standardne biblioteke i pre-generisani anonimizovani demo dataset.

---

## 1. Overview & 4 Galaxies / Themes (Pregled i 4 galaksije / teme)

Each galaxy has its own dataset (`visualizer/data/graph_<galaxy>.json`) and a distinct neon color theme (`visualizer/app.js` -> `THEME_PALETTES`). Themes can also be switched independently from the active galaxy in the HUD (`Tema`).

| Galaxy / Theme | ID (`?galaxy=...&theme=...`) | Core Palette / Paleta | Focus / Fokus |
| :--- | :--- | :--- | :--- |
| **Tech & AI** | `tech` | Obsidian (`#07111a`) + fluorescent turquoise (`#00f5d4`) + pulsing lime-green (`#a8ff00`) | AI, LLM, local models, GitHub tools, OSINT & security |
| **Zavere & Nauka** | `zavere` | Deep purple (`#0d0718`) + violet (`#b84dff`) + pulsing teal (`#00e5c3`) | Conspiracy theories, science, medicine, debunking & web sources |
| **Srbija** | `srbija` | Deep navy (`#061024`) + sky/royal blue (`#38bdf8` / `#2563eb`) + white (`#f8fafc`) + pulsing red (`#ef4444`) | Domestic politics, elections, institutions, media & events |
| **Random** | `random` | Deep teal (`#06111c`) + teal (`#14b8a6`) + blue (`#38bdf8`) + pulsing neon orange (`#ff6b00`) | Music, video, essays, utilities & general web archive |

> **Combined view (`x-bookmarks` / `Sve`):** Loads `visualizer/data/graph.json` (`defaultTheme: "tech"`).

---

## 2. Pre-built Anonymized Demo Dataset (Demo skup podataka)

The repository ships with a clean, anonymized demo dataset in `visualizer/data/` (plus matching `*_fallback.js` files for local file-protocol fallback) so you can run the visualizer immediately without importing personal exports.

| File (`visualizer/data/`) | Galaxy | Total Nodes | Items (`tweet` + `bookmark`) | Topics | Domains | Total Links |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| `graph_tech.json` | `tech` | **206** | **175** (72 tweets, 103 bookmarks) | **19** | **12** | **447** |
| `graph_zavere.json` | `zavere` | **218** | **175** (16 tweets, 159 bookmarks) | **26** | **17** | **263** |
| `graph_srbija.json` | `srbija` | **122** | **94** (53 tweets, 41 bookmarks) | **23** | **5** | **178** |
| `graph_random.json` | `random` | **207** | **175** (0 tweets, 175 bookmarks) | **17** | **15** | **254** (219,166 B) |
| `graph.json` | `x-bookmarks` (default combined sample) | **236** | **180** (51 tweets, 129 bookmarks) | **44** | **12** | **269** (265,364 B) |

---

## 3. Architecture (Arhitektura sistema)

```text
tvtr-public/
├── pokreni_3d_mapu.ps1              # Main Windows orchestrator (build/demo detect, server start, browser launch)
├── tvtr tech.bat                    # One-click launcher -> ?galaxy=tech&theme=tech
├── tvtr srbija.bat                  # One-click launcher -> ?galaxy=srbija&theme=srbija
├── tvtr zavere.bat                  # One-click launcher -> ?galaxy=zavere&theme=zavere
├── tvtr random.bat                  # One-click launcher -> ?galaxy=random&theme=random
├── config/
│   └── rules.json                   # Classification rules (topics, event patterns, galaxy routing)
├── scripts/
│   ├── serve_visualizer.py          # Dual-stack stdlib HTTP server + /health + move/delete API
│   ├── build_graph.py               # Builds graph*.json from raw/*.json & exports/WEB_BOOKMARKS_*.md
│   ├── build_web_galaxy.py          # Builds web/conspiracy galaxy graphs from sources/MASTER_*.md
│   ├── process_bookmarks.py         # Normalizes raw bookmark JSON exports
│   ├── process_web_bookmarks.py     # Parses browser HTML/MD exports -> exports/WEB_BOOKMARKS_*.md
│   ├── build_demo_sample.py         # Demo sample generator helper
│   └── create_desktop_shortcuts.ps1 # Creates 4 Desktop .lnk shortcuts with custom .ico icons
└── visualizer/
    ├── index.html                   # HUD, galaxy/theme switchers, Inspector, context menu, loading overlay
    ├── styles.css                   # Neon glassmorphism UI & 4 theme stylesheets
    ├── app.js                       # Pure HTML5 2D <canvas> engine, physics & interaction layer
    ├── icons/                       # Custom .ico files (tvtr_tech, tvtr_srbija, tvtr_zavere, tvtr_random)
    └── data/                        # Pre-built graph*.json and graph*_fallback.js datasets
```

### Local Server (`scripts/serve_visualizer.py`)
- **Zero external dependencies:** Uses Python's built-in `http.server.ThreadingHTTPServer` and `SimpleHTTPRequestHandler`.
- **Dual-stack localhost binding:** Listens on both IPv4 `127.0.0.1` and IPv6 `::1` (`IPV6_V6ONLY = 1`) on `--port` (default `8080`).
- **Endpoints:**
  - `GET` / `HEAD /health`: Returns `200 OK` JSON (`{"status":"ok","port":...,"pid":...}`) for launcher readiness polling.
  - Static assets & graph JSONs with `Cache-Control: no-store` on `/`, `/index.html`, `/styles.css`, `/app.js`, and `/data/graph*.json` / `*_fallback.js` so live edits appear immediately.
  - `POST /api/move-node`: Atomically moves a `tweet` or `bookmark` node and its incident links/hubs between `srbija`, `zavere`, `tech`, and `random` (updating both `.json` and `*_fallback.js` and recomputing `meta` counts and `graph_bytes`).
  - `POST /api/delete-node`: Permanently removes a node and its incident links from the selected galaxy (`tech`, `zavere`, `srbija`, `random`, `default`, `x-bookmarks`) and appends its normalized URL to `logs/deleted_urls.json` (so subsequent rebuilds skip it).

### 2D Canvas Engine (`visualizer/app.js`, `index.html`, `styles.css`)
- **Pure HTML5 2D `<canvas>`:** Zero WebGL/3D overhead, DPR-scaled (`<= 2.5`), responsive pan/zoom camera (`0.15×`–`18×`).
- **Organic cell geometry (`drawRoundedPolygonPath`, `drawRoundedRectPath`):**
  - **Topic Hubs:** Rounded octagons (8-sided polygons with soft corners and count badges).
  - **Items (`tweet` / `bookmark`):** Organic squircle/blob cells (`4-fold` squircle + `3-fold`/`5-fold` wave).
  - **External Domains:** Rounded diamonds (4-sided polygons).
- **Galactic gravity & physics:**
  - Harmonic Lissajous floating, orbital swirl, radial breathing, and `same-event` cohesive springs using `mass` and `driftPhase`.
  - **$O(N)$ spatial-hash collision avoidance** (`DRIFT_CELL_SIZE` grid with `Int32Array` linked lists) combining soft node repulsion and local mass-based gravitational pull.
- **Loading overlay:** Real-time `%`, progress bar, and `MB/s` transfer rate measured via `fetch()` + `ReadableStream` (with fallback to `meta.graph_bytes` and `window.__TVTR_*_FALLBACK__` globals).
- **XSS-safe UI:** Floating *faded preview* hover card and right-hand Inspector populate text strictly via `textContent` (never `innerHTML`).
- **Animation speed slider:** HUD slider (`0%–200%`, step `5%`, default `125%`) controlling pulsation intensity, galactic drift, and gravity speed in real time (respects `prefers-reduced-motion`).

### Graph Data Schema (`visualizer/data/graph_*.json`)
Each graph JSON contains three top-level keys:
- `meta`: `galaxy_id`, `galaxy_title`, `theme`, `source_found`, `source_files`, `generated_at`, `graph_bytes`, `graph_mb`, `node_count`, `link_count`, and `counts` (`total_nodes`, `items`, `tweets`, `topics`, `domains`, `total_links`, `topic_links`, `same_event_links`, `similarity_links`, `events_detected`).
- `nodes`: Array of node objects (`tweet`, `bookmark`, `topic`, `domain`) with fields such as `id`, `type`, `label`, `title`, `url`, `primary_topic`, `primary_topic_id`, `x`, `y`, `mass`, `driftPhase`, etc.
- `links`: Array of edge objects (`source`, `target`, `type`, optional `label` / `weight`) where `type` is one of:
  - `topic`: Connects items to topic hubs or external domain nodes.
  - `same-event`: Connects items covering the same detected event/story.
  - `similarity`: Connects items sharing tags/keywords.

---

## 4. Quick Start & Launchers (Brzi start)

### Prerequisites / Preduslovi
- **Python 3.10+** (standard library only — zero `pip install` packages required).
- **Modern web browser** (Chrome, Edge, Firefox, etc.).
- **Windows PowerShell** (for `.ps1` / `.bat` one-click launchers) or any OS terminal running `scripts/serve_visualizer.py` directly.

### EN — Clone & Run Demo
```powershell
git clone <repository-url>
cd tvtr-public
.\pokreni_3d_mapu.ps1
```
- When `raw/`, `sources/`, and `exports/` are empty (the default after cloning), `pokreni_3d_mapu.ps1` automatically skips rebuilding and serves the pre-built anonymized demo dataset in `visualizer/data/`.
- **Useful flags for `pokreni_3d_mapu.ps1`:**
  - `-Port <n>` — Specify HTTP port (default `8080`; auto-falls back to free port in `8080..8090` if occupied).
  - `-Galaxy <tech|zavere|srbija|x-bookmarks>` — Open directly on a specific galaxy and theme.
  - `-NoBrowser` — Start the background server without opening a browser tab.
  - `-Rebuild` — Force re-running `scripts/build_graph.py` and `scripts/build_web_galaxy.py`.

**Cross-platform manual start (Linux / macOS / Windows):**
```bash
python -B scripts/serve_visualizer.py --port 8080
# Open http://localhost:8080/
```

### SR — Kloniranje i pokretanje demo prikaza
```powershell
git clone <repository-url>
cd tvtr-public
.\pokreni_3d_mapu.ps1
```
- Kada su folderi `raw/`, `sources/` i `exports/` prazni, skripta automatski prepoznaje demo režim i pokreće pre-generisane grafove iz `visualizer/data/`.
- Za ručno forsiranje ponovne izgradnje grafova iz sopstvenih fajlova pokrenite `.\pokreni_3d_mapu.ps1 -Rebuild`.

### One-Click `.bat` Launchers & Desktop Shortcuts
Four ready-to-use batch launchers start the background server if needed and open the target galaxy immediately:
- `tvtr tech.bat` -> `http://localhost:8080/?galaxy=tech&theme=tech`
- `tvtr srbija.bat` -> `http://localhost:8080/?galaxy=srbija&theme=srbija`
- `tvtr zavere.bat` -> `http://localhost:8080/?galaxy=zavere&theme=zavere`
- `tvtr random.bat` -> `http://localhost:8080/?galaxy=random&theme=random`

To create all four Desktop shortcuts (`TVTR Tech.lnk`, `TVTR Srbija.lnk`, `TVTR Zavere.lnk`, `TVTR Random.lnk`) with custom icons from `visualizer/icons/`:
```powershell
.\scripts\create_desktop_shortcuts.ps1
```

---

## 5. Adding Your Own Bookmarks & Interactive Controls (Sopstveni bukmarki i kontrole)

### Importing Personal Bookmarks (Local Only — Ignored by `.gitignore`)
`raw/`, `sources/`, `exports/`, and `logs/` are excluded in `.gitignore` so personal exports never leak into Git.

1. **X / Twitter JSON exports:** Place exported `*.json` files into `raw/` (consumed by `scripts/build_graph.py`).
2. **Browser HTML / Markdown bookmarks:** Place exported `.html` or `.md` files into `sources/inbox_bookmarks/`, then run:
   ```powershell
   python -B scripts/process_web_bookmarks.py
   ```
   This classifies bookmarks using `config/rules.json` / keyword rules into clean Markdown exports in `exports/` (`WEB_BOOKMARKS_TECH.md`, `WEB_BOOKMARKS_SRBIJA.md`, `WEB_BOOKMARKS_ZAVERE.md`, `WEB_BOOKMARKS_RANDOM.md`).
3. **Rebuild graphs & launch:**
   ```powershell
   .\pokreni_3d_mapu.ps1 -Rebuild
   ```

### Interactive Canvas Controls (Kontrole na mapi)
- **Pan-First navigation:** Left-click and drag anywhere on the canvas (even over nodes) to pan smoothly across the map.
- **Deep zoom:** Mouse wheel or `+` / `−` / `◎` buttons (`0.15×` to `18×`).
- **2s hover countdown + click to inspect:** Hovering over a node shows the *faded preview* card and fills a **2-second** progress bar (`2000 ms`); left-clicking after the countdown opens the full right-hand **Inspector** panel (protecting against accidental clicks while panning).
- **Right-click context menu:** Right-click any item node to open the node action menu:
  - `Prebaci u galaksiju` -> `1. Srbija` / `2. Zavere` / `3. Tech` / `4. Random` (`POST /api/move-node`)
  - `Remove source (Obriši iz baze)` (`POST /api/delete-node`, logs URL to `logs/deleted_urls.json`)
- **Search & link filters:** Filter nodes in real time by text, `@author`, topic, or domain; toggle `Teme & Domeni`, `Isti događaj`, and `Sličnost` links independently.
- **Reset:** Press `Esc` (or click `Reset prikaza`) to clear selection, close panels, and fit the graph to screen.
