(function () {
  "use strict";

  // -------------------------------------------------------------------------
  // Palete i konstante (4 teme: tech | zavere | srbija | random)
  // -------------------------------------------------------------------------
  const THEME_PALETTES = {
    tech: {
      key: "tech",
      label: "Tech",
      coreDark: "#07111a",
      pillBg: "rgba(5, 11, 18, 0.88)",
      turqPrimary: "#00f5d4",
      turqSecondary: "#00d8c8",
      limePrimary: "#a8ff00",
      limeSecondary: "#76ff03",
      primaryRgb: "0, 245, 212",
      primarySoftRgb: "0, 216, 200",
      secondaryRgb: "168, 255, 0",
      sparkCore: "#ecfccb",
      highlightRing: "#ffffff",
      domainStroke: "#00f5d4",
      textPrimary: "#ecfeff",
      textMuted: "#94a3b8",
    },
    zavere: {
      key: "zavere",
      label: "Zavere",
      coreDark: "#0d0718",
      pillBg: "rgba(9, 5, 18, 0.9)",
      turqPrimary: "#b84dff",
      turqSecondary: "#9d4edd",
      limePrimary: "#00e5c3",
      limeSecondary: "#2affdf",
      primaryRgb: "184, 77, 255",
      primarySoftRgb: "157, 78, 221",
      secondaryRgb: "0, 229, 195",
      sparkCore: "#ccfcf3",
      highlightRing: "#f5f0ff",
      domainStroke: "#00e5c3",
      textPrimary: "#f5f0ff",
      textMuted: "#a696cc",
    },
    srbija: {
      key: "srbija",
      label: "Srbija",
      coreDark: "#061024",
      pillBg: "rgba(6, 13, 28, 0.9)",
      turqPrimary: "#38bdf8",
      turqSecondary: "#2563eb",
      limePrimary: "#ef4444",
      limeSecondary: "#f87171",
      primaryRgb: "56, 189, 248",
      primarySoftRgb: "37, 99, 235",
      secondaryRgb: "239, 68, 68",
      sparkCore: "#fee2e2",
      highlightRing: "#f8fafc",
      domainStroke: "#f8fafc",
      textPrimary: "#f8fafc",
      textMuted: "#94a3b8",
    },
    random: {
      key: "random",
      label: "Random",
      coreDark: "#06111c",
      pillBg: "rgba(5, 13, 24, 0.9)",
      turqPrimary: "#14b8a6",
      turqSecondary: "#0ea5a4",
      limePrimary: "#ff6b00",
      limeSecondary: "#ff9500",
      primaryRgb: "20, 184, 166",
      primarySoftRgb: "37, 99, 235",
      secondaryRgb: "255, 107, 0",
      sparkCore: "#ffedd5",
      highlightRing: "#38bdf8",
      domainStroke: "#38bdf8",
      textPrimary: "#f0fdfa",
      textMuted: "#94a3b8",
    },
  };

  const ZOOM_MIN = 0.15;
  const ZOOM_MAX = 18.0;
  const HOVER_CLICK_DELAY_MS = 2000;
  const ALPHA_MIN = 0.004;
  const ALPHA_DECAY = 0.016;
  const DIM_ALPHA = 0.12;

  const GALAXIES = {
    "x-bookmarks": {
      key: "x-bookmarks",
      label: "Sve (X)",
      itemLabel: "Tvitova",
      defaultTheme: "tech",
      dataUrl: "./data/graph.json",
      fallbackUrl: "./data/graph_fallback.js",
      fallbackGlobal: "__TVTR_GRAPH_FALLBACK__",
      subtitle: "Kompletna 2D mreža svih X bukmarka, tema, događaja i izvora",
    },
    tech: {
      key: "tech",
      label: "Tech & AI",
      itemLabel: "Objava",
      defaultTheme: "tech",
      dataUrl: "./data/graph_tech.json",
      fallbackUrl: "./data/graph_tech_fallback.js",
      fallbackGlobal: "__TVTR_TECH_GALAXY_FALLBACK__",
      subtitle: "AI, LLM, lokalni modeli, GitHub alati i OSINT bezbednost",
    },
    zavere: {
      key: "zavere",
      label: "Zavere & Nauka",
      itemLabel: "Objava",
      defaultTheme: "zavere",
      dataUrl: "./data/graph_zavere.json",
      fallbackUrl: "./data/graph_zavere_fallback.js",
      fallbackGlobal: "__TVTR_ZAVERE_GALAXY_FALLBACK__",
      subtitle: "Teorije zavere, nauka, medicina/vakcine, debunking i web izvori",
    },
    srbija: {
      key: "srbija",
      label: "Srbija",
      itemLabel: "Objava",
      defaultTheme: "srbija",
      dataUrl: "./data/graph_srbija.json",
      fallbackUrl: "./data/graph_srbija_fallback.js",
      fallbackGlobal: "__TVTR_SRBIJA_GALAXY_FALLBACK__",
      subtitle: "Domaća politika, izbori, institucije, mediji, protesti i afere",
    },
    random: {
      key: "random",
      label: "Random",
      itemLabel: "Bookmarka",
      defaultTheme: "random",
      dataUrl: "./data/graph_random.json",
      fallbackUrl: "./data/graph_random_fallback.js",
      fallbackGlobal: "__TVTR_RANDOM_GALAXY_FALLBACK__",
      subtitle: "Random & Zanimljivosti — muzika, video, štivo, alati i web arhiva",
    },
  };

  const prefersReducedMotion =
    typeof window.matchMedia === "function" &&
    window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  // -------------------------------------------------------------------------
  // Globalno stanje aplikacije
  // -------------------------------------------------------------------------
  const state = {
    rawNodes: [],
    rawLinks: [],
    resolvedLinks: [],
    nodeById: new Map(),
    activeLinkTypes: new Set(["topic", "same-event", "similarity"]),
    searchQuery: "",
    matchedNodeIds: new Set(),
    selectedNode: null,
    hoveredNode: null,
    hoverEnterTime: 0,
    hoveredLink: null,
    neighborNodeIds: new Set(),
    hoveredNeighborIds: new Set(),
    pulseEnabled: !prefersReducedMotion,
    animIntensity: prefersReducedMotion ? 0 : 1.25,
    animPhaseTime: 0,
    mouseX: window.innerWidth / 2,
    mouseY: window.innerHeight / 2,
    camera: { x: 0, y: 0, scale: 1 },
    cameraAnim: null,
    viewport: {
      width: window.innerWidth,
      height: window.innerHeight,
      dpr: Math.min(window.devicePixelRatio || 1, 2.5),
    },
    physics: {
      alpha: 1,
      hubs: [],
      domains: [],
      hashtags: [],
      tweets: [],
      sameEventLinks: [],
    },
    interaction: {
      mode: "idle", // "idle" | "pan"
      dragNode: null,
      clickCandidateNode: null,
      startX: 0,
      startY: 0,
      lastX: 0,
      lastY: 0,
      moved: false,
      pointerId: null,
    },
    rafId: 0,
    lastFrameMs: 0,
    needsRender: true,
    initialized: false,
    activeGalaxyKey: "x-bookmarks",
    activeTheme: "tech",
    loadingGalaxy: false,
    loadToken: 0,
    contextTargetNode: null,
    moveInFlight: false,
    toastTimer: 0,
  };

  function getActivePalette() {
    return THEME_PALETTES[state.activeTheme] || THEME_PALETTES.tech;
  }

  // -------------------------------------------------------------------------
  // DOM reference (zaključani ID ugovor)
  // -------------------------------------------------------------------------
  const containerEl = document.getElementById("graph-container");
  let canvasEl = document.getElementById("mindmap-canvas");
  if (!canvasEl && containerEl) {
    canvasEl = document.createElement("canvas");
    canvasEl.id = "mindmap-canvas";
    containerEl.appendChild(canvasEl);
  }
  const ctx = canvasEl ? canvasEl.getContext("2d") : null;

  const searchInputEl = document.getElementById("search-input");
  const searchBadgeEl = document.getElementById("search-badge");
  const hudSubtitleEl = document.getElementById("hud-subtitle") || document.querySelector(".hud-subtitle");
  const statItemsLabelEl = document.getElementById("stat-items-label");
  const galaxyButtons = Array.from(document.querySelectorAll(".galaxy-btn"));
  const themeButtons = Array.from(document.querySelectorAll(".theme-pill"));
  const emptyGalaxyNoticeEl = document.getElementById("empty-galaxy-notice");
  const emptyGalaxyTitleEl = document.getElementById("empty-galaxy-title");
  const emptyGalaxyMsgEl = document.getElementById("empty-galaxy-msg");
  const btnSwitchBackX = document.getElementById("btn-switch-back-x");
  const btnResetView = document.getElementById("btn-reset-view");
  const btnTogglePulse = document.getElementById("btn-toggle-pulse");
  const animSpeedSlider = document.getElementById("anim-speed-slider");
  const animSpeedValue = document.getElementById("anim-speed-value");
  const btnZoomIn = document.getElementById("btn-zoom-in");
  const btnZoomOut = document.getElementById("btn-zoom-out");
  const btnZoomFit = document.getElementById("btn-zoom-fit");

  // Loading Overlay elementi
  const loadingOverlayEl = document.getElementById("loading-overlay");
  const loaderCardEl = loadingOverlayEl ? loadingOverlayEl.querySelector(".loader-card") : null;
  const loaderPercentEl = document.getElementById("loader-percent");
  const loaderSpeedEl = document.getElementById("loader-speed");
  const loaderBarFillEl = document.getElementById("loader-bar-fill");
  const loaderPhaseEl = document.getElementById("loader-phase");
  const loaderDetailEl = document.getElementById("loader-detail");

  // Lebdeći Faded Preview elementi
  const previewEl = document.getElementById("faded-preview");
  const previewMediaWrap = document.getElementById("preview-media-wrap");
  const previewMediaImg = document.getElementById("preview-media-img");
  const previewBadgeEl = document.getElementById("preview-badge");
  const previewDateEl = document.getElementById("preview-date");
  const previewAuthorEl = document.getElementById("preview-author");
  const previewTextEl = document.getElementById("preview-text");
  const previewTagsEl = document.getElementById("preview-tags");
  const previewHoverProgressEl = document.getElementById("preview-hover-progress");
  const previewHoverFillEl = document.getElementById("preview-hover-fill");

  // Bočni Inspektor elementi
  const inspectorEl = document.getElementById("inspector-panel");
  const btnCloseInspector = document.getElementById("btn-close-inspector");
  const inspTypeBadge = document.getElementById("insp-type-badge");
  const inspTitle = document.getElementById("insp-title");
  const inspAuthorBox = document.getElementById("insp-author-box");
  const inspAvatar = document.getElementById("insp-avatar");
  const inspAuthorName = document.getElementById("insp-author-name");
  const inspDate = document.getElementById("insp-date");
  const inspPrimaryActions = document.getElementById("insp-primary-actions");
  const inspTextSection = document.getElementById("insp-text-section");
  const inspFullText = document.getElementById("insp-full-text");
  const inspMediaSection = document.getElementById("insp-media-section");
  const inspMediaGrid = document.getElementById("insp-media-grid");
  const inspTopicsSection = document.getElementById("insp-topics-section");
  const inspTopicsList = document.getElementById("insp-topics-list");
  const inspLinksSection = document.getElementById("insp-links-section");
  const inspExtLinks = document.getElementById("insp-ext-links");
  const inspSameEventSection = document.getElementById("insp-same-event-section");
  const inspSameEventList = document.getElementById("insp-same-event-list");
  const inspSimilarSection = document.getElementById("insp-similar-section");
  const inspSimilarHeading = document.getElementById("insp-similar-heading");
  const inspSimilarList = document.getElementById("insp-similar-list");

  // Kontekstni meni na desni klik i Toast obaveštenje
  const contextMenuEl = document.getElementById("node-context-menu");
  const ctxNodeTitleEl = document.getElementById("ctx-node-title");
  const toastNoticeEl = document.getElementById("toast-notice");
  const ctxItemButtons = Array.from(document.querySelectorAll(".ctx-item[data-target-galaxy]"));
  const ctxDeleteNodeBtn = document.getElementById("ctx-delete-node");

  // -------------------------------------------------------------------------
  // Loading Overlay telemetrija (%, MB/s, faza, bajtovi i čvorovi)
  // -------------------------------------------------------------------------
  function formatMB(bytes) {
    return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
  }

  function updateLoaderUI({ percent, mbps, phase, bytesLoaded, totalBytes, nodeCount, linkCount }) {
    if (!loadingOverlayEl) return;
    const clampedPct = Math.max(0, Math.min(100, percent));
    if (loaderPercentEl) loaderPercentEl.textContent = `${clampedPct.toFixed(1)}%`;
    if (loaderBarFillEl) loaderBarFillEl.style.width = `${clampedPct}%`;

    if (loaderSpeedEl && typeof mbps === "number" && Number.isFinite(mbps) && mbps > 0) {
      loaderSpeedEl.textContent = `${mbps.toFixed(1)} MB/s`;
    }
    if (loaderPhaseEl && phase) {
      loaderPhaseEl.textContent = phase;
    }

    const parts = [];
    if (typeof bytesLoaded === "number") {
      if (typeof totalBytes === "number" && totalBytes > 0 && bytesLoaded < totalBytes) {
        parts.push(`${formatMB(bytesLoaded)} / ${formatMB(totalBytes)}`);
      } else {
        parts.push(formatMB(bytesLoaded));
      }
    }
    if (typeof nodeCount === "number" && nodeCount > 0) {
      parts.push(`${nodeCount} čvorova`);
    }
    if (typeof linkCount === "number" && linkCount > 0) {
      parts.push(`${linkCount} veza`);
    }
    if (loaderDetailEl && parts.length > 0) {
      loaderDetailEl.textContent = parts.join(" · ");
    }
  }

  function showLoaderError(msg) {
    if (loaderCardEl) loaderCardEl.classList.add("error-state");
    if (loaderPhaseEl) {
      loaderPhaseEl.textContent = msg;
      loaderPhaseEl.title = msg;
    }
    if (loaderSpeedEl) loaderSpeedEl.textContent = "GREŠKA";
  }

  function showLoadingOverlay(galaxy) {
    if (!loadingOverlayEl) return;
    delete loadingOverlayEl.dataset.dismissed;
    if (loaderCardEl) loaderCardEl.classList.remove("error-state");
    loadingOverlayEl.style.display = "flex";
    loadingOverlayEl.removeAttribute("aria-hidden");
    // Force reflow so removing fade-out animates/appears cleanly on repeat switches
    void loadingOverlayEl.offsetWidth;
    loadingOverlayEl.classList.remove("fade-out");
    updateLoaderUI({
      percent: 0,
      mbps: 0,
      phase: `Povezivanje na galaksiju ${galaxy.label}…`,
      bytesLoaded: 0,
      totalBytes: 0,
      nodeCount: 0,
    });
    if (loaderDetailEl) loaderDetailEl.textContent = "0.00 MB · 0 čvorova";
    if (loaderSpeedEl) loaderSpeedEl.textContent = "0.0 MB/s";
  }

  function dismissLoadingOverlay() {
    if (!loadingOverlayEl || loadingOverlayEl.dataset.dismissed === "1") return;
    loadingOverlayEl.dataset.dismissed = "1";
    loadingOverlayEl.classList.add("fade-out");
    loadingOverlayEl.setAttribute("aria-hidden", "true");

    const hideCompletely = () => {
      if (loadingOverlayEl.classList.contains("fade-out")) {
        loadingOverlayEl.style.display = "none";
      }
    };
    loadingOverlayEl.addEventListener("transitionend", hideCompletely, { once: true });
    setTimeout(hideCompletely, 700);
  }

  function nextFrame(timeoutMs = 60) {
    const rafPromise =
      typeof requestAnimationFrame === "function"
        ? new Promise((resolve) => requestAnimationFrame(() => resolve()))
        : Promise.resolve();
    const timerPromise = new Promise((resolve) => setTimeout(resolve, timeoutMs));
    return Promise.race([rafPromise, timerPromise]);
  }

  // Realno merenje protoka preko fetch() + ReadableStream (uz fallback na meta.graph_bytes i file://)
  async function loadGraphPayloadWithTelemetry(galaxy) {
    const tStart = performance.now();
    const phaseLabel = `Učitavanje ${galaxy.label}…`;
    updateLoaderUI({
      percent: 4,
      mbps: 0,
      phase: phaseLabel,
      bytesLoaded: 0,
      totalBytes: 0,
      nodeCount: 0,
    });

    try {
      const resp = await fetch(galaxy.dataUrl, { cache: "no-store" });
      if (!resp.ok) {
        throw new Error(`HTTP ${resp.status}`);
      }

      const headerLen = Number(resp.headers.get("Content-Length")) || 0;
      const estimatedBaseline = headerLen > 0 ? headerLen : 552000;

      let jsonText = "";
      let receivedBytes = 0;
      let measuredMbps = 0;

      if (resp.body && typeof resp.body.getReader === "function") {
        const reader = resp.body.getReader();
        const chunks = [];

        while (true) {
          const { done, value } = await reader.read();
          if (done) break;
          if (value) {
            chunks.push(value);
            receivedBytes += value.byteLength;

            const elapsedSec = Math.max((performance.now() - tStart) / 1000, 0.004);
            measuredMbps = receivedBytes / (1024 * 1024) / elapsedSec;
            const streamRatio = Math.min(0.98, receivedBytes / Math.max(receivedBytes, estimatedBaseline));

            updateLoaderUI({
              percent: 5 + streamRatio * 53, // Faza 1: 5% -> 58%
              mbps: measuredMbps,
              phase: phaseLabel,
              bytesLoaded: receivedBytes,
              totalBytes: headerLen > 0 ? headerLen : undefined,
            });
          }
        }

        const combined = new Uint8Array(receivedBytes);
        let offset = 0;
        for (const chunk of chunks) {
          combined.set(chunk, offset);
          offset += chunk.byteLength;
        }
        jsonText = new TextDecoder("utf-8").decode(combined);
      } else {
        jsonText = await resp.text();
        receivedBytes = new TextEncoder().encode(jsonText).byteLength;
      }

      const data = JSON.parse(jsonText);
      const finalBytes =
        receivedBytes ||
        (data.meta && Number(data.meta.graph_bytes)) ||
        new TextEncoder().encode(jsonText).byteLength;

      const totalFetchSec = Math.max((performance.now() - tStart) / 1000, 0.005);
      measuredMbps = finalBytes / (1024 * 1024) / totalFetchSec;

      updateLoaderUI({
        percent: 58,
        mbps: measuredMbps,
        phase: phaseLabel,
        bytesLoaded: finalBytes,
        totalBytes: finalBytes,
      });

      return { data, totalBytes: finalBytes, mbps: measuredMbps };
    } catch (fetchErr) {
      // Fallback ako je stranica otvorena direktno preko file:// bez HTTP servera
      const resolveFromGlobal = () => {
        const data = window[galaxy.fallbackGlobal];
        if (!data) return null;
        const finalBytes = (data.meta && Number(data.meta.graph_bytes)) || 1024;
        const elapsedSec = Math.max((performance.now() - tStart) / 1000, 0.008);
        const mbps = finalBytes / (1024 * 1024) / elapsedSec;
        updateLoaderUI({
          percent: 58,
          mbps,
          phase: phaseLabel,
          bytesLoaded: finalBytes,
          totalBytes: finalBytes,
        });
        return { data, totalBytes: finalBytes, mbps };
      };

      const cached = resolveFromGlobal();
      if (cached) return cached;

      return await new Promise((resolve, reject) => {
        const script = document.createElement("script");
        script.src = galaxy.fallbackUrl;
        script.onload = () => {
          const res = resolveFromGlobal();
          if (!res) {
            reject(fetchErr);
            return;
          }
          resolve(res);
        };
        script.onerror = () => reject(fetchErr);
        document.head.appendChild(script);
      });
    }
  }

  // -------------------------------------------------------------------------
  // Bezbednosne i pomoćne funkcije
  // -------------------------------------------------------------------------
  function isItemNode(node) {
    return Boolean(node && (node.type === "tweet" || node.type === "bookmark"));
  }

  function safeHttpUrl(rawUrl) {
    if (!rawUrl || typeof rawUrl !== "string") return null;
    try {
      const parsed = new URL(rawUrl, window.location.origin);
      if (parsed.protocol === "http:" || parsed.protocol === "https:") {
        return parsed.href;
      }
    } catch {
      return null;
    }
    return null;
  }

  function getEndpointId(endpoint) {
    return typeof endpoint === "object" && endpoint !== null ? endpoint.id : endpoint;
  }

  function clamp(val, min, max) {
    return Math.max(min, Math.min(max, val));
  }

  function hashString(str) {
    let h = 2166136261;
    for (let i = 0; i < str.length; i++) {
      h ^= str.charCodeAt(i);
      h = Math.imul(h, 16777619);
    }
    return h >>> 0;
  }

  function drawRoundedRectPath(c, x, y, w, h, r) {
    const radius = Math.min(r, w / 2, h / 2);
    if (typeof c.roundRect === "function") {
      c.beginPath();
      c.roundRect(x, y, w, h, radius);
      return;
    }
    c.beginPath();
    c.moveTo(x + radius, y);
    c.arcTo(x + w, y, x + w, y + h, radius);
    c.arcTo(x + w, y + h, x, y + h, radius);
    c.arcTo(x, y + h, x, y, radius);
    c.arcTo(x, y, x + w, y, radius);
    c.closePath();
  }

  function resolveNodeAccent(node) {
    if (node.type === "domain") return "turquoise";
    if (node.accent === "lime" || node.accent === "green") return "lime";
    if (node.accent === "turquoise" || node.accent === "cyan") return "turquoise";
    const c = (node.color || "").toLowerCase();
    if (c === "#a8ff00" || c === "#76ff03" || c === "#00e5c3" || c === "#ef4444" || c === "#ff6b00" || c === "#ff9500") return "lime";
    if (c === "#00f5d4" || c === "#00d8c8" || c === "#b84dff" || c === "#38bdf8" || c === "#14b8a6" || c === "#0ea5a4") return "turquoise";
    if (node.group === "srbija" || node.group === "zavere") return "lime";
    return "turquoise";
  }

  function applyTheme(themeKey, { updateUrl = false } = {}) {
    const pal = THEME_PALETTES[themeKey] || THEME_PALETTES.tech;
    state.activeTheme = pal.key;
    document.documentElement.setAttribute("data-theme", pal.key);

    for (const btn of themeButtons) {
      const active = btn.dataset.themeChoice === pal.key;
      btn.classList.toggle("active", active);
      btn.setAttribute("aria-pressed", active ? "true" : "false");
    }

    for (const n of state.rawNodes) {
      const isSecondary = (n._accent || resolveNodeAccent(n)) === "lime";
      n._primaryColor = isSecondary ? pal.limePrimary : pal.turqPrimary;
      n._secondaryColor = isSecondary ? pal.limeSecondary : pal.turqSecondary;
    }

    if (updateUrl && window.history && typeof window.history.replaceState === "function") {
      try {
        const u = new URL(window.location.href);
        u.searchParams.set("galaxy", state.activeGalaxyKey);
        u.searchParams.set("theme", pal.key);
        window.history.replaceState(null, "", u.toString());
      } catch {
        // Ignoriši u file:// kontekstu
      }
    }

    requestRender();
  }

  function enrichNodesAndLinks() {
    const pal = getActivePalette();
    state.nodeById.clear();
    const hubs = [];
    const domains = [];
    const hashtags = [];
    const tweets = [];

    for (const n of state.rawNodes) {
      const accent = resolveNodeAccent(n);
      const isLime = accent === "lime";
      const h = hashString(String(n.id));
      n._accent = accent;
      n._primaryColor = isLime ? pal.limePrimary : pal.turqPrimary;
      n._secondaryColor = isLime ? pal.limeSecondary : pal.turqSecondary;
      n._phase = (h % 628) / 100;
      n._degree = 0;
      n.driftPhase = n._phase;
      n.driftFreq = 0.35 + ((h >>> 4) % 45) / 100;
      n.orbitDir = (h >>> 8) % 2 === 0 ? 1 : -1;

      if (n.type === "topic" && n.subtype !== "hashtag") {
        n._kind = "hub";
        n._radius = Math.min(30, 15 + Math.sqrt(n.count || 1) * 2.1);
        hubs.push(n);
      } else if (n.type === "topic" && n.subtype === "hashtag") {
        n._kind = "hashtag";
        n._radius = 16;
        hashtags.push(n);
      } else if (n.type === "domain") {
        n._kind = "domain";
        n._radius = Math.min(18, 10 + Math.sqrt(n.count || 1) * 1.4);
        domains.push(n);
      } else {
        n._kind = "tweet";
        n._radius = n.has_media ? 8.5 : 6.2;
        tweets.push(n);
      }

      n.vx = 0;
      n.vy = 0;
      state.nodeById.set(n.id, n);
    }

    state.physics.hubs = hubs;
    state.physics.domains = domains;
    state.physics.hashtags = hashtags;
    state.physics.tweets = tweets;

    const resolved = [];
    const sameEventLinks = [];
    for (let i = 0; i < state.rawLinks.length; i++) {
      const l = state.rawLinks[i];
      const src = state.nodeById.get(getEndpointId(l.source));
      const tgt = state.nodeById.get(getEndpointId(l.target));
      if (!src || !tgt || src === tgt) continue;

      src._degree++;
      tgt._degree++;

      const h = hashString(`${src.id}|${tgt.id}|${l.type}`);
      const curveSign = h % 2 === 0 ? 1 : -1;
      const curveFactor =
        l.type === "same-event" ? 0.19 : l.type === "similarity" ? 0.14 : 0.08;

      const linkObj = {
        raw: l,
        source: src,
        target: tgt,
        type: l.type,
        kind: l.kind || "",
        label: l.label || "",
        weight: Number(l.weight) || 1,
        curveOffset: curveSign * curveFactor,
        phase: (h % 1000) / 1000,
      };
      resolved.push(linkObj);
      if (l.type === "same-event") {
        sameEventLinks.push(linkObj);
      }
    }
    state.resolvedLinks = resolved;
    state.physics.sameEventLinks = sameEventLinks;

    for (const n of state.rawNodes) {
      if (n._kind === "hub") {
        n.mass = 14 + Math.sqrt(n.count || n._degree || 1) * 4.2;
      } else if (n._kind === "domain") {
        n.mass = 4.5 + Math.sqrt(n.count || n._degree || 1) * 1.6;
      } else if (n._kind === "hashtag") {
        n.mass = 3.5 + Math.sqrt(n._degree || 1) * 0.9;
      } else {
        n.mass =
          1.0 +
          Math.min(3.5, (n._degree || 0) * 0.25) +
          (n.has_media ? 0.5 : 0) +
          (n.events && n.events.length ? 0.6 : 0);
      }
    }
  }

  // -------------------------------------------------------------------------
  // Radijalna konstelacija i lagana 2D force simulacija
  // -------------------------------------------------------------------------
  function distributeOnArc(items, angleStart, angleEnd, rx, ry) {
    if (items.length === 0) return;
    const span = angleEnd - angleStart;
    for (let i = 0; i < items.length; i++) {
      const t = items.length === 1 ? 0.5 : (i + 0.5) / items.length;
      const angle = angleStart + t * span;
      const jitterR = 1 + ((i % 2 === 0 ? 1 : -1) * 0.05);
      items[i].x = Math.cos(angle) * rx * jitterR;
      items[i].y = Math.sin(angle) * ry * jitterR;
      items[i]._seedX = items[i].x;
      items[i]._seedY = items[i].y;
      items[i]._seedAngle = angle;
    }
  }

  function seedMindMapLayout() {
    const { hubs, domains, hashtags, tweets } = state.physics;
    const rx = 590;
    const ry = 440;

    // Grupisanje hubova po tematskim lukovima
    const techHubs = hubs.filter((h) => h.group === "tech");
    const srbijaHubs = hubs.filter((h) => h.group === "srbija");
    const zavereHubs = hubs.filter((h) => h.group === "zavere");
    const ostaloHubs = hubs.filter((h) => h.group !== "tech" && h.group !== "srbija" && h.group !== "zavere");

    if (techHubs.length > 0 || srbijaHubs.length > 0) {
      distributeOnArc(techHubs, Math.PI * 0.64, Math.PI * 1.36, rx, ry);
      distributeOnArc(srbijaHubs, -Math.PI * 0.36, Math.PI * 0.36, rx, ry);
      distributeOnArc(zavereHubs, -Math.PI * 0.60, -Math.PI * 0.40, rx * 0.92, ry * 0.96);
      distributeOnArc(ostaloHubs, Math.PI * 0.40, Math.PI * 0.60, rx * 0.92, ry * 0.96);
    } else if (hubs.length > 0) {
      distributeOnArc(hubs, -Math.PI, Math.PI, rx, ry);
    }

    // Mapiranje tvitova na primarni hub
    const tweetPrimaryHub = new Map();
    const hubFallbackTopicLink = new Map();
    const nodeConnections = new Map();

    for (const link of state.resolvedLinks) {
      if (!nodeConnections.has(link.source.id)) nodeConnections.set(link.source.id, []);
      if (!nodeConnections.has(link.target.id)) nodeConnections.set(link.target.id, []);
      nodeConnections.get(link.source.id).push(link.target);
      nodeConnections.get(link.target.id).push(link.source);

      if (link.type === "topic") {
        if (link.source._kind === "tweet" && link.target._kind === "hub") {
          if (!hubFallbackTopicLink.has(link.source.id)) {
            hubFallbackTopicLink.set(link.source.id, link.target);
          }
        } else if (link.target._kind === "tweet" && link.source._kind === "hub") {
          if (!hubFallbackTopicLink.has(link.target.id)) {
            hubFallbackTopicLink.set(link.target.id, link.source);
          }
        }
      }
    }

    const childrenByHub = new Map();
    for (const hub of hubs) childrenByHub.set(hub.id, []);
    const orphanTweets = [];

    for (const tw of tweets) {
      let pHub = tw.primary_topic_id ? state.nodeById.get(tw.primary_topic_id) : null;
      if (!pHub || pHub._kind !== "hub") {
        pHub = hubFallbackTopicLink.get(tw.id) || null;
      }
      if (pHub) {
        tweetPrimaryHub.set(tw.id, pHub);
        childrenByHub.get(pHub.id).push(tw);
      } else {
        orphanTweets.push(tw);
      }
    }

    // Postavljanje tvitova u koncentrične radijalne prstenove oko primarnog huba
    for (const hub of hubs) {
      const list = childrenByHub.get(hub.id) || [];
      list.sort((a, b) => {
        const evA = Array.isArray(a.events) && a.events.length > 0 ? a.events[0] : "";
        const evB = Array.isArray(b.events) && b.events.length > 0 ? b.events[0] : "";
        if (evA !== evB) return evA.localeCompare(evB);
        return String(a.id).localeCompare(String(b.id));
      });

      const baseAngle = typeof hub._seedAngle === "number" ? hub._seedAngle : Math.atan2(hub.y, hub.x);
      let idx = 0;
      let ring = 0;
      while (idx < list.length) {
        const ringRadius = hub._radius + 76 + ring * 50;
        const capacity = Math.max(7, Math.floor((2 * Math.PI * ringRadius) / 48));
        const sliceCount = Math.min(capacity, list.length - idx);
        const arcSpread = sliceCount >= capacity * 0.75 ? Math.PI * 1.75 : Math.PI * 1.2;

        for (let k = 0; k < sliceCount; k++) {
          const child = list[idx++];
          const frac = sliceCount === 1 ? 0 : (k / (sliceCount - 1) - 0.5);
          const angle = baseAngle + frac * arcSpread;
          child.x = hub.x + Math.cos(angle) * ringRadius;
          child.y = hub.y + Math.sin(angle) * ringRadius;
          child._primaryHubId = hub.id;
        }
        ring++;
      }
    }

    for (let i = 0; i < orphanTweets.length; i++) {
      const a = (i / Math.max(1, orphanTweets.length)) * Math.PI * 2;
      orphanTweets[i].x = Math.cos(a) * 140;
      orphanTweets[i].y = Math.sin(a) * 140;
    }

    // Heštegovi blizu svojih povezanih tvitova/hubova
    for (let i = 0; i < hashtags.length; i++) {
      const tag = hashtags[i];
      const peers = nodeConnections.get(tag.id) || [];
      let sumX = 0;
      let sumY = 0;
      let cnt = 0;
      for (const p of peers) {
        if (typeof p.x === "number") {
          sumX += p.x;
          sumY += p.y;
          cnt++;
        }
      }
      if (cnt > 0) {
        const cx = sumX / cnt;
        const cy = sumY / cnt;
        const ang = Math.atan2(cy, cx) + ((i % 2 === 0 ? 1 : -1) * 0.08);
        const dist = Math.hypot(cx, cy) + 85;
        tag.x = Math.cos(ang) * dist;
        tag.y = Math.sin(ang) * dist;
      } else {
        const ang = (i / Math.max(1, hashtags.length)) * Math.PI * 2;
        tag.x = Math.cos(ang) * 720;
        tag.y = Math.sin(ang) * 560;
      }
    }

    // Domeni na spoljašnjem satelitskom luku blizu ugla svojih povezanih tvitova
    const domainTargets = domains.map((dom, idx) => {
      const peers = nodeConnections.get(dom.id) || [];
      let sumX = 0;
      let sumY = 0;
      let cnt = 0;
      for (const p of peers) {
        if (typeof p.x === "number") {
          sumX += p.x;
          sumY += p.y;
          cnt++;
        }
      }
      const angle =
        cnt > 0
          ? Math.atan2(sumY / cnt, sumX / cnt)
          : (idx / Math.max(1, domains.length)) * Math.PI * 2;
      return { dom, angle };
    });
    domainTargets.sort((a, b) => a.angle - b.angle);

    const minAngleGap = (Math.PI * 2) / Math.max(domains.length * 1.4, 18);
    for (let i = 1; i < domainTargets.length; i++) {
      if (domainTargets[i].angle - domainTargets[i - 1].angle < minAngleGap) {
        domainTargets[i].angle = domainTargets[i - 1].angle + minAngleGap;
      }
    }

    for (let i = 0; i < domainTargets.length; i++) {
      const { dom, angle } = domainTargets[i];
      const satRx = 940 + (i % 2) * 55;
      const satRy = 740 + (i % 2) * 45;
      dom.x = Math.cos(angle) * satRx;
      dom.y = Math.sin(angle) * satRy;
      dom._seedX = dom.x;
      dom._seedY = dom.y;
    }

    state.physics.alpha = 1.0;
  }

  function stepPhysics() {
    const alpha = state.physics.alpha;
    if (alpha < ALPHA_MIN) {
      state.physics.alpha = 0;
      return false;
    }

    const nodes = state.rawNodes;
    const nLen = nodes.length;
    const dragged = state.interaction.dragNode;

    // 1. Snažno odbijanje između hubova + blagi povratak ka radijalnom luku
    const hubs = state.physics.hubs;
    for (let i = 0; i < hubs.length; i++) {
      const a = hubs[i];
      if (typeof a._seedX === "number") {
        a.vx += (a._seedX - a.x) * 0.022 * alpha;
        a.vy += (a._seedY - a.y) * 0.022 * alpha;
      }
      for (let j = i + 1; j < hubs.length; j++) {
        const b = hubs[j];
        let dx = b.x - a.x;
        let dy = b.y - a.y;
        let d2 = dx * dx + dy * dy;
        if (d2 < 1) {
          dx = 1;
          dy = 0.5;
          d2 = 1.25;
        }
        if (d2 < 460 * 460) {
          const dist = Math.sqrt(d2);
          const force = (34000 / d2) * alpha;
          const fx = (dx / dist) * force;
          const fy = (dy / dist) * force;
          a.vx -= fx;
          a.vy -= fy;
          b.vx += fx;
          b.vy += fy;
        }
      }
    }

    // 2. Odbijanje i kolizija između svih čvorova
    const repelCutoffSq = 300 * 300;
    for (let i = 0; i < nLen; i++) {
      const a = nodes[i];
      const padA = a._kind === "hub" ? 32 : a._kind === "domain" ? 20 : a._kind === "hashtag" ? 18 : 11;

      for (let j = i + 1; j < nLen; j++) {
        const b = nodes[j];
        let dx = b.x - a.x;
        let dy = b.y - a.y;
        let d2 = dx * dx + dy * dy;
        if (d2 > repelCutoffSq) continue;
        if (d2 < 0.25) {
          dx = (i % 2 === 0 ? 1 : -1) * 0.7;
          dy = (j % 2 === 0 ? 1 : -1) * 0.7;
          d2 = dx * dx + dy * dy;
        }

        const dist = Math.sqrt(d2);
        const padB = b._kind === "hub" ? 32 : b._kind === "domain" ? 20 : b._kind === "hashtag" ? 18 : 11;
        const minDist = a._radius + b._radius + Math.max(padA, padB);

        // Coulomb odbijanje
        const charge =
          (a._kind === "hub" || b._kind === "hub" ? 2600 : 760) / Math.max(d2, 90);
        let push = charge * alpha;

        // Koliziona separacija za čistoću mind-mape
        if (dist < minDist) {
          push += ((minDist - dist) / minDist) * 3.8 * Math.max(alpha, 0.08);
        }

        const nx = dx / dist;
        const ny = dy / dist;
        const fx = nx * push;
        const fy = ny * push;

        const wA = a._kind === "hub" ? 0.35 : 1.0;
        const wB = b._kind === "hub" ? 0.35 : 1.0;
        a.vx -= fx * wA;
        a.vy -= fy * wA;
        b.vx += fx * wB;
        b.vy += fy * wB;
      }
    }

    // 3. Opruge veza (topic, same-event, similarity)
    for (let i = 0; i < state.resolvedLinks.length; i++) {
      const link = state.resolvedLinks[i];
      const a = link.source;
      const b = link.target;
      const dx = b.x - a.x;
      const dy = b.y - a.y;
      const dist = Math.hypot(dx, dy) || 1;

      let targetLen = 150;
      let strength = 0.05;

      if (link.type === "same-event") {
        targetLen = 46;
        strength = 0.16;
      } else if (link.type === "similarity") {
        targetLen = 115;
        strength = 0.028;
      } else if (link.kind === "domain") {
        targetLen = 240;
        strength = 0.032;
      } else if (link.kind === "hashtag") {
        targetLen = 96;
        strength = 0.085;
      } else {
        // curated-topic
        const isPrimary =
          (a._kind === "tweet" && a._primaryHubId === b.id) ||
          (b._kind === "tweet" && b._primaryHubId === a.id);
        targetLen = isPrimary ? 125 : 230;
        strength = isPrimary ? 0.12 : 0.025;
      }

      const delta = (dist - targetLen) * strength * alpha;
      const fx = (dx / dist) * delta;
      const fy = (dy / dist) * delta;

      const wA = a._kind === "hub" ? 0.18 : 1.0;
      const wB = b._kind === "hub" ? 0.18 : 1.0;
      a.vx += fx * wA;
      a.vy += fy * wA;
      b.vx -= fx * wB;
      b.vy -= fy * wB;
    }

    // 4. Blaga gravitacija ka centru + satelitski pojas za domene + integracija brzina
    for (let i = 0; i < nLen; i++) {
      const n = nodes[i];
      if (n === dragged) {
        n.vx = 0;
        n.vy = 0;
        continue;
      }
      if (n._kind === "domain" && typeof n._seedX === "number") {
        n.vx += (n._seedX - n.x) * 0.015 * alpha;
        n.vy += (n._seedY - n.y) * 0.015 * alpha;
      } else {
        n.vx -= n.x * 0.0035 * alpha;
        n.vy -= n.y * 0.0035 * alpha;
      }

      n.vx *= 0.78;
      n.vy *= 0.78;

      const speed = Math.hypot(n.vx, n.vy);
      if (speed > 26) {
        n.vx = (n.vx / speed) * 26;
        n.vy = (n.vy / speed) * 26;
      }

      n.x += n.vx;
      n.y += n.vy;
    }

    state.physics.alpha = alpha * (1 - ALPHA_DECAY);
    if (state.physics.alpha < ALPHA_MIN) {
      state.physics.alpha = 0;
      captureGalacticAnchors();
    }
    return true;
  }

  // -------------------------------------------------------------------------
  // Galaktička gravitacija i organsko plutanje čvorova (O(N) prostorni heš)
  // -------------------------------------------------------------------------
  const DRIFT_CELL_SIZE = 72;
  const driftGrid = new Map();
  let driftNext = new Int32Array(0);

  function captureGalacticAnchors() {
    for (let i = 0; i < state.rawNodes.length; i++) {
      const n = state.rawNodes[i];
      if (!Number.isFinite(n.x) || !Number.isFinite(n.y)) continue;
      n._homeX = n.x;
      n._homeY = n.y;
      const primaryHub =
        n._kind !== "hub" && n._primaryHubId ? state.nodeById.get(n._primaryHubId) || null : null;
      n._primaryHub = primaryHub;
      n._orbitRadius = primaryHub
        ? Math.hypot(n.x - primaryHub.x, n.y - primaryHub.y)
        : Math.hypot(n.x, n.y);
    }
  }

  function stepGalacticDrift(timeSec, dtSec, intensity = state.animIntensity) {
    const nodes = state.rawNodes;
    const nLen = nodes.length;
    if (nLen === 0 || intensity <= 0) return false;

    const dt = Math.min(Math.max(dtSec || 0.016, 0.004), 0.05);
    const dtScale = dt * 60;
    const motionAmp = 0.25 + 0.75 * intensity;
    const pulseSwing = Math.min(intensity, 1.85);

    const hubs = state.physics.hubs;
    const dragged = state.interaction.dragNode;
    const selected = state.selectedNode;
    const hovered = state.hoveredNode;

    for (let i = 0; i < nLen; i++) {
      nodes[i]._fx = 0;
      nodes[i]._fy = 0;
    }

    // 1) Gravitacija hubova po masi + pulsirajuća gravitaciona modulacija
    const gravityRangeSq = 540 * 540;
    for (let j = 0; j < hubs.length; j++) {
      const h = hubs[j];
      h._pulseGrav = 1 + 0.34 * Math.sin(timeSec * 2.3 + h._phase) * pulseSwing;
    }

    for (let i = 0; i < nLen; i++) {
      const n = nodes[i];
      if (n._kind === "hub") continue;
      const nMass = n.mass || 1;
      for (let j = 0; j < hubs.length; j++) {
        const h = hubs[j];
        const dx = h.x - n.x;
        const dy = h.y - n.y;
        const d2 = dx * dx + dy * dy;
        if (d2 >= gravityRangeSq || d2 < 1) continue;

        const dist = Math.sqrt(d2);
        const hMass = h.mass || 14;
        const fg = ((0.24 * motionAmp * hMass * (h._pulseGrav || 1)) / (d2 + 3400)) * dtScale;
        const fx = (dx / dist) * fg;
        const fy = (dy / dist) * fg;
        n._fx += fx;
        n._fy += fy;

        const recip = nMass / hMass;
        h._fx -= fx * recip;
        h._fy -= fy * recip;
      }
    }

    for (let i = 0; i < hubs.length; i++) {
      const a = hubs[i];
      for (let j = i + 1; j < hubs.length; j++) {
        const b = hubs[j];
        const dx = b.x - a.x;
        const dy = b.y - a.y;
        const d2 = dx * dx + dy * dy;
        if (d2 < 1 || d2 > 820 * 820) continue;

        const dist = Math.sqrt(d2);
        const mA = a.mass || 14;
        const mB = b.mass || 14;
        const pulseMix = 0.5 * ((a._pulseGrav || 1) + (b._pulseGrav || 1));
        const fg = ((0.12 * motionAmp * (mA + mB) * pulseMix) / (d2 + 14000)) * dtScale;
        const nx = dx / dist;
        const ny = dy / dist;
        const wA = mB / (mA + mB);
        const wB = mA / (mA + mB);
        a._fx += nx * fg * wA;
        a._fy += ny * fg * wA;
        b._fx -= nx * fg * wB;
        b._fy -= ny * fg * wB;
      }
    }

    // 2) Orbitalno vrtloženje, galaktičko plutanje i 3) elastične opruge / disanje
    for (let i = 0; i < nLen; i++) {
      const n = nodes[i];
      const primaryHub = n._primaryHub || null;
      const cx = primaryHub ? primaryHub.x : 0;
      const cy = primaryHub ? primaryHub.y : 0;
      const rx = n.x - cx;
      const ry = n.y - cy;
      const r = Math.hypot(rx, ry);

      const phase = n.driftPhase || 0;
      const freq = n.driftFreq || 0.5;
      const mass = Math.max(1, n.mass || 1);
      const massMobility = 1 / Math.pow(mass, 0.25);
      const wave = 0.65 + 0.35 * Math.sin(timeSec * 1.45 + phase);

      // Slobodno harmonijsko galaktičko plutanje (Lissajous tok)
      const floatAmp = (n._kind === "hub" ? 0.011 : 0.022) * motionAmp * massMobility;
      n._fx += Math.cos(timeSec * freq * 1.6 + phase) * floatAmp * dtScale;
      n._fy += Math.sin(timeSec * freq * 1.3 + phase * 1.37) * floatAmp * dtScale;

      if (r > 4) {
        const dir = n.orbitDir || 1;
        const tx = (-ry / r) * dir;
        const ty = (rx / r) * dir;
        const swirlAmp =
          (n._kind === "hub"
            ? 0.009
            : n._kind === "domain"
              ? 0.018
              : n._kind === "hashtag"
                ? 0.022
                : 0.032) *
          motionAmp *
          massMobility;
        n._fx += tx * swirlAmp * wave * dtScale;
        n._fy += ty * swirlAmp * wave * dtScale;

        if (Number.isFinite(n._orbitRadius)) {
          const breathAmp =
            (n._kind === "hub" ? 6.5 : n._kind === "domain" ? 9.5 : 8.0) * (0.45 + 0.55 * intensity);
          const targetR =
            n._orbitRadius + Math.sin(timeSec * freq * 2.2 + phase) * breathAmp;
          const radialErr = targetR - r;
          const kOrbit = (n._kind === "hub" ? 0.0045 : 0.0085) * (0.45 + 0.55 * intensity);
          n._fx += (rx / r) * radialErr * kOrbit * dtScale;
          n._fy += (ry / r) * radialErr * kOrbit * dtScale;
        }
      }

      if (Number.isFinite(n._homeX) && Number.isFinite(n._homeY)) {
        const kHome =
          n._kind === "hub"
            ? 0.0042
            : n._kind === "domain"
              ? 0.0022
              : n._kind === "hashtag"
                ? 0.0018
                : 0.0012;
        n._fx += (n._homeX - n.x) * kHome * dtScale;
        n._fy += (n._homeY - n.y) * kHome * dtScale;
      }
    }

    // Kohezivne opruge duž same-event veza (O(E_event))
    const sameEventLinks = state.physics.sameEventLinks || [];
    for (let i = 0; i < sameEventLinks.length; i++) {
      const link = sameEventLinks[i];
      const a = link.source;
      const b = link.target;
      const dx = b.x - a.x;
      const dy = b.y - a.y;
      const dist = Math.hypot(dx, dy) || 1;
      const delta = clamp((dist - 46) * 0.005 * motionAmp * dtScale, -0.55, 0.55);
      const fx = (dx / dist) * delta;
      const fy = (dy / dist) * delta;
      const invMA = 1 / (a.mass || 1);
      const invMB = 1 / (b.mass || 1);
      const invSum = invMA + invMB;
      a._fx += fx * (invMA / invSum) * 2;
      a._fy += fy * (invMA / invSum) * 2;
      b._fx -= fx * (invMB / invSum) * 2;
      b._fy -= fy * (invMB / invSum) * 2;
    }

    // 4) Brza prostorna heš-mreža: meko odbijanje + lokalno gravitaciono privlačenje po masi (O(N))
    driftGrid.clear();
    if (driftNext.length < nLen) {
      driftNext = new Int32Array(nLen);
    }
    for (let i = 0; i < nLen; i++) {
      const n = nodes[i];
      const gx = Math.floor(n.x / DRIFT_CELL_SIZE);
      const gy = Math.floor(n.y / DRIFT_CELL_SIZE);
      const key = (gx << 16) ^ (gy & 0xffff);
      const head = driftGrid.get(key);
      driftNext[i] = head === undefined ? -1 : head;
      driftGrid.set(key, i);
    }

    const localPullRangeSq = 128 * 128;
    for (let i = 0; i < nLen; i++) {
      const a = nodes[i];
      const gx = Math.floor(a.x / DRIFT_CELL_SIZE);
      const gy = Math.floor(a.y / DRIFT_CELL_SIZE);
      const padA =
        a._kind === "hub" ? 20 : a._kind === "domain" ? 14 : a._kind === "hashtag" ? 12 : 8;
      const mA = a.mass || 1;
      const invMA = 1 / mA;

      for (let ox = -1; ox <= 1; ox++) {
        for (let oy = -1; oy <= 1; oy++) {
          let j = driftGrid.get(((gx + ox) << 16) ^ ((gy + oy) & 0xffff));
          while (j !== undefined && j !== -1) {
            if (j > i) {
              const b = nodes[j];
              let dx = b.x - a.x;
              let dy = b.y - a.y;
              let d2 = dx * dx + dy * dy;
              const padB =
                b._kind === "hub" ? 20 : b._kind === "domain" ? 14 : b._kind === "hashtag" ? 12 : 8;
              const minDist = (a._radius || 8) + (b._radius || 8) + Math.max(padA, padB);
              const mB = b.mass || 1;
              const invMB = 1 / mB;
              const invSum = invMA + invMB;
              const wA = invMA / invSum;
              const wB = invMB / invSum;

              if (d2 < minDist * minDist) {
                if (d2 < 0.04) {
                  dx = (i % 2 === 0 ? 1 : -1) * 0.4;
                  dy = (j % 2 === 0 ? 1 : -1) * 0.4;
                  d2 = dx * dx + dy * dy;
                }
                const dist = Math.sqrt(d2);
                const overlap = (minDist - dist) / minDist;
                const push = overlap * (0.48 + 0.22 * motionAmp) * dtScale;
                const fx = (dx / dist) * push;
                const fy = (dy / dist) * push;
                a._fx -= fx * wA;
                a._fy -= fy * wA;
                b._fx += fx * wB;
                b._fy += fy * wB;
              } else if (d2 < localPullRangeSq && Math.abs(mA - mB) > 1.2) {
                const dist = Math.sqrt(d2);
                const pull = ((0.022 * motionAmp * Math.abs(mB - mA)) / (d2 + 900)) * dtScale;
                const fx = (dx / dist) * pull;
                const fy = (dy / dist) * pull;
                a._fx += fx * wA;
                a._fy += fy * wA;
                b._fx -= fx * wB;
                b._fy -= fy * wB;
              }
            }
            j = driftNext[j];
          }
        }
      }
    }

    // 5) Fokus / hover / drag prigušenje i 6) integracija sa NaN zaštitom
    const normalFriction = Math.pow(0.89, dtScale);
    const focusFriction = Math.pow(0.6, dtScale);
    const maxSpeed = (1.05 + 1.15 * intensity) * dtScale;

    for (let i = 0; i < nLen; i++) {
      const n = nodes[i];
      if (n === dragged) {
        n.vx = 0;
        n.vy = 0;
        n._homeX = n.x;
        n._homeY = n.y;
        const pHub = n._primaryHub || null;
        n._orbitRadius = pHub ? Math.hypot(n.x - pHub.x, n.y - pHub.y) : Math.hypot(n.x, n.y);
        continue;
      }

      const isFocused = n === selected || n === hovered;
      const isNeighbor =
        !isFocused &&
        ((selected && state.neighborNodeIds.has(n.id)) ||
          (hovered && state.hoveredNeighborIds.has(n.id)));

      const forceScale = isFocused ? 0.06 : isNeighbor ? 0.32 : 1.0;
      const friction = isFocused ? focusFriction : normalFriction;

      n.vx = (n.vx + n._fx * forceScale) * friction;
      n.vy = (n.vy + n._fy * forceScale) * friction;

      const speed = Math.hypot(n.vx, n.vy);
      if (speed > maxSpeed) {
        const ratio = maxSpeed / speed;
        n.vx *= ratio;
        n.vy *= ratio;
      }

      if (Number.isFinite(n.vx) && Number.isFinite(n.vy)) {
        n.x += n.vx;
        n.y += n.vy;
      } else {
        n.vx = 0;
        n.vy = 0;
      }

      if (!Number.isFinite(n.x) || !Number.isFinite(n.y)) {
        n.x = Number.isFinite(n._homeX) ? n._homeX : 0;
        n.y = Number.isFinite(n._homeY) ? n._homeY : 0;
        n.vx = 0;
        n.vy = 0;
      }
    }

    return true;
  }

  // -------------------------------------------------------------------------
  // Transformacije kamere (svet <-> ekran) i glatko fokusiranje
  // -------------------------------------------------------------------------
  function worldToScreen(wx, wy) {
    const { width, height } = state.viewport;
    const { x, y, scale } = state.camera;
    return {
      x: (wx - x) * scale + width / 2,
      y: (wy - y) * scale + height / 2,
    };
  }

  function screenToWorld(sx, sy) {
    const { width, height } = state.viewport;
    const { x, y, scale } = state.camera;
    return {
      x: (sx - width / 2) / scale + x,
      y: (sy - height / 2) / scale + y,
    };
  }

  function animateCameraTo(targetX, targetY, targetScale, duration = 420) {
    const clampedScale = clamp(targetScale, ZOOM_MIN, ZOOM_MAX);
    if (duration <= 0) {
      state.cameraAnim = null;
      state.camera.x = targetX;
      state.camera.y = targetY;
      state.camera.scale = clampedScale;
      requestRender();
      return;
    }
    state.cameraAnim = {
      startX: state.camera.x,
      startY: state.camera.y,
      startScale: state.camera.scale,
      targetX,
      targetY,
      targetScale: clampedScale,
      startTime: performance.now(),
      duration,
    };
    requestRender();
  }

  function fitGraphToViewport(animate = true) {
    if (state.rawNodes.length === 0) return;
    let minX = Infinity;
    let minY = Infinity;
    let maxX = -Infinity;
    let maxY = -Infinity;
    for (const n of state.rawNodes) {
      const pad = n._radius + (n._kind === "hub" ? 65 : 24);
      if (n.x - pad < minX) minX = n.x - pad;
      if (n.y - pad < minY) minY = n.y - pad;
      if (n.x + pad > maxX) maxX = n.x + pad;
      if (n.y + pad > maxY) maxY = n.y + pad;
    }

    const spanX = Math.max(200, maxX - minX);
    const spanY = Math.max(200, maxY - minY);
    const { width, height } = state.viewport;

    const hudLeft = width > 960 ? 320 : 24;
    const availW = Math.max(260, width - hudLeft - 48);
    const availH = Math.max(240, height - 96);
    const scale = clamp(Math.min(availW / spanX, availH / spanY) * 0.94, ZOOM_MIN, 1.35);

    const cx = (minX + maxX) / 2 - (width > 960 ? 110 / scale : 0);
    const cy = (minY + maxY) / 2;

    animateCameraTo(cx, cy, scale, animate ? 440 : 0);
  }

  function zoomByFactor(factor, anchorScreenX, anchorScreenY) {
    const sx = typeof anchorScreenX === "number" ? anchorScreenX : state.viewport.width / 2;
    const sy = typeof anchorScreenY === "number" ? anchorScreenY : state.viewport.height / 2;
    const before = screenToWorld(sx, sy);
    const nextScale = clamp(state.camera.scale * factor, ZOOM_MIN, ZOOM_MAX);
    const nextX = before.x - (sx - state.viewport.width / 2) / nextScale;
    const nextY = before.y - (sy - state.viewport.height / 2) / nextScale;

    state.cameraAnim = null;
    state.camera.x = nextX;
    state.camera.y = nextY;
    state.camera.scale = nextScale;
    requestRender();
  }

  // -------------------------------------------------------------------------
  // Bezier geometrija i hit-testing u world koordinatama
  // -------------------------------------------------------------------------
  function getLinkControlPoint(link) {
    const sx = link.source.x;
    const sy = link.source.y;
    const tx = link.target.x;
    const ty = link.target.y;
    const mx = (sx + tx) * 0.5;
    const my = (sy + ty) * 0.5;
    const dx = tx - sx;
    const dy = ty - sy;
    return {
      cx: mx - dy * link.curveOffset,
      cy: my + dx * link.curveOffset,
    };
  }

  function evalQuadraticBezier(p0x, p0y, cx, cy, p1x, p1y, t) {
    const u = 1 - t;
    return {
      x: u * u * p0x + 2 * u * t * cx + t * t * p1x,
      y: u * u * p0y + 2 * u * t * cy + t * t * p1y,
    };
  }

  function hitTestNodeAtWorld(wx, wy) {
    const minHit = 9 / Math.max(state.camera.scale, 0.3);
    const order = [
      ...state.physics.hubs,
      ...state.physics.domains,
      ...state.physics.hashtags,
      ...state.physics.tweets,
    ];

    for (let i = 0; i < order.length; i++) {
      const n = order[i];
      if (n._kind === "hashtag") {
        const hw = Math.max(36, (n.label ? n.label.length * 4.2 + 16 : 36));
        const hh = 14;
        if (Math.abs(wx - n.x) <= hw + 4 / state.camera.scale && Math.abs(wy - n.y) <= hh + 4 / state.camera.scale) {
          return n;
        }
      } else {
        const r = Math.max(n._radius + 4 / Math.max(state.camera.scale, 1), minHit);
        const dx = wx - n.x;
        const dy = wy - n.y;
        if (dx * dx + dy * dy <= r * r) {
          return n;
        }
      }
    }
    return null;
  }

  function hitTestLinkAtWorld(wx, wy) {
    const threshold = 9 / Math.max(state.camera.scale, 0.35);
    const threshSq = threshold * threshold;
    let bestLink = null;
    let bestDistSq = threshSq;

    for (let i = 0; i < state.resolvedLinks.length; i++) {
      const link = state.resolvedLinks[i];
      if (!state.activeLinkTypes.has(link.type)) continue;
      if (link.type !== "same-event" && link.type !== "similarity") continue;

      const sx = link.source.x;
      const sy = link.source.y;
      const tx = link.target.x;
      const ty = link.target.y;

      const pad = 40 + threshold;
      const minX = Math.min(sx, tx) - pad;
      const maxX = Math.max(sx, tx) + pad;
      const minY = Math.min(sy, ty) - pad;
      const maxY = Math.max(sy, ty) + pad;
      if (wx < minX || wx > maxX || wy < minY || wy > maxY) continue;

      const { cx, cy } = getLinkControlPoint(link);
      for (let s = 1; s <= 11; s++) {
        const pt = evalQuadraticBezier(sx, sy, cx, cy, tx, ty, s / 12);
        const dx = wx - pt.x;
        const dy = wy - pt.y;
        const d2 = dx * dx + dy * dy;
        if (d2 < bestDistSq) {
          bestDistSq = d2;
          bestLink = link;
        }
      }
    }
    return bestLink;
  }

  // -------------------------------------------------------------------------
  // Renderovanje 2D Canvas scene (Dark Obsidian + Turquoise + Lime)
  // -------------------------------------------------------------------------
  function isNodeActiveInFocus(node) {
    if (state.selectedNode) {
      return node.id === state.selectedNode.id || state.neighborNodeIds.has(node.id);
    }
    if (state.searchQuery) {
      return state.matchedNodeIds.has(node.id);
    }
    return true;
  }

  function getLinkHighlightState(link) {
    if (state.selectedNode) {
      return link.source.id === state.selectedNode.id || link.target.id === state.selectedNode.id
        ? "highlight"
        : "dim";
    }
    if (state.searchQuery) {
      return state.matchedNodeIds.has(link.source.id) && state.matchedNodeIds.has(link.target.id)
        ? "highlight"
        : "dim";
    }
    if (state.hoveredNode) {
      return link.source.id === state.hoveredNode.id || link.target.id === state.hoveredNode.id
        ? "highlight"
        : "dim";
    }
    if (state.hoveredLink) {
      return link === state.hoveredLink ? "highlight" : "normal";
    }
    return "normal";
  }

  function drawWorldRadarAndGrid() {
    const pal = getActivePalette();
    const { width, height } = state.viewport;
    const { x: camX, y: camY, scale } = state.camera;

    // Koncentrični radarski prstenovi oko centra (0, 0)
    const rings = [240, 480, 740, 1020];
    ctx.save();
    ctx.lineWidth = 1 / scale;
    for (let i = 0; i < rings.length; i++) {
      ctx.strokeStyle =
        i % 2 === 0
          ? `rgba(${pal.primaryRgb}, 0.055)`
          : `rgba(${pal.primarySoftRgb}, 0.035)`;
      ctx.beginPath();
      ctx.arc(0, 0, rings[i], 0, Math.PI * 2);
      ctx.stroke();
    }

    // Suptilne osovine radara
    ctx.strokeStyle = `rgba(${pal.primaryRgb}, 0.035)`;
    ctx.beginPath();
    ctx.moveTo(-1250, 0);
    ctx.lineTo(1250, 0);
    ctx.moveTo(0, -1000);
    ctx.lineTo(0, 1000);
    ctx.stroke();

    // Tačkasta mreža samo u vidljivom delu sveta
    const spacing = scale < 0.45 ? 180 : 120;
    const halfW = width / (2 * scale);
    const halfH = height / (2 * scale);
    const startX = Math.floor((camX - halfW) / spacing) * spacing;
    const endX = Math.ceil((camX + halfW) / spacing) * spacing;
    const startY = Math.floor((camY - halfH) / spacing) * spacing;
    const endY = Math.ceil((camY + halfH) / spacing) * spacing;

    const dotR = 1.15 / scale;
    ctx.fillStyle = `rgba(${pal.primarySoftRgb}, 0.12)`;
    for (let gx = startX; gx <= endX; gx += spacing) {
      for (let gy = startY; gy <= endY; gy += spacing) {
        ctx.fillRect(gx - dotR, gy - dotR, dotR * 2, dotR * 2);
      }
    }
    ctx.restore();
  }

  function drawEdges(timeSec) {
    const pal = getActivePalette();
    const scale = state.camera.scale;
    const buckets = { topic: [], similarity: [], "same-event": [] };

    for (let i = 0; i < state.resolvedLinks.length; i++) {
      const link = state.resolvedLinks[i];
      if (!state.activeLinkTypes.has(link.type)) continue;
      if (buckets[link.type]) buckets[link.type].push(link);
    }

    // 1. Topic & Domain niti
    for (const link of buckets.topic) {
      const hl = getLinkHighlightState(link);
      const { cx, cy } = getLinkControlPoint(link);
      ctx.save();
      if (hl === "dim") {
        ctx.globalAlpha = DIM_ALPHA;
        ctx.strokeStyle = `rgba(${pal.primarySoftRgb}, 0.4)`;
        ctx.lineWidth = 0.7 / scale;
      } else if (hl === "highlight") {
        ctx.strokeStyle = link.kind === "domain" ? pal.domainStroke : `rgba(${pal.primaryRgb}, 0.85)`;
        ctx.lineWidth = 1.65 / scale;
      } else {
        ctx.strokeStyle =
          link.kind === "domain"
            ? `rgba(${pal.primaryRgb}, 0.24)`
            : `rgba(${pal.primarySoftRgb}, 0.17)`;
        ctx.lineWidth = 0.9 / scale;
      }
      ctx.beginPath();
      ctx.moveTo(link.source.x, link.source.y);
      ctx.quadraticCurveTo(cx, cy, link.target.x, link.target.y);
      ctx.stroke();
      ctx.restore();
    }

    // 2. Similarity veze (suptilne isprekidane krive)
    ctx.save();
    ctx.setLineDash([5 / scale, 6 / scale]);
    for (const link of buckets.similarity) {
      const hl = getLinkHighlightState(link);
      const { cx, cy } = getLinkControlPoint(link);
      if (hl === "dim") {
        ctx.globalAlpha = DIM_ALPHA;
        ctx.strokeStyle = `rgba(${pal.primarySoftRgb}, 0.35)`;
        ctx.lineWidth = 0.75 / scale;
      } else if (hl === "highlight") {
        ctx.globalAlpha = 1;
        ctx.strokeStyle = pal.turqPrimary;
        ctx.lineWidth = 2.0 / scale;
      } else {
        ctx.globalAlpha = 1;
        ctx.strokeStyle = `rgba(${pal.primarySoftRgb}, 0.28)`;
        ctx.lineWidth = 1.05 / scale;
      }
      ctx.beginPath();
      ctx.moveTo(link.source.x, link.source.y);
      ctx.quadraticCurveTo(cx, cy, link.target.x, link.target.y);
      ctx.stroke();
    }
    ctx.restore();

    // 3. Same-event veze (svetleće pulsirajuće krive + putujuće tačke)
    for (const link of buckets["same-event"]) {
      const hl = getLinkHighlightState(link);
      const { cx, cy } = getLinkControlPoint(link);
      const sx = link.source.x;
      const sy = link.source.y;
      const tx = link.target.x;
      const ty = link.target.y;

      ctx.save();
      if (hl === "dim") {
        ctx.globalAlpha = DIM_ALPHA;
        ctx.strokeStyle = `rgba(${pal.secondaryRgb}, 0.45)`;
        ctx.lineWidth = 0.9 / scale;
      } else if (hl === "highlight") {
        ctx.strokeStyle = `rgba(${pal.secondaryRgb}, 0.35)`;
        ctx.lineWidth = 5.2 / scale;
        ctx.beginPath();
        ctx.moveTo(sx, sy);
        ctx.quadraticCurveTo(cx, cy, tx, ty);
        ctx.stroke();

        ctx.strokeStyle = pal.limePrimary;
        ctx.lineWidth = 2.3 / scale;
      } else {
        ctx.strokeStyle = `rgba(${pal.secondaryRgb}, 0.56)`;
        ctx.lineWidth = 1.45 / scale;
      }

      ctx.beginPath();
      ctx.moveTo(sx, sy);
      ctx.quadraticCurveTo(cx, cy, tx, ty);
      ctx.stroke();

      // Putujuće pulsirajuće tačke duž Bezier putanje kada je puls uključen
      if (state.pulseEnabled && state.animIntensity > 0 && hl !== "dim") {
        const dots = hl === "highlight" ? 2 : 1;
        for (let d = 0; d < dots; d++) {
          const t = (timeSec * 0.28 + link.phase + d * 0.5) % 1;
          const pt = evalQuadraticBezier(sx, sy, cx, cy, tx, ty, t);
          const dotR = (hl === "highlight" ? 3.4 : 2.5) / scale;

          ctx.fillStyle = `rgba(${pal.secondaryRgb}, 0.36)`;
          ctx.beginPath();
          ctx.arc(pt.x, pt.y, dotR * 2.1, 0, Math.PI * 2);
          ctx.fill();

          ctx.fillStyle = pal.sparkCore;
          ctx.beginPath();
          ctx.arc(pt.x, pt.y, dotR, 0, Math.PI * 2);
          ctx.fill();
        }
      }
      ctx.restore();
    }
  }

  function drawPillLabel(text, x, y, accentColor, fontSizePx, alpha = 1) {
    const pal = getActivePalette();
    const scale = state.camera.scale;
    const inv = 1 / scale;
    const deepZoomBoost = scale > 2.0 ? Math.min(1.24, 1 + (scale - 2.0) * 0.025) : 1;
    const fontSize = fontSizePx * deepZoomBoost * inv;
    ctx.save();
    ctx.globalAlpha *= alpha;
    ctx.font = `600 ${fontSize}px "Inter", "Segoe UI", system-ui, sans-serif`;
    const textW = ctx.measureText(text).width;
    const padX = 9 * inv;
    const padY = 4.5 * inv;
    const boxW = textW + padX * 2;
    const boxH = fontSize + padY * 2;
    const bx = x - boxW / 2;
    const by = y - boxH / 2;

    drawRoundedRectPath(ctx, bx, by, boxW, boxH, boxH / 2);
    ctx.fillStyle = pal.pillBg;
    ctx.fill();
    ctx.lineWidth = 1.15 * inv;
    ctx.strokeStyle = accentColor;
    ctx.stroke();

    ctx.fillStyle = pal.textPrimary;
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(text, x, y + 0.5 * inv);
    ctx.restore();
  }

  function getZoomVisualMetrics(scale) {
    const zoomFactor = clamp((scale - 0.65) / 3.2, 0, 1);
    const deepFactor = clamp((scale - 1.5) / 7.5, 0, 1);
    return {
      zoomFactor,
      deepFactor,
      glowBoost: 1 + zoomFactor * 0.45 + deepFactor * 0.45,
      ringBoost: 1 + deepFactor * 0.35,
    };
  }

  function getHoverReaction(node, timeSec) {
    const isDirectHover = node === state.hoveredNode;
    const isNeighbor = Boolean(
      !isDirectHover && state.hoveredNode && state.hoveredNeighborIds.has(node.id)
    );
    if (!isDirectHover && !isNeighbor) {
      return { isDirectHover: false, isNeighbor: false, scaleMul: 1, wobbleAmp: 0, glowExtra: 0 };
    }
    const pulseActive = state.pulseEnabled && state.animIntensity > 0;
    const amp = pulseActive ? Math.min(1.5, 0.55 + 0.5 * state.animIntensity) : 0;
    const wave = pulseActive ? Math.sin(timeSec * (isDirectHover ? 4.4 : 3.2) + node._phase) : 0;
    if (isDirectHover) {
      return {
        isDirectHover: true,
        isNeighbor: false,
        scaleMul: 1.14 + wave * 0.055 * amp,
        wobbleAmp: 0.065 + (pulseActive ? 0.035 * amp : 0),
        glowExtra: 0.28 + (pulseActive ? 0.14 * (0.5 + 0.5 * wave) * amp : 0.1),
      };
    }
    return {
      isDirectHover: false,
      isNeighbor: true,
      scaleMul: 1.06 + wave * 0.03 * amp,
      wobbleAmp: 0.03 + (pulseActive ? 0.02 * amp : 0),
      glowExtra: 0.14 + (pulseActive ? 0.08 * (0.5 + 0.5 * wave) * amp : 0.05),
    };
  }

  function drawRoundedPolygonPath(ctx2d, cx, cy, sides, radius, cornerRatio = 0.24, rotation = 0) {
    const step = (Math.PI * 2) / sides;
    const pts = [];
    for (let i = 0; i < sides; i++) {
      const a = rotation + i * step;
      pts.push({
        x: cx + Math.cos(a) * radius,
        y: cy + Math.sin(a) * radius,
      });
    }
    ctx2d.beginPath();
    for (let i = 0; i < sides; i++) {
      const prev = pts[(i - 1 + sides) % sides];
      const curr = pts[i];
      const next = pts[(i + 1) % sides];
      const p1x = curr.x + (prev.x - curr.x) * cornerRatio;
      const p1y = curr.y + (prev.y - curr.y) * cornerRatio;
      const p2x = curr.x + (next.x - curr.x) * cornerRatio;
      const p2y = curr.y + (next.y - curr.y) * cornerRatio;
      if (i === 0) ctx2d.moveTo(p1x, p1y);
      else ctx2d.lineTo(p1x, p1y);
      ctx2d.quadraticCurveTo(curr.x, curr.y, p2x, p2y);
    }
    ctx2d.closePath();
  }

  function drawOrganicBlobPath(ctx2d, cx, cy, radius, phase, timeSec, wobbleAmp = 0.055, pulseActive = true) {
    const count = 12;
    const pts = [];
    const flowPhase = pulseActive ? timeSec * 1.9 + phase : phase;
    for (let i = 0; i < count; i++) {
      const a = (i * Math.PI * 2) / count;
      // Blagi squircle faktor (4-fold) + organski talas (3-fold + 5-fold)
      const squircle = 1 + 0.045 * Math.cos(4 * a);
      const wave =
        wobbleAmp *
        (0.65 * Math.sin(3 * a + flowPhase) + 0.35 * Math.cos(5 * a - flowPhase * 0.7));
      const rr = radius * (squircle + wave);
      pts.push({
        x: cx + Math.cos(a) * rr,
        y: cy + Math.sin(a) * rr,
      });
    }
    ctx2d.beginPath();
    const firstMidX = (pts[count - 1].x + pts[0].x) * 0.5;
    const firstMidY = (pts[count - 1].y + pts[0].y) * 0.5;
    ctx2d.moveTo(firstMidX, firstMidY);
    for (let i = 0; i < count; i++) {
      const curr = pts[i];
      const next = pts[(i + 1) % count];
      const midX = (curr.x + next.x) * 0.5;
      const midY = (curr.y + next.y) * 0.5;
      ctx2d.quadraticCurveTo(curr.x, curr.y, midX, midY);
    }
    ctx2d.closePath();
  }

  function drawHubNode(node, timeSec, isHighlighted, isDimmed) {
    const pal = getActivePalette();
    const scale = state.camera.scale;
    const inv = 1 / scale;
    const zMetrics = getZoomVisualMetrics(scale);
    const hoverRx = getHoverReaction(node, timeSec);
    const r = node._radius * hoverRx.scaleMul;
    const accent = node._primaryColor;
    const sec = node._secondaryColor;
    const pulseActive = state.pulseEnabled && state.animIntensity > 0;
    const pulseAmp = pulseActive ? Math.min(1.45, 0.55 + 0.45 * state.animIntensity) : 0;
    const pulse = pulseActive ? 0.5 + 0.5 * Math.sin(timeSec * 2.3 + node._phase) : 0.4;
    const octRot = Math.PI / 8 + (hoverRx.isDirectHover && pulseActive ? Math.sin(timeSec * 1.4) * 0.06 : 0);

    ctx.save();
    ctx.globalAlpha = isDimmed ? DIM_ALPHA : 1;

    // Spoljašnji meki glow oreol (zoom-reaktivan)
    const haloR = r * (1.82 + zMetrics.zoomFactor * 0.35 + pulse * (0.25 * (pulseActive ? pulseAmp : 1)) + hoverRx.glowExtra);
    const grad = ctx.createRadialGradient(node.x, node.y, r * 0.52, node.x, node.y, haloR);
    grad.addColorStop(
      0,
      node._accent === "lime"
        ? `rgba(${pal.secondaryRgb}, ${Math.min(0.5, 0.24 * zMetrics.glowBoost + hoverRx.glowExtra * 0.45)})`
        : `rgba(${pal.primaryRgb}, ${Math.min(0.5, 0.24 * zMetrics.glowBoost + hoverRx.glowExtra * 0.45)})`
    );
    grad.addColorStop(1, "rgba(0, 0, 0, 0)");
    ctx.fillStyle = grad;
    ctx.beginPath();
    ctx.arc(node.x, node.y, haloR, 0, Math.PI * 2);
    ctx.fill();

    // Segmentirani spoljašnji satelitski halo
    const satR = r + 6.5 + (pulseActive ? pulse * 2.4 * pulseAmp : 0) + hoverRx.glowExtra * 6;
    const rotOffset = pulseActive ? timeSec * 0.24 + node._phase : node._phase;
    ctx.strokeStyle = sec;
    ctx.lineWidth = (isHighlighted ? 2.2 : 1.45) * zMetrics.ringBoost * inv;
    ctx.globalAlpha = (isDimmed ? DIM_ALPHA : 1) * Math.min(1, 0.46 + pulse * 0.34 + zMetrics.zoomFactor * 0.14 + hoverRx.glowExtra * 0.4);
    for (let s = 0; s < 3; s++) {
      const a0 = rotOffset + (s * Math.PI * 2) / 3;
      ctx.beginPath();
      ctx.arc(node.x, node.y, satR, a0, a0 + Math.PI * 0.44);
      ctx.stroke();
    }

    // Zaobljeni oktagon: spoljašnji okvir + unutrašnji preliv pri dubljem zumu
    ctx.globalAlpha = isDimmed ? DIM_ALPHA : 1;
    drawRoundedPolygonPath(ctx, node.x, node.y, 8, r, 0.24, octRot);
    if (scale >= 1.1 || isHighlighted || hoverRx.isNeighbor) {
      const innerGrad = ctx.createRadialGradient(node.x, node.y, 1, node.x, node.y, r);
      innerGrad.addColorStop(
        0,
        node._accent === "lime"
          ? `rgba(${pal.secondaryRgb}, ${0.14 + zMetrics.deepFactor * 0.14})`
          : `rgba(${pal.primaryRgb}, ${0.14 + zMetrics.deepFactor * 0.14})`
      );
      innerGrad.addColorStop(1, pal.coreDark);
      ctx.fillStyle = innerGrad;
    } else {
      ctx.fillStyle = pal.coreDark;
    }
    ctx.fill();
    ctx.lineWidth = (isHighlighted ? 3.1 : 2.3) * zMetrics.ringBoost * inv;
    ctx.strokeStyle = accent;
    ctx.stroke();

    // Drugi unutrašnji okvir oktagona (vidljiv pri srednjem/dubokom zumu ili hoveru)
    if (scale >= 0.72 || isHighlighted || hoverRx.isNeighbor) {
      drawRoundedPolygonPath(ctx, node.x, node.y, 8, r * 0.72, 0.22, octRot);
      ctx.lineWidth = (1.15 + zMetrics.deepFactor * 0.45) * inv;
      ctx.strokeStyle = sec;
      ctx.globalAlpha = (isDimmed ? DIM_ALPHA : 1) * (0.48 + zMetrics.zoomFactor * 0.32 + hoverRx.glowExtra * 0.4);
      ctx.stroke();
      ctx.globalAlpha = isDimmed ? DIM_ALPHA : 1;
    }

    // Mikro-zupci / tačke po obodu oktagona
    if (scale >= 0.85 || isHighlighted || hoverRx.isNeighbor) {
      const toothR = r + 2.4 * inv;
      const dotSize = Math.max(1.2 * inv, Math.min(2.8 * inv, r * 0.12));
      ctx.fillStyle = sec;
      for (let t = 0; t < 8; t++) {
        const ta = octRot + (t * Math.PI) / 4;
        const tx = node.x + Math.cos(ta) * toothR;
        const ty = node.y + Math.sin(ta) * toothR;
        ctx.beginPath();
        ctx.arc(tx, ty, dotSize, 0, Math.PI * 2);
        ctx.fill();
      }
    }

    // Jezgro oktagona
    drawRoundedPolygonPath(ctx, node.x, node.y, 8, Math.max(3.2, r * 0.28), 0.25, octRot);
    ctx.fillStyle = accent;
    ctx.fill();

    // Mali count badge u gornjem desnom uglu hub okvira
    const countText = String(node.count || 0);
    const badgeX = node.x + r * 0.78;
    const badgeY = node.y - r * 0.78;
    const badgeFont = 9.5 * inv;
    ctx.font = `700 ${badgeFont}px "Inter", "Segoe UI", sans-serif`;
    const bw = Math.max(17 * inv, ctx.measureText(countText).width + 8 * inv);
    const bh = 15 * inv;
    drawRoundedRectPath(ctx, badgeX - bw / 2, badgeY - bh / 2, bw, bh, bh / 2);
    ctx.fillStyle = pal.coreDark;
    ctx.fill();
    ctx.lineWidth = 1.2 * inv;
    ctx.strokeStyle = accent;
    ctx.stroke();
    ctx.fillStyle = accent;
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(countText, badgeX, badgeY + 0.4 * inv);

    // Oznaka huba (Label · N)
    const labelStr = `${node.label} · ${node.count || 0}`;
    drawPillLabel(labelStr, node.x, node.y + r + 17 * inv, accent, 12, isDimmed ? DIM_ALPHA : 0.96);

    ctx.restore();
  }

  function drawHashtagNode(node, isHighlighted, isDimmed) {
    const pal = getActivePalette();
    const scale = state.camera.scale;
    const inv = 1 / scale;
    const accent = node._primaryColor;
    const label = node.label || "#tag";

    ctx.save();
    ctx.globalAlpha = isDimmed ? DIM_ALPHA : 1;
    const fontSize = 10.5 * inv;
    ctx.font = `600 ${fontSize}px "Inter", "Segoe UI", sans-serif`;
    const tw = ctx.measureText(label).width;
    const w = tw + 16 * inv;
    const h = 20 * inv;

    drawRoundedRectPath(ctx, node.x - w / 2, node.y - h / 2, w, h, h / 2);
    ctx.fillStyle = pal.coreDark;
    ctx.fill();
    ctx.lineWidth = (isHighlighted ? 2.1 : 1.35) * inv;
    ctx.strokeStyle = accent;
    ctx.stroke();

    ctx.fillStyle = accent;
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(label, node.x, node.y + 0.5 * inv);
    ctx.restore();
  }

  function drawDomainNode(node, timeSec, isHighlighted, isDimmed) {
    const pal = getActivePalette();
    const scale = state.camera.scale;
    const inv = 1 / scale;
    const zMetrics = getZoomVisualMetrics(scale);
    const hoverRx = getHoverReaction(node, timeSec);
    const r = node._radius * hoverRx.scaleMul;
    const accent = pal.domainStroke;
    const pulseActive = state.pulseEnabled && state.animIntensity > 0;
    const pulse = pulseActive ? 0.5 + 0.5 * Math.sin(timeSec * 2.0 + node._phase) : 0.4;

    ctx.save();
    ctx.globalAlpha = isDimmed ? DIM_ALPHA : 1;

    // Svetleći oreol (jači pri dubljem zumu i hoveru)
    const haloR = r * (2.05 + zMetrics.zoomFactor * 0.4 + hoverRx.glowExtra);
    const grad = ctx.createRadialGradient(node.x, node.y, 1, node.x, node.y, haloR);
    grad.addColorStop(
      0,
      `rgba(${pal.primaryRgb}, ${Math.min(0.52, (0.24 + pulse * 0.12) * zMetrics.glowBoost + hoverRx.glowExtra * 0.4)})`
    );
    grad.addColorStop(1, "rgba(0, 0, 0, 0)");
    ctx.fillStyle = grad;
    ctx.beginPath();
    ctx.arc(node.x, node.y, haloR, 0, Math.PI * 2);
    ctx.fill();

    // Zaobljeni romb / dijamant oblik (4 temena)
    drawRoundedPolygonPath(ctx, node.x, node.y, 4, r * 1.12, 0.25, 0);
    if (scale >= 1.1 || isHighlighted || hoverRx.isNeighbor) {
      const dGrad = ctx.createRadialGradient(node.x, node.y, 1, node.x, node.y, r * 1.12);
      dGrad.addColorStop(0, `rgba(${pal.primaryRgb}, ${0.18 + zMetrics.deepFactor * 0.16})`);
      dGrad.addColorStop(1, pal.coreDark);
      ctx.fillStyle = dGrad;
    } else {
      ctx.fillStyle = pal.coreDark;
    }
    ctx.fill();
    ctx.lineWidth = (isHighlighted ? 2.45 : 1.75) * zMetrics.ringBoost * inv;
    ctx.strokeStyle = accent;
    ctx.stroke();

    // Unutrašnji dijamantski okvir pri većem zumu ili hoveru
    if (scale >= 1.05 || isHighlighted || hoverRx.isNeighbor) {
      drawRoundedPolygonPath(ctx, node.x, node.y, 4, r * 0.72, 0.22, 0);
      ctx.lineWidth = (1.0 + zMetrics.deepFactor * 0.35) * inv;
      ctx.strokeStyle = pal.turqSecondary;
      ctx.globalAlpha = (isDimmed ? DIM_ALPHA : 1) * (0.52 + zMetrics.zoomFactor * 0.3);
      ctx.stroke();
      ctx.globalAlpha = isDimmed ? DIM_ALPHA : 1;
    }

    // Kristalno jezgro u centru
    drawRoundedPolygonPath(ctx, node.x, node.y, 4, Math.max(2.6, r * 0.32), 0.2, 0);
    ctx.fillStyle = accent;
    ctx.fill();

    if (scale >= 0.42 || isHighlighted || hoverRx.isNeighbor) {
      const labelAlpha = scale >= 1.2 || isHighlighted ? 0.98 : 0.92;
      drawPillLabel(`↗ ${node.label}`, node.x, node.y + r + 14 * inv, pal.turqSecondary, 10.5, labelAlpha);
    }
    ctx.restore();
  }

  function drawTweetNode(node, timeSec, isHighlighted, isDimmed) {
    const pal = getActivePalette();
    const scale = state.camera.scale;
    const inv = 1 / scale;
    const zMetrics = getZoomVisualMetrics(scale);
    const hoverRx = getHoverReaction(node, timeSec);
    const r = node._radius * hoverRx.scaleMul;
    const accent = node._primaryColor;
    const pulseActive = state.pulseEnabled && state.animIntensity > 0;
    const pulseAmp = pulseActive ? Math.min(1.45, 0.55 + 0.45 * state.animIntensity) : 0;
    const pulse = pulseActive ? 0.5 + 0.5 * Math.sin(timeSec * 3.1 + node._phase) : 0.4;
    const blobWobble = hoverRx.isDirectHover
      ? hoverRx.wobbleAmp
      : hoverRx.isNeighbor
        ? hoverRx.wobbleAmp
        : 0.042 + (pulseActive ? 0.014 * pulseAmp : 0);

    ctx.save();
    ctx.globalAlpha = isDimmed ? DIM_ALPHA : 1;

    // Zoom-reaktivan ili hover svetlosni oreol
    if (scale >= 1.15 || isHighlighted || hoverRx.isNeighbor) {
      const auraR = r * (1.75 + zMetrics.deepFactor * 0.45 + hoverRx.glowExtra);
      const auraGrad = ctx.createRadialGradient(node.x, node.y, r * 0.3, node.x, node.y, auraR);
      auraGrad.addColorStop(
        0,
        node._accent === "lime"
          ? `rgba(${pal.secondaryRgb}, ${Math.min(0.45, 0.18 * zMetrics.glowBoost + hoverRx.glowExtra * 0.55)})`
          : `rgba(${pal.primaryRgb}, ${Math.min(0.45, 0.18 * zMetrics.glowBoost + hoverRx.glowExtra * 0.55)})`
      );
      auraGrad.addColorStop(1, "rgba(0, 0, 0, 0)");
      ctx.fillStyle = auraGrad;
      ctx.beginPath();
      ctx.arc(node.x, node.y, auraR, 0, Math.PI * 2);
      ctx.fill();
    }

    // Pulsirajući satelitski organski obris ako objava ima medije
    if (node.has_media) {
      const ringR = r + 3.6 + (pulseActive ? pulse * 2.3 * pulseAmp : 0);
      drawOrganicBlobPath(ctx, node.x, node.y, ringR, node._phase + 0.7, timeSec, blobWobble * 0.9, pulseActive);
      ctx.strokeStyle = pal.limeSecondary;
      ctx.globalAlpha = (isDimmed ? DIM_ALPHA : 1) * Math.min(1, 0.44 + pulse * 0.42 + zMetrics.zoomFactor * 0.14);
      ctx.lineWidth = (isHighlighted ? 2.0 : 1.3) * zMetrics.ringBoost * inv;
      ctx.stroke();
      ctx.globalAlpha = isDimmed ? DIM_ALPHA : 1;
    }

    // Prsten selekcije / hovera (organski obris za aktivni fokus)
    if (isHighlighted || hoverRx.isNeighbor) {
      drawOrganicBlobPath(
        ctx,
        node.x,
        node.y,
        r + (isHighlighted ? 5.8 : 4.0) * inv,
        node._phase,
        timeSec,
        blobWobble,
        pulseActive
      );
      ctx.strokeStyle = isHighlighted ? pal.highlightRing : accent;
      ctx.globalAlpha = (isDimmed ? DIM_ALPHA : 1) * (isHighlighted ? 0.92 : 0.52);
      ctx.lineWidth = (isHighlighted ? 1.65 : 1.2) * inv;
      ctx.stroke();
      ctx.globalAlpha = isDimmed ? DIM_ALPHA : 1;
    }

    // Organski squircle/blob obris ćelije + unutrašnji preliv pri dubokom zumu
    drawOrganicBlobPath(ctx, node.x, node.y, r, node._phase, timeSec, blobWobble, pulseActive);
    if (scale >= 1.25 || isHighlighted || hoverRx.isNeighbor) {
      const cellGrad = ctx.createRadialGradient(node.x, node.y, r * 0.15, node.x, node.y, r * 1.1);
      cellGrad.addColorStop(
        0,
        node._accent === "lime"
          ? `rgba(${pal.secondaryRgb}, ${0.22 + zMetrics.deepFactor * 0.18})`
          : `rgba(${pal.primaryRgb}, ${0.22 + zMetrics.deepFactor * 0.18})`
      );
      cellGrad.addColorStop(1, pal.coreDark);
      ctx.fillStyle = cellGrad;
    } else {
      ctx.fillStyle = pal.coreDark;
    }
    ctx.fill();
    ctx.lineWidth = (isHighlighted ? 2.65 : 1.85) * zMetrics.ringBoost * inv;
    ctx.strokeStyle = accent;
    ctx.stroke();

    // Unutrašnje organsko jezgro
    drawOrganicBlobPath(ctx, node.x, node.y, r * 0.5, node._phase + 1.1, timeSec, blobWobble * 0.7, pulseActive);
    ctx.fillStyle = accent;
    ctx.fill();

    // Mikro-impuls prsten unutar jezgra pri dubokom zumu ili direktnom hoveru
    if ((scale >= 2.2 || hoverRx.isDirectHover) && pulseActive) {
      const microR = r * (0.24 + 0.14 * pulse);
      ctx.beginPath();
      ctx.arc(node.x, node.y, microR, 0, Math.PI * 2);
      ctx.fillStyle = pal.sparkCore;
      ctx.globalAlpha = (isDimmed ? DIM_ALPHA : 1) * (0.45 + 0.4 * zMetrics.deepFactor);
      ctx.fill();
      ctx.globalAlpha = isDimmed ? DIM_ALPHA : 1;
    }

    // Sitni media bedž u gornjem desnom uglu za objave sa slikom/videom
    if (node.has_media) {
      const mx = node.x + r * 0.85;
      const my = node.y - r * 0.85;
      const ms = 4.2;
      drawRoundedRectPath(ctx, mx - ms / 2, my - ms / 2, ms, ms, 1.4);
      ctx.fillStyle = pal.limePrimary;
      ctx.fill();
      ctx.lineWidth = 0.8 * inv;
      ctx.strokeStyle = pal.coreDark;
      ctx.stroke();
    }

    // Skraćena oznaka naslova kada je zumirano >= 1.35 ili pri hoveru/selekciji/pretrazi
    const showTitle =
      scale >= 1.35 ||
      isHighlighted ||
      hoverRx.isNeighbor ||
      (state.searchQuery && state.matchedNodeIds.has(node.id));
    if (showTitle) {
      const rawTitle = (node.title || node.label || node.screen_name || node.author || "").trim();
      const maxChars = scale >= 3.2 ? 56 : 34;
      const trimmed = rawTitle.length > maxChars ? `${rawTitle.slice(0, maxChars).trimEnd()}…` : rawTitle;
      if (trimmed) {
        drawPillLabel(trimmed, node.x, node.y + r + 13 * inv, accent, 10, 0.92);
      }
    }

    ctx.restore();
  }

  function getHoverCountdownProgress(nowMs = performance.now()) {
    if (!state.hoveredNode || state.hoverEnterTime <= 0) return 0;
    return clamp((nowMs - state.hoverEnterTime) / HOVER_CLICK_DELAY_MS, 0, 1);
  }

  function drawHoverCountdownArc(node, nowMs) {
    if (!node || state.hoverEnterTime <= 0) return;
    const progress = getHoverCountdownProgress(nowMs);
    const pal = getActivePalette();
    const inv = 1 / state.camera.scale;
    const baseR = (node._radius || 8) + 9 * inv;

    ctx.save();
    ctx.beginPath();
    ctx.arc(node.x, node.y, baseR, 0, Math.PI * 2);
    ctx.strokeStyle = `rgba(${pal.primaryRgb}, 0.25)`;
    ctx.lineWidth = 2.0 * inv;
    ctx.stroke();

    if (progress > 0) {
      const startAngle = -Math.PI / 2;
      const endAngle = startAngle + progress * Math.PI * 2;
      ctx.beginPath();
      ctx.arc(node.x, node.y, baseR, startAngle, endAngle);
      ctx.strokeStyle = progress >= 1 ? pal.limePrimary : pal.turqPrimary;
      ctx.lineWidth = (progress >= 1 ? 2.8 : 2.4) * inv;
      ctx.stroke();
    }
    ctx.restore();
  }

  function drawNodes(timeSec) {
    const hasFocus = Boolean(state.selectedNode || state.searchQuery);
    const drawBuckets = [
      state.physics.tweets,
      state.physics.hashtags,
      state.physics.domains,
      state.physics.hubs,
    ];

    const topNodes = [];
    for (const bucket of drawBuckets) {
      for (let i = 0; i < bucket.length; i++) {
        const n = bucket[i];
        const isHighlighted = n === state.selectedNode || n === state.hoveredNode;
        if (isHighlighted) {
          topNodes.push(n);
          continue;
        }
        const isDimmed = hasFocus && !isNodeActiveInFocus(n);
        if (n._kind === "hub") drawHubNode(n, timeSec, false, isDimmed);
        else if (n._kind === "hashtag") drawHashtagNode(n, false, isDimmed);
        else if (n._kind === "domain") drawDomainNode(n, timeSec, false, isDimmed);
        else drawTweetNode(n, timeSec, false, isDimmed);
      }
    }

    // Selektovani i hoverovani čvorovi uvek na vrhu
    const nowMs = performance.now();
    for (const n of topNodes) {
      if (n._kind === "hub") drawHubNode(n, timeSec, true, false);
      else if (n._kind === "hashtag") drawHashtagNode(n, true, false);
      else if (n._kind === "domain") drawDomainNode(n, timeSec, true, false);
      else drawTweetNode(n, timeSec, true, false);
      if (n === state.hoveredNode) {
        drawHoverCountdownArc(n, nowMs);
      }
    }
  }

  function renderFrame() {
    if (!ctx || !canvasEl) return;
    const { width, height, dpr } = state.viewport;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, width, height);

    ctx.save();
    ctx.translate(width / 2, height / 2);
    ctx.scale(state.camera.scale, state.camera.scale);
    ctx.translate(-state.camera.x, -state.camera.y);

    const timeSec = state.animPhaseTime;
    drawWorldRadarAndGrid();
    drawEdges(timeSec);
    drawNodes(timeSec);

    ctx.restore();
  }

  // -------------------------------------------------------------------------
  // Event-driven / Animation Loop kontrola (0% CPU kada je puls OFF i mirno)
  // -------------------------------------------------------------------------
  function tickCameraAnimation(nowMs) {
    const anim = state.cameraAnim;
    if (!anim) return false;
    const elapsed = nowMs - anim.startTime;
    const rawT = clamp(elapsed / anim.duration, 0, 1);
    const ease = 1 - Math.pow(1 - rawT, 3);

    state.camera.x = anim.startX + (anim.targetX - anim.startX) * ease;
    state.camera.y = anim.startY + (anim.targetY - anim.startY) * ease;
    state.camera.scale = anim.startScale + (anim.targetScale - anim.startScale) * ease;

    if (rawT >= 1) {
      state.cameraAnim = null;
      return false;
    }
    return true;
  }

  function loop(nowMs) {
    state.rafId = 0;
    const dtSec = state.lastFrameMs > 0 ? (nowMs - state.lastFrameMs) * 0.001 : 0.016;
    state.lastFrameMs = nowMs;

    const animActive = state.pulseEnabled && state.animIntensity > 0;
    if (animActive) {
      const clampedDt = Math.min(Math.max(dtSec, 0.001), 0.05);
      state.animPhaseTime += clampedDt * state.animIntensity;
    }

    const physicsMoved = state.physics.alpha >= ALPHA_MIN ? stepPhysics() : false;
    const driftMoved =
      animActive && state.physics.alpha < ALPHA_MIN && state.rawNodes.length > 0
        ? stepGalacticDrift(state.animPhaseTime, dtSec, state.animIntensity)
        : false;
    const camMoved = tickCameraAnimation(nowMs);
    const hoverProgress = getHoverCountdownProgress(nowMs);
    const hoverCountdownActive = Boolean(state.hoveredNode) && hoverProgress < 1;
    syncHoverProgressUI(nowMs);

    const mustDraw =
      state.needsRender || physicsMoved || driftMoved || camMoved || animActive || hoverCountdownActive;

    if (mustDraw) {
      state.needsRender = false;
      renderFrame();
    }

    const shouldContinue =
      animActive ||
      state.physics.alpha >= ALPHA_MIN ||
      state.cameraAnim !== null ||
      hoverCountdownActive ||
      state.needsRender;

    if (shouldContinue) {
      state.rafId = requestAnimationFrame(loop);
    } else {
      state.lastFrameMs = 0;
    }
  }

  function requestRender() {
    state.needsRender = true;
    if (!state.rafId && state.initialized) {
      state.rafId = requestAnimationFrame(loop);
    }
  }

  function reheatPhysics(alphaValue = 0.22) {
    if (state.physics.alpha < alphaValue) {
      state.physics.alpha = alphaValue;
    }
    requestRender();
  }

  function updateCanvasSize() {
    if (!canvasEl || !containerEl) return;
    const rect = containerEl.getBoundingClientRect();
    const width = Math.max(1, Math.round(rect.width || window.innerWidth));
    const height = Math.max(1, Math.round(rect.height || window.innerHeight));
    const dpr = Math.min(window.devicePixelRatio || 1, 2.5);

    state.viewport = { width, height, dpr };
    canvasEl.width = Math.round(width * dpr);
    canvasEl.height = Math.round(height * dpr);
    canvasEl.style.width = `${width}px`;
    canvasEl.style.height = `${height}px`;
    requestRender();
  }

  // -------------------------------------------------------------------------
  // „Faded Preview“ lebdeća glassmorphism kartica pri prelasku mišem
  // -------------------------------------------------------------------------
  function positionPreviewCard() {
    if (!previewEl) return;
    const offset = 20;
    const rect = previewEl.getBoundingClientRect();
    const w = rect.width || 336;
    const h = rect.height || 220;

    let x = state.mouseX + offset;
    let y = state.mouseY + offset;

    if (x + w + 16 > window.innerWidth) {
      x = Math.max(16, state.mouseX - w - offset);
    }
    if (y + h + 16 > window.innerHeight) {
      y = Math.max(16, window.innerHeight - h - 16);
    }

    previewEl.style.transform = `translate3d(${Math.round(x)}px, ${Math.round(y)}px, 0) scale(1)`;
  }

  function renderTagPills(container, items, extraClass = "") {
    if (!container) return;
    container.replaceChildren();
    for (const label of items.slice(0, 5)) {
      const span = document.createElement("span");
      span.className = `preview-tag ${extraClass}`.trim();
      span.textContent = label;
      container.appendChild(span);
    }
  }

  function syncHoverProgressUI(nowMs = performance.now()) {
    if (!previewHoverProgressEl || !previewHoverFillEl) return;
    if (!state.hoveredNode || state.hoverEnterTime <= 0) {
      previewHoverProgressEl.classList.add("hidden");
      previewHoverProgressEl.classList.remove("ready");
      if (previewEl) previewEl.classList.remove("hover-ready");
      previewHoverFillEl.style.width = "0%";
      return;
    }
    const progress = getHoverCountdownProgress(nowMs);
    const isReady = progress >= 1;
    previewHoverProgressEl.classList.remove("hidden");
    previewHoverProgressEl.classList.toggle("ready", isReady);
    if (previewEl) previewEl.classList.toggle("hover-ready", isReady);
    previewHoverFillEl.style.width = `${Math.round(progress * 100)}%`;
  }

  function hidePreviewCard() {
    if (!previewEl) return;
    previewEl.classList.remove("visible");
    previewEl.setAttribute("aria-hidden", "true");
  }

  function showPreviewCard() {
    if (!previewEl) return;
    previewEl.classList.add("visible");
    previewEl.setAttribute("aria-hidden", "false");
    positionPreviewCard();
  }

  function handleNodeHover(node) {
    if (state.hoveredNode === node) {
      if (node && previewEl && !previewEl.classList.contains("visible")) {
        showPreviewCard();
      }
      return;
    }
    state.hoveredNode = node || null;
    state.hoverEnterTime = node ? performance.now() : 0;
    state.hoveredNeighborIds.clear();
    if (node) {
      state.hoveredLink = null;
      for (let i = 0; i < state.resolvedLinks.length; i++) {
        const link = state.resolvedLinks[i];
        if (!state.activeLinkTypes.has(link.type)) continue;
        if (link.source.id === node.id) state.hoveredNeighborIds.add(link.target.id);
        else if (link.target.id === node.id) state.hoveredNeighborIds.add(link.source.id);
      }
    }

    if (containerEl) {
      containerEl.style.cursor = node ? "pointer" : "grab";
    }
    syncHoverProgressUI(state.hoverEnterTime || performance.now());
    requestRender();

    if (!node) {
      hidePreviewCard();
      return;
    }

    const nodeKey = String(node.id);
    if (previewEl && previewEl.dataset.previewKey === nodeKey) {
      showPreviewCard();
      return;
    }
    if (previewEl) previewEl.dataset.previewKey = nodeKey;

    if (previewMediaWrap) previewMediaWrap.classList.add("hidden");
    if (previewMediaImg) previewMediaImg.removeAttribute("src");
    if (previewTagsEl) previewTagsEl.replaceChildren();

    if (isItemNode(node)) {
      const isBookmark = node.type === "bookmark";
      if (previewBadgeEl) previewBadgeEl.textContent = node.primary_topic || (isBookmark ? "BOOKMARK" : "TVIT");
      if (previewDateEl) previewDateEl.textContent = node.date || "";
      if (previewAuthorEl) {
        previewAuthorEl.textContent = isBookmark
          ? node.title || node.author || node.screen_name || (Array.isArray(node.domains) && node.domains[0]) || "Web bookmark"
          : node.author || node.screen_name || node.title || "";
      }

      const rawTxt = (node.text || node.note || node.description || "").trim();
      const snippet = rawTxt
        ? rawTxt.length > 220
          ? `${rawTxt.slice(0, 220).trimEnd()}…`
          : rawTxt
        : isBookmark
          ? "(Bookmark bez dodatnog opisa)"
          : "(Objava sadrži samo sliku ili video medij)";
      if (previewTextEl) previewTextEl.textContent = snippet;

      if (Array.isArray(node.media) && node.media.length > 0 && previewMediaImg && previewMediaWrap) {
        const safeMedia = safeHttpUrl(node.media[0]);
        if (safeMedia) {
          previewMediaImg.onerror = () => {
            previewMediaWrap.classList.add("hidden");
            previewMediaImg.removeAttribute("src");
          };
          previewMediaImg.src = safeMedia;
          previewMediaWrap.classList.remove("hidden");
        }
      }

      renderTagPills(previewTagsEl, node.topics || []);
      if (previewTagsEl) {
        for (const dom of (node.domains || []).slice(0, 2)) {
          const dSpan = document.createElement("span");
          dSpan.className = "preview-tag domain";
          dSpan.textContent = `↗ ${dom}`;
          previewTagsEl.appendChild(dSpan);
        }
      }
    } else if (node.type === "topic") {
      if (previewBadgeEl) previewBadgeEl.textContent = node.subtype === "hashtag" ? "HEŠTEG" : "HUB TEMA";
      if (previewDateEl) previewDateEl.textContent = `${node.count || 0} objava`;
      if (previewAuthorEl) previewAuthorEl.textContent = node.label;
      if (previewTextEl) {
        previewTextEl.textContent =
          "Klikni na čvor teme za fokusiranje svih povezanih objava i pregled detalja u bočnom panelu.";
      }
    } else if (node.type === "domain") {
      if (previewBadgeEl) previewBadgeEl.textContent = "EKSTERNI DOMEN";
      if (previewDateEl) previewDateEl.textContent = `${node.count || 0} objava`;
      if (previewAuthorEl) previewAuthorEl.textContent = node.label;
      if (previewTextEl) {
        previewTextEl.textContent =
          "Klikni za listu svih sačuvanih objava koje dele linkove sa ovog domena.";
      }
    }

    showPreviewCard();
  }

  function handleLinkHover(link) {
    if (state.hoveredNode) return;
    if (state.hoveredLink === link) return;
    state.hoveredLink = link || null;

    if (containerEl) {
      containerEl.style.cursor = link ? "pointer" : "grab";
    }
    requestRender();

    if (!link || (link.type !== "same-event" && link.type !== "similarity")) {
      hidePreviewCard();
      return;
    }

    if (previewEl) delete previewEl.dataset.previewKey;
    if (previewMediaWrap) previewMediaWrap.classList.add("hidden");
    if (previewMediaImg) previewMediaImg.removeAttribute("src");
    if (previewTagsEl) previewTagsEl.replaceChildren();

    if (previewBadgeEl) {
      previewBadgeEl.textContent = link.type === "same-event" ? "ISTI DOGAĐAJ" : "VEZA SLIČNOSTI";
    }
    if (previewDateEl) previewDateEl.textContent = "";
    if (previewAuthorEl) previewAuthorEl.textContent = link.label || "Povezane objave";
    if (previewTextEl) {
      const s = link.source;
      const t = link.target;
      previewTextEl.textContent = `${s.screen_name || s.title || s.label}  ⟷  ${t.screen_name || t.title || t.label}`;
    }

    showPreviewCard();
  }

  // -------------------------------------------------------------------------
  // Klik na čvor: glatki fokus kamere i bočni Inspektor panel
  // -------------------------------------------------------------------------
  function focusCameraOnNode(node) {
    if (!node || typeof node.x !== "number") return;
    const targetScale =
      node._kind === "hub"
        ? Math.max(state.camera.scale, 0.92)
        : node._kind === "domain"
          ? Math.max(state.camera.scale, 1.15)
          : Math.max(state.camera.scale, 1.48);

    // Ako je inspektor otvoren sa desne strane na širim ekranima, blago pomeri fokus ulevo
    const inspectorOffsetWorld =
      state.viewport.width > 980 ? 150 / Math.min(targetScale, ZOOM_MAX) : 0;

    animateCameraTo(node.x + inspectorOffsetWorld, node.y, targetScale, 420);
  }

  function computeNeighborhood(targetNode) {
    const neighborIds = new Set([targetNode.id]);
    const sameEventPeers = [];
    const similarPeers = [];
    const connectedTweetsForHub = [];

    for (const link of state.resolvedLinks) {
      if (!state.activeLinkTypes.has(link.type)) continue;
      if (link.source.id !== targetNode.id && link.target.id !== targetNode.id) continue;

      const otherNode = link.source.id === targetNode.id ? link.target : link.source;
      neighborIds.add(otherNode.id);

      if (isItemNode(targetNode) && isItemNode(otherNode)) {
        if (link.type === "same-event") {
          sameEventPeers.push({ node: otherNode, reason: link.label || "Isti događaj" });
        } else if (link.type === "similarity") {
          similarPeers.push({ node: otherNode, reason: link.label || "Sličan sadržaj" });
        }
      } else if (!isItemNode(targetNode) && isItemNode(otherNode)) {
        connectedTweetsForHub.push({ node: otherNode, reason: otherNode.primary_topic || "" });
      }
    }

    connectedTweetsForHub.sort((a, b) =>
      (b.node.tweeted_at || b.node.date || "").localeCompare(a.node.tweeted_at || a.node.date || "")
    );

    return { neighborIds, sameEventPeers, similarPeers, connectedTweetsForHub };
  }

  function createRelatedCardElement(peerNode, reasonText, variantClass) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = `related-card ${variantClass}`;

    const meta = document.createElement("div");
    meta.className = "related-meta";
    const authorSpan = document.createElement("span");
    authorSpan.textContent =
      peerNode.screen_name ||
      peerNode.author ||
      (Array.isArray(peerNode.domains) && peerNode.domains[0]) ||
      "";
    const dateSpan = document.createElement("span");
    dateSpan.textContent = peerNode.date || "";
    meta.append(authorSpan, dateSpan);

    const titleDiv = document.createElement("div");
    titleDiv.className = "related-title";
    titleDiv.textContent = peerNode.title || peerNode.label || "(Bez teksta)";

    btn.append(meta, titleDiv);

    if (reasonText) {
      const rsnDiv = document.createElement("div");
      rsnDiv.className = "related-reason";
      rsnDiv.textContent = reasonText;
      btn.appendChild(rsnDiv);
    }

    btn.addEventListener("click", () => handleNodeClick(peerNode));
    return btn;
  }

  function populateInspector(node, { sameEventPeers, similarPeers, connectedTweetsForHub }) {
    if (!inspectorEl) return;
    hidePreviewCard();
    if (inspPrimaryActions) inspPrimaryActions.replaceChildren();
    if (inspMediaGrid) inspMediaGrid.replaceChildren();
    if (inspTopicsList) inspTopicsList.replaceChildren();
    if (inspExtLinks) inspExtLinks.replaceChildren();
    if (inspSameEventList) inspSameEventList.replaceChildren();
    if (inspSimilarList) inspSimilarList.replaceChildren();

    if (isItemNode(node)) {
      const isBookmark = node.type === "bookmark";
      const authorLabel =
        node.author ||
        node.screen_name ||
        (Array.isArray(node.domains) && node.domains[0]) ||
        (isBookmark ? "Web izvor" : "");
      const dateLabel = node.date
        ? isBookmark
          ? `Sačuvano: ${node.date}`
          : `Objavljeno: ${node.date}`
        : "";
      const safeAvatar = safeHttpUrl(node.avatar);

      if (inspTypeBadge) inspTypeBadge.textContent = node.primary_topic || (isBookmark ? "BOOKMARK" : "TVIT");
      if (inspTitle) inspTitle.textContent = node.title || (isBookmark ? "Detalji bookmarka" : "Detalji tvita");
      if (inspAuthorBox) {
        inspAuthorBox.classList.toggle("hidden", !authorLabel && !dateLabel && !safeAvatar);
      }
      if (inspAuthorName) inspAuthorName.textContent = authorLabel;
      if (inspDate) inspDate.textContent = dateLabel;

      if (inspAvatar) {
        if (safeAvatar) {
          inspAvatar.src = safeAvatar;
          inspAvatar.classList.remove("hidden");
          inspAvatar.onerror = () => inspAvatar.classList.add("hidden");
        } else {
          inspAvatar.classList.add("hidden");
        }
      }

      const safeItemUrl = safeHttpUrl(node.url);
      if (safeItemUrl && inspPrimaryActions) {
        const a = document.createElement("a");
        a.href = safeItemUrl;
        a.target = "_blank";
        a.rel = "noopener noreferrer";
        a.className = "ext-btn";
        a.textContent = isBookmark ? "Otvori web link ↗" : "Otvori originalni tvit na X ↗";
        inspPrimaryActions.appendChild(a);
      }

      if (inspTextSection) inspTextSection.classList.remove("hidden");
      if (inspFullText) {
        inspFullText.textContent =
          (node.text || node.note || node.description || "").trim() ||
          (isBookmark
            ? "(Ovaj bookmark ne sadrži dodatnu belešku ili izvod teksta.)"
            : "(Ova objava ne sadrži tekst već samo priloženi medij.)");
      }

      if (inspMediaSection && inspMediaGrid) {
        if (Array.isArray(node.media) && node.media.length > 0) {
          let addedMedia = 0;
          for (const mUrl of node.media) {
            const safeM = safeHttpUrl(mUrl);
            if (!safeM) continue;
            const linkEl = document.createElement("a");
            linkEl.href = safeM;
            linkEl.target = "_blank";
            linkEl.rel = "noopener noreferrer";
            linkEl.className = "insp-media-link";

            const img = document.createElement("img");
            img.src = safeM;
            img.alt = isBookmark ? "Priložena slika bookmarka" : "Priloženi medij iz tvita";
            img.referrerPolicy = "no-referrer";
            img.onerror = () => linkEl.remove();

            linkEl.appendChild(img);
            inspMediaGrid.appendChild(linkEl);
            addedMedia++;
          }
          inspMediaSection.classList.toggle("hidden", addedMedia === 0);
        } else {
          inspMediaSection.classList.add("hidden");
        }
      }

      const hasTopicsOrEvents =
        (node.topics && node.topics.length > 0) || (node.events && node.events.length > 0);
      if (inspTopicsSection) inspTopicsSection.classList.toggle("hidden", !hasTopicsOrEvents);

      if (inspTopicsList) {
        for (const evLabel of node.events || []) {
          const badge = document.createElement("span");
          badge.className = "jump-chip event-badge";
          badge.textContent = `⚡ ${evLabel}`;
          inspTopicsList.appendChild(badge);
        }

        for (const topicLabel of node.topics || []) {
          const targetHub = state.rawNodes.find(
            (n) => n.type === "topic" && n.label === topicLabel
          );
          const chip = document.createElement("button");
          chip.type = "button";
          chip.className = "jump-chip";
          chip.textContent = topicLabel;
          if (targetHub) {
            chip.addEventListener("click", () => handleNodeClick(targetHub));
          }
          inspTopicsList.appendChild(chip);
        }
      }

      if (inspLinksSection && inspExtLinks) {
        if (Array.isArray(node.external_urls) && node.external_urls.length > 0) {
          let countValid = 0;
          for (const rawExt of node.external_urls) {
            const safeExt = safeHttpUrl(rawExt);
            if (!safeExt) continue;
            const li = document.createElement("li");
            const a = document.createElement("a");
            a.href = safeExt;
            a.target = "_blank";
            a.rel = "noopener noreferrer";
            a.textContent = safeExt.replace(/^https?:\/\//, "");
            a.title = safeExt;
            li.appendChild(a);
            inspExtLinks.appendChild(li);
            countValid++;
          }
          inspLinksSection.classList.toggle("hidden", countValid === 0);
        } else {
          inspLinksSection.classList.add("hidden");
        }
      }

      if (inspSameEventSection && inspSameEventList) {
        inspSameEventSection.classList.toggle("hidden", sameEventPeers.length === 0);
        for (const item of sameEventPeers) {
          inspSameEventList.appendChild(
            createRelatedCardElement(item.node, item.reason, "same-event-card")
          );
        }
      }

      if (inspSimilarHeading) inspSimilarHeading.textContent = `Slične objave (${similarPeers.length})`;
      if (inspSimilarSection && inspSimilarList) {
        inspSimilarSection.classList.toggle("hidden", similarPeers.length === 0);
        for (const item of similarPeers) {
          inspSimilarList.appendChild(
            createRelatedCardElement(item.node, item.reason, "sim-card")
          );
        }
      }
    } else {
      if (inspTypeBadge) {
        inspTypeBadge.textContent =
          node.type === "domain"
            ? "EKSTERNI DOMEN"
            : node.subtype === "hashtag"
              ? "HEŠTEG"
              : "CENTRALNA TEMA";
      }
      if (inspTitle) inspTitle.textContent = node.label;
      if (inspAuthorBox) inspAuthorBox.classList.add("hidden");
      if (inspTextSection) inspTextSection.classList.add("hidden");
      if (inspMediaSection) inspMediaSection.classList.add("hidden");
      if (inspTopicsSection) inspTopicsSection.classList.add("hidden");
      if (inspLinksSection) inspLinksSection.classList.add("hidden");
      if (inspSameEventSection) inspSameEventSection.classList.add("hidden");

      if (node.type === "domain" && inspPrimaryActions) {
        const safeDomUrl = safeHttpUrl(node.url);
        if (safeDomUrl) {
          const a = document.createElement("a");
          a.href = safeDomUrl;
          a.target = "_blank";
          a.rel = "noopener noreferrer";
          a.className = "ext-btn";
          a.textContent = `Poseti ${node.label} ↗`;
          inspPrimaryActions.appendChild(a);
        }
      }

      if (inspSimilarHeading) {
        inspSimilarHeading.textContent = `Povezane objave (${connectedTweetsForHub.length})`;
      }
      if (inspSimilarSection && inspSimilarList) {
        inspSimilarSection.classList.toggle("hidden", connectedTweetsForHub.length === 0);
        for (const item of connectedTweetsForHub) {
          inspSimilarList.appendChild(
            createRelatedCardElement(item.node, item.reason, "sim-card")
          );
        }
      }
    }

    inspectorEl.classList.add("open");
  }

  function handleNodeClick(node) {
    if (!node) return;
    state.selectedNode = node;

    const { neighborIds, sameEventPeers, similarPeers, connectedTweetsForHub } =
      computeNeighborhood(node);
    state.neighborNodeIds = neighborIds;

    focusCameraOnNode(node);
    populateInspector(node, { sameEventPeers, similarPeers, connectedTweetsForHub });
    updateVisibleStats();
    requestRender();
  }

  function clearSelection() {
    if (!state.selectedNode && (!inspectorEl || !inspectorEl.classList.contains("open"))) {
      return;
    }
    state.selectedNode = null;
    state.neighborNodeIds.clear();
    if (inspectorEl) inspectorEl.classList.remove("open");
    updateVisibleStats();
    requestRender();
  }

  // -------------------------------------------------------------------------
  // Pretraga u realnom vremenu, filteri veza i brojači
  // -------------------------------------------------------------------------
  function nodeMatchesQuery(node, q) {
    const hay = [
      node.title || "",
      node.label || "",
      node.text || "",
      node.author || "",
      node.screen_name || "",
      node.url || "",
      ...(node.topics || []),
      ...(node.domains || []),
      ...(node.events || []),
    ]
      .join(" ")
      .toLowerCase();
    return hay.includes(q);
  }

  function applySearch(rawQuery) {
    const q = (rawQuery || "").trim().toLowerCase();
    state.searchQuery = q;
    state.matchedNodeIds.clear();

    if (!q) {
      if (searchBadgeEl) searchBadgeEl.classList.add("hidden");
      updateVisibleStats();
      requestRender();
      return;
    }

    for (const n of state.rawNodes) {
      if (nodeMatchesQuery(n, q)) {
        state.matchedNodeIds.add(n.id);
      }
    }

    if (searchBadgeEl) {
      searchBadgeEl.textContent = String(state.matchedNodeIds.size);
      searchBadgeEl.classList.remove("hidden");
    }

    if (state.selectedNode) {
      state.selectedNode = null;
      state.neighborNodeIds.clear();
      if (inspectorEl) inspectorEl.classList.remove("open");
    }
    updateVisibleStats();
    requestRender();
  }

  function updateVisibleStats() {
    let tweetsCount = 0;
    for (const n of state.rawNodes) {
      if (isItemNode(n)) tweetsCount++;
    }
    const topicsCount = state.physics.hubs.length + state.physics.hashtags.length;
    const domainsCount = state.physics.domains.length;

    const byType = { topic: 0, "same-event": 0, similarity: 0 };
    let activeLinks = 0;
    for (const l of state.rawLinks) {
      byType[l.type] = (byType[l.type] || 0) + 1;
      if (state.activeLinkTypes.has(l.type)) activeLinks++;
    }

    const setTxt = (id, value) => {
      const el = document.getElementById(id);
      if (el) el.textContent = String(value);
    };

    setTxt("stat-tweets", tweetsCount);
    setTxt("stat-topics", topicsCount);
    setTxt("stat-domains", domainsCount);
    setTxt("stat-links", activeLinks);

    setTxt("count-link-topic", byType.topic);
    setTxt("count-link-event", byType["same-event"]);
    setTxt("count-link-sim", byType.similarity);
  }

  // -------------------------------------------------------------------------
  // Puls kontrola (uključeno / pauzirano)
  // -------------------------------------------------------------------------
  function syncAnimSliderUI() {
    const pct = Math.round(clamp(state.animIntensity, 0, 2) * 100);
    if (animSpeedSlider) {
      animSpeedSlider.value = String(pct);
      animSpeedSlider.style.setProperty("--slider-pct", `${(pct / 200) * 100}%`);
      animSpeedSlider.setAttribute("aria-valuenow", String(pct));
      animSpeedSlider.setAttribute("aria-valuetext", `${pct}%`);
    }
    if (animSpeedValue) {
      animSpeedValue.textContent = `${pct}%`;
    }
  }

  function syncPulseUI() {
    const active = state.pulseEnabled && state.animIntensity > 0;
    document.body.classList.toggle("pulse-paused", !active);
    if (btnTogglePulse) {
      btnTogglePulse.classList.toggle("active", state.pulseEnabled);
      btnTogglePulse.setAttribute("aria-pressed", state.pulseEnabled ? "true" : "false");
      const label = "Uključi/isključi pulsiranje i galaktičko plutanje";
      btnTogglePulse.title = label;
      btnTogglePulse.setAttribute("aria-label", label);
    }
    if (!active) {
      state.lastFrameMs = 0;
    }
    syncAnimSliderUI();
    requestRender();
  }

  // -------------------------------------------------------------------------
  // Interakcije platna: Pointer (drag čvora, pan pozadine, hover) i Wheel Zoom
  // -------------------------------------------------------------------------
  function getCanvasLocalPoint(ev) {
    const rect = canvasEl.getBoundingClientRect();
    return {
      sx: ev.clientX - rect.left,
      sy: ev.clientY - rect.top,
    };
  }

  function bindCanvasInteractions() {
    if (!canvasEl) return;

    canvasEl.addEventListener("pointerdown", (ev) => {
      if (ev.button !== 0) return;
      state.cameraAnim = null;
      const { sx, sy } = getCanvasLocalPoint(ev);
      const { x: wx, y: wy } = screenToWorld(sx, sy);
      const hitNode = hitTestNodeAtWorld(wx, wy);

      state.interaction.startX = sx;
      state.interaction.startY = sy;
      state.interaction.lastX = sx;
      state.interaction.lastY = sy;
      state.interaction.moved = false;
      state.interaction.pointerId = ev.pointerId;

      // Pan-first navigacija: prevlačenje uvek pomera celu galaksiju, nikad pojedinačne čvorove
      state.interaction.mode = "pan";
      state.interaction.dragNode = null;
      state.interaction.clickCandidateNode = hitNode || null;
      if (containerEl) containerEl.style.cursor = "grabbing";

      if (typeof canvasEl.setPointerCapture === "function") {
        try {
          canvasEl.setPointerCapture(ev.pointerId);
        } catch {
          // Ignoriši ako pointer nije aktivan
        }
      }
    });

    window.addEventListener("pointermove", (ev) => {
      const pointerMoved = ev.clientX !== state.mouseX || ev.clientY !== state.mouseY;
      state.mouseX = ev.clientX;
      state.mouseY = ev.clientY;
      if (pointerMoved && previewEl && previewEl.classList.contains("visible")) {
        positionPreviewCard();
      }

      if (!canvasEl) return;
      const { sx, sy } = getCanvasLocalPoint(ev);

      if (state.interaction.mode === "pan") {
        const dx = sx - state.interaction.lastX;
        const dy = sy - state.interaction.lastY;
        const distFromStart = Math.hypot(sx - state.interaction.startX, sy - state.interaction.startY);
        if (distFromStart > 4) state.interaction.moved = true;

        state.camera.x -= dx / state.camera.scale;
        state.camera.y -= dy / state.camera.scale;
        state.interaction.lastX = sx;
        state.interaction.lastY = sy;
        if (state.interaction.moved) {
          hidePreviewCard();
        }
        requestRender();
        return;
      }

      // Hover hit-test samo kada je kursor nad platnom
      if (ev.target === canvasEl) {
        const { x: wx, y: wy } = screenToWorld(sx, sy);
        const hitNode = hitTestNodeAtWorld(wx, wy);
        if (hitNode) {
          handleNodeHover(hitNode);
        } else {
          handleNodeHover(null);
          const hitLink = hitTestLinkAtWorld(wx, wy);
          handleLinkHover(hitLink);
        }
      } else if (state.hoveredNode || state.hoveredLink) {
        handleNodeHover(null);
        handleLinkHover(null);
      }
    });

    const endPointerInteraction = (ev) => {
      if (state.interaction.mode === "idle") return;
      const clickCandidateNode = state.interaction.clickCandidateNode;
      const moved = state.interaction.moved;

      state.interaction.mode = "idle";
      state.interaction.dragNode = null;
      state.interaction.clickCandidateNode = null;

      if (
        ev &&
        typeof canvasEl.releasePointerCapture === "function" &&
        state.interaction.pointerId === ev.pointerId
      ) {
        try {
          canvasEl.releasePointerCapture(ev.pointerId);
        } catch {
          // Ignoriši ako je capture već oslobođen
        }
      }
      state.interaction.pointerId = null;

      if (!moved) {
        if (clickCandidateNode) {
          const hoveredForMs =
            state.hoveredNode === clickCandidateNode && state.hoverEnterTime > 0
              ? performance.now() - state.hoverEnterTime
              : 0;
          if (hoveredForMs >= HOVER_CLICK_DELAY_MS) {
            handleNodeClick(clickCandidateNode);
          } else {
            const remainingSec = Math.max(
              0.1,
              (HOVER_CLICK_DELAY_MS - hoveredForMs) / 1000
            ).toFixed(1);
            showToast(
              `Zadrži kursor iznad čvora 2s pre otvaranja (još ${remainingSec}s)…`,
              true
            );
          }
        } else {
          clearSelection();
        }
      }

      if (containerEl) {
        containerEl.style.cursor = state.hoveredNode || state.hoveredLink ? "pointer" : "grab";
      }
    };

    window.addEventListener("pointerup", endPointerInteraction);
    window.addEventListener("pointercancel", endPointerInteraction);

    canvasEl.addEventListener("pointerleave", () => {
      if (state.interaction.mode === "idle") {
        handleNodeHover(null);
        handleLinkHover(null);
      }
    });

    canvasEl.addEventListener(
      "wheel",
      (ev) => {
        ev.preventDefault();
        hideContextMenu();
        const { sx, sy } = getCanvasLocalPoint(ev);
        const lineScale = ev.deltaMode === 1 ? 20 : ev.deltaMode === 2 ? 260 : 1;
        const delta = ev.deltaY * lineScale;
        const factor = Math.exp(-delta * 0.0012);
        zoomByFactor(factor, sx, sy);
      },
      { passive: false }
    );

    canvasEl.addEventListener("contextmenu", (ev) => {
      const { sx, sy } = getCanvasLocalPoint(ev);
      const { x: wx, y: wy } = screenToWorld(sx, sy);
      const hitNode = hitTestNodeAtWorld(wx, wy);

      if (!hitNode) {
        hideContextMenu();
        return;
      }

      ev.preventDefault();
      openContextMenu(hitNode, ev.clientX, ev.clientY);
    });
  }

  // -------------------------------------------------------------------------
  // Kontekstni meni, prebacivanje i trajno brisanje čvorova (/api/move-node, /api/delete-node)
  // -------------------------------------------------------------------------
  function showToast(message, isError = false) {
    if (!toastNoticeEl) return;
    if (state.toastTimer) {
      clearTimeout(state.toastTimer);
      state.toastTimer = 0;
    }
    toastNoticeEl.textContent = message;
    toastNoticeEl.classList.toggle("error", Boolean(isError));
    toastNoticeEl.classList.remove("hidden");
    state.toastTimer = setTimeout(() => {
      toastNoticeEl.classList.add("hidden");
      state.toastTimer = 0;
    }, 3200);
  }

  function hideContextMenu() {
    state.contextTargetNode = null;
    if (contextMenuEl) {
      contextMenuEl.classList.add("hidden");
    }
  }

  function syncContextMenuButtons() {
    const targetNode = state.contextTargetNode;
    const canMoveNode =
      Boolean(targetNode && isItemNode(targetNode)) && state.activeGalaxyKey !== "x-bookmarks";
    for (const btn of ctxItemButtons) {
      const targetGalaxy = btn.dataset.targetGalaxy;
      btn.disabled =
        state.moveInFlight || !canMoveNode || targetGalaxy === state.activeGalaxyKey;
    }
    if (ctxDeleteNodeBtn) {
      ctxDeleteNodeBtn.disabled = state.moveInFlight || !targetNode;
    }
  }

  function openContextMenu(node, clientX, clientY) {
    if (!contextMenuEl || !node) return;
    state.contextTargetNode = node;
    if (ctxNodeTitleEl) {
      ctxNodeTitleEl.textContent = node.title || node.label || node.id || "";
    }
    syncContextMenuButtons();

    contextMenuEl.classList.remove("hidden");
    const margin = 12;
    const rect = contextMenuEl.getBoundingClientRect();
    const maxX = Math.max(margin, window.innerWidth - rect.width - margin);
    const maxY = Math.max(margin, window.innerHeight - rect.height - margin);
    const left = clamp(clientX, margin, maxX);
    const top = clamp(clientY, margin, maxY);
    contextMenuEl.style.left = `${left}px`;
    contextMenuEl.style.top = `${top}px`;
  }

  function removeNodeFromActiveGraphMemory(removedId) {
    const remainingLinks = state.rawLinks.filter(
      (l) => getEndpointId(l.source) !== removedId && getEndpointId(l.target) !== removedId
    );
    const linkedNodeIds = new Set();
    for (let i = 0; i < remainingLinks.length; i++) {
      linkedNodeIds.add(getEndpointId(remainingLinks[i].source));
      linkedNodeIds.add(getEndpointId(remainingLinks[i].target));
    }

    state.rawLinks = remainingLinks;
    state.rawNodes = state.rawNodes.filter((n) => {
      if (n.id === removedId) return false;
      if (n.type === "topic" || n.type === "domain") {
        return linkedNodeIds.has(n.id);
      }
      return true;
    });

    const remainingIds = new Set(state.rawNodes.map((n) => n.id));
    if (state.selectedNode && !remainingIds.has(state.selectedNode.id)) {
      clearSelection();
    }
    if (state.hoveredNode && !remainingIds.has(state.hoveredNode.id)) {
      handleNodeHover(null);
    }
    if (
      state.hoveredLink &&
      (getEndpointId(state.hoveredLink.source) === removedId ||
        getEndpointId(state.hoveredLink.target) === removedId)
    ) {
      handleLinkHover(null);
    }

    enrichNodesAndLinks();

    if (state.selectedNode) {
      const { neighborIds, sameEventPeers, similarPeers, connectedTweetsForHub } =
        computeNeighborhood(state.selectedNode);
      state.neighborNodeIds = neighborIds;
      populateInspector(state.selectedNode, {
        sameEventPeers,
        similarPeers,
        connectedTweetsForHub,
      });
    }

    if (state.searchQuery) {
      applySearch(state.searchQuery);
    }

    if (state.rawNodes.length === 0) {
      const activeGalaxy = GALAXIES[state.activeGalaxyKey];
      if (activeGalaxy) showEmptyGalaxyNotice(activeGalaxy);
    }

    captureGalacticAnchors();
    updateVisibleStats();
    requestRender();
  }

  async function moveNodeToGalaxy(node, targetGalaxy) {
    if (!node || !targetGalaxy || state.moveInFlight) return;
    if (state.activeGalaxyKey === "x-bookmarks") {
      hideContextMenu();
      showToast("Izaberi jednu od 4 galaksije (Srbija, Zavere, Tech, Random) za premeštanje.", true);
      return;
    }
    if (targetGalaxy === state.activeGalaxyKey) return;

    state.moveInFlight = true;
    syncContextMenuButtons();

    try {
      const res = await fetch("/api/move-node", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          sourceGalaxy: state.activeGalaxyKey,
          targetGalaxy: targetGalaxy,
          nodeId: node.id,
        }),
      });

      let data = null;
      try {
        data = await res.json();
      } catch {
        data = null;
      }

      if (!res.ok || !data || data.status !== "ok") {
        const errMsg =
          (data && (data.error || data.message)) ||
          `Greška pri premeštanju čvora (HTTP ${res.status}).`;
        hideContextMenu();
        showToast(errMsg, true);
        return;
      }

      removeNodeFromActiveGraphMemory(node.id);

      const targetInfo = GALAXIES[targetGalaxy];
      const targetLabel = targetInfo ? targetInfo.label : targetGalaxy;
      hideContextMenu();
      showToast(`Čvor prebačen u galaksiju: ${targetLabel}`);
    } catch (err) {
      hideContextMenu();
      showToast(
        err && err.message ? `Mrežna greška: ${err.message}` : "Mrežna greška pri premeštanju čvora.",
        true
      );
    } finally {
      state.moveInFlight = false;
      syncContextMenuButtons();
    }
  }

  async function deleteNodeFromGalaxy(node) {
    if (!node || state.moveInFlight) return;
    const displayLabel = node.title || node.label || node.id || "izabrani čvor";
    const confirmed = window.confirm(
      `Trajno obrisati izvor "${displayLabel}" iz baze?\n\nČvor i sve njegove veze biće uklonjeni iz aktivne galaksije.`
    );
    if (!confirmed) {
      hideContextMenu();
      return;
    }

    const galaxyParam = state.activeGalaxyKey === "x-bookmarks" ? "default" : state.activeGalaxyKey;
    state.moveInFlight = true;
    syncContextMenuButtons();

    try {
      const res = await fetch("/api/delete-node", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          galaxy: galaxyParam,
          nodeId: node.id,
        }),
      });

      let data = null;
      try {
        data = await res.json();
      } catch {
        data = null;
      }

      if (!res.ok || !data || data.status !== "ok") {
        const errMsg =
          (data && (data.error || data.message)) ||
          `Greška pri brisanju čvora (HTTP ${res.status}).`;
        hideContextMenu();
        showToast(errMsg, true);
        return;
      }

      removeNodeFromActiveGraphMemory(node.id);
      hideContextMenu();
      showToast("Izvor je trajno obrisan iz baze.");
    } catch (err) {
      hideContextMenu();
      showToast(
        err && err.message ? `Mrežna greška: ${err.message}` : "Mrežna greška pri brisanju čvora.",
        true
      );
    } finally {
      state.moveInFlight = false;
      syncContextMenuButtons();
    }
  }

  // -------------------------------------------------------------------------
  // UI događaji (pretraga, filteri veza, zum i puls dugmad)
  // -------------------------------------------------------------------------
  function bindUIEvents() {
    if (searchInputEl) {
      searchInputEl.addEventListener("input", (e) => applySearch(e.target.value));
      searchInputEl.addEventListener("keydown", (e) => {
        if (e.key === "Enter" && state.matchedNodeIds.size > 0) {
          const firstId = state.matchedNodeIds.values().next().value;
          const firstNode = state.nodeById.get(firstId);
          if (firstNode) handleNodeClick(firstNode);
        }
      });
    }

    for (const chipBtn of document.querySelectorAll(".toggle-chip")) {
      chipBtn.addEventListener("click", () => {
        const type = chipBtn.dataset.linkType;
        if (!type) return;
        if (state.activeLinkTypes.has(type)) {
          state.activeLinkTypes.delete(type);
          chipBtn.classList.remove("active");
        } else {
          state.activeLinkTypes.add(type);
          chipBtn.classList.add("active");
        }
        if (state.selectedNode) {
          const { neighborIds, sameEventPeers, similarPeers, connectedTweetsForHub } =
            computeNeighborhood(state.selectedNode);
          state.neighborNodeIds = neighborIds;
          populateInspector(state.selectedNode, {
            sameEventPeers,
            similarPeers,
            connectedTweetsForHub,
          });
        }
        updateVisibleStats();
        requestRender();
      });
    }

    if (btnResetView) {
      btnResetView.addEventListener("click", () => {
        if (searchInputEl) searchInputEl.value = "";
        state.searchQuery = "";
        state.matchedNodeIds.clear();
        if (searchBadgeEl) searchBadgeEl.classList.add("hidden");
        clearSelection();
        fitGraphToViewport(true);
      });
    }

    if (btnTogglePulse) {
      btnTogglePulse.addEventListener("click", () => {
        state.pulseEnabled = !state.pulseEnabled;
        if (state.pulseEnabled && state.animIntensity === 0) {
          state.animIntensity = 1.25;
        }
        syncPulseUI();
      });
    }

    if (animSpeedSlider) {
      animSpeedSlider.addEventListener("input", () => {
        const rawPct = Number(animSpeedSlider.value);
        const pct = Number.isFinite(rawPct) ? clamp(rawPct, 0, 200) : 125;
        state.animIntensity = pct / 100;
        if (pct > 0 && !state.pulseEnabled) {
          state.pulseEnabled = true;
        }
        syncPulseUI();
      });
    }

    if (btnZoomIn) {
      btnZoomIn.addEventListener("click", () => {
        const target = clamp(state.camera.scale * 1.28, ZOOM_MIN, ZOOM_MAX);
        animateCameraTo(state.camera.x, state.camera.y, target, 240);
      });
    }

    if (btnZoomOut) {
      btnZoomOut.addEventListener("click", () => {
        const target = clamp(state.camera.scale / 1.28, ZOOM_MIN, ZOOM_MAX);
        animateCameraTo(state.camera.x, state.camera.y, target, 240);
      });
    }

    if (btnZoomFit) {
      btnZoomFit.addEventListener("click", () => fitGraphToViewport(true));
    }

    if (btnCloseInspector) {
      btnCloseInspector.addEventListener("click", () => clearSelection());
    }

    for (const gBtn of galaxyButtons) {
      gBtn.addEventListener("click", () => {
        const key = gBtn.dataset.galaxy;
        if (key) {
          loadGalaxy(key);
        }
      });
    }

    for (const tBtn of themeButtons) {
      tBtn.addEventListener("click", () => {
        const themeKey = tBtn.dataset.themeChoice;
        if (themeKey && THEME_PALETTES[themeKey]) {
          applyTheme(themeKey, { updateUrl: true });
        }
      });
    }

    if (btnSwitchBackX) {
      btnSwitchBackX.addEventListener("click", () => {
        loadGalaxy("x-bookmarks");
      });
    }

    for (const ctxBtn of ctxItemButtons) {
      ctxBtn.addEventListener("click", () => {
        const targetGalaxy = ctxBtn.dataset.targetGalaxy;
        const targetNode = state.contextTargetNode;
        if (targetNode && targetGalaxy) {
          moveNodeToGalaxy(targetNode, targetGalaxy);
        }
      });
    }

    if (ctxDeleteNodeBtn) {
      ctxDeleteNodeBtn.addEventListener("click", () => {
        const targetNode = state.contextTargetNode;
        if (targetNode) {
          deleteNodeFromGalaxy(targetNode);
        }
      });
    }

    window.addEventListener("pointerdown", (e) => {
      if (
        contextMenuEl &&
        !contextMenuEl.classList.contains("hidden") &&
        !contextMenuEl.contains(e.target)
      ) {
        hideContextMenu();
      }
    });

    window.addEventListener("keydown", (e) => {
      if (e.key === "Escape") {
        hideContextMenu();
        clearSelection();
      }
    });

    if (typeof ResizeObserver === "function" && containerEl) {
      const ro = new ResizeObserver(() => updateCanvasSize());
      ro.observe(containerEl);
    }
    window.addEventListener("resize", updateCanvasSize);
  }

  // -------------------------------------------------------------------------
  // Preklopnik galaksija i učitavanje (0% -> 100%)
  // -------------------------------------------------------------------------
  function syncGalaxyUI(galaxy) {
    for (const btn of galaxyButtons) {
      const isSelected = btn.dataset.galaxy === galaxy.key;
      btn.classList.toggle("active", isSelected);
      btn.setAttribute("aria-selected", isSelected ? "true" : "false");
    }
    if (statItemsLabelEl) {
      statItemsLabelEl.textContent = galaxy.itemLabel;
    }
    if (hudSubtitleEl) {
      hudSubtitleEl.textContent = galaxy.subtitle;
    }
  }

  function setGalaxyButtonsDisabled(disabled) {
    for (const btn of galaxyButtons) {
      btn.disabled = disabled;
    }
  }

  function hideEmptyGalaxyNotice() {
    if (emptyGalaxyNoticeEl) {
      emptyGalaxyNoticeEl.classList.add("hidden");
    }
  }

  function showEmptyGalaxyNotice(galaxy) {
    if (!emptyGalaxyNoticeEl) return;
    if (emptyGalaxyTitleEl) {
      emptyGalaxyTitleEl.textContent = `${galaxy.label} — prazna galaksija`;
    }
    if (emptyGalaxyMsgEl) {
      emptyGalaxyMsgEl.textContent =
        `U galaksiji „${galaxy.label}“ trenutno nema sačuvanih unosa. Dodajte bookmarke ili se vratite na X / Twitter galaksiju.`;
    }
    emptyGalaxyNoticeEl.classList.remove("hidden");
  }

  function resetStateForGalaxySwitch() {
    hideContextMenu();
    if (searchInputEl) searchInputEl.value = "";
    state.searchQuery = "";
    state.matchedNodeIds.clear();
    if (searchBadgeEl) searchBadgeEl.classList.add("hidden");

    state.selectedNode = null;
    state.neighborNodeIds.clear();
    if (inspectorEl) inspectorEl.classList.remove("open");

    state.hoveredNode = null;
    state.hoverEnterTime = 0;
    state.hoveredLink = null;
    state.hoveredNeighborIds.clear();
    if (previewEl) delete previewEl.dataset.previewKey;
    hidePreviewCard();
    syncHoverProgressUI(0);
    if (containerEl) containerEl.style.cursor = "grab";

    state.cameraAnim = null;
    state.interaction.mode = "idle";
    state.interaction.dragNode = null;
    state.interaction.clickCandidateNode = null;
    state.physics.alpha = 0;
    state.lastFrameMs = 0;
  }

  async function loadGalaxy(galaxyKey) {
    const galaxy = GALAXIES[galaxyKey];
    if (!galaxy) return;
    if (state.loadingGalaxy) return;
    if (state.initialized && state.activeGalaxyKey === galaxy.key) return;

    const myToken = ++state.loadToken;
    state.loadingGalaxy = true;
    let loadSucceeded = false;

    setGalaxyButtonsDisabled(true);
    syncGalaxyUI(galaxy);
    if (window.history && typeof window.history.replaceState === "function") {
      try {
        const u = new URL(window.location.href);
        u.searchParams.set("galaxy", galaxy.key);
        u.searchParams.set("theme", state.activeTheme);
        window.history.replaceState(null, "", u.toString());
      } catch {
        // Ignoriši u file:// kontekstu
      }
    }
    hideEmptyGalaxyNotice();
    showLoadingOverlay(galaxy);
    resetStateForGalaxySwitch();

    try {
      if (!canvasEl || !ctx) {
        throw new Error("HTML5 2D Canvas nije dostupan u ovom pregledaču.");
      }

      // Faza 1: Učitavanje JSON podataka galaksije (0% -> 58%)
      const { data, totalBytes, mbps } = await loadGraphPayloadWithTelemetry(galaxy);
      if (myToken !== state.loadToken) return;

      state.activeGalaxyKey = galaxy.key;
      state.rawNodes = Array.isArray(data.nodes) ? data.nodes : [];
      state.rawLinks = Array.isArray(data.links) ? data.links : [];
      const totalNodes = state.rawNodes.length;
      const totalLinks = state.rawLinks.length;

      // Faza 2: Gradnja 2D mind-mape i čvorova (58% -> 84%)
      updateLoaderUI({
        percent: 64,
        mbps,
        phase: `Gradnja 2D mind-mape (${galaxy.label})…`,
        bytesLoaded: totalBytes,
        totalBytes,
        nodeCount: totalNodes,
        linkCount: totalLinks,
      });
      await nextFrame();
      if (myToken !== state.loadToken) return;

      enrichNodesAndLinks();

      if (totalNodes === 0) {
        state.camera = { x: 0, y: 0, scale: 1 };
        updateVisibleStats();
        showEmptyGalaxyNotice(galaxy);
      } else {
        seedMindMapLayout();

        updateLoaderUI({
          percent: 82,
          mbps,
          phase: `Gradnja 2D mind-mape (${galaxy.label})…`,
          bytesLoaded: totalBytes,
          totalBytes,
          nodeCount: totalNodes,
          linkCount: totalLinks,
        });
        await nextFrame();
        if (myToken !== state.loadToken) return;

        // Faza 3: Stabilizacija 2D rasporeda (~160 warmup tikova, 84% -> 100%)
        const totalWarmup = 160;
        const batchSize = 40;
        for (let done = 0; done < totalWarmup; done += batchSize) {
          for (let k = 0; k < batchSize; k++) {
            stepPhysics();
          }
          const progress = 84 + ((done + batchSize) / totalWarmup) * 14;
          updateLoaderUI({
            percent: progress,
            mbps,
            phase: "Stabilizacija 2D rasporeda…",
            bytesLoaded: totalBytes,
            totalBytes,
            nodeCount: totalNodes,
            linkCount: totalLinks,
          });
          await nextFrame();
          if (myToken !== state.loadToken) return;
        }

        captureGalacticAnchors();
        updateVisibleStats();
        fitGraphToViewport(false);
      }

      state.initialized = true;
      loadSucceeded = true;
      requestRender();

      updateLoaderUI({
        percent: 100,
        mbps,
        phase: totalNodes === 0 ? `${galaxy.label} spremna (0 unosa)` : "2D mind-mapa spremna!",
        bytesLoaded: totalBytes,
        totalBytes,
        nodeCount: totalNodes,
        linkCount: totalLinks,
      });

      await new Promise((r) => setTimeout(r, 180));
      dismissLoadingOverlay();
    } catch (err) {
      console.error("Greška pri inicijalizaciji 2D mind-mape:", err);
      showLoaderError(
        err && err.message
          ? `Greška: ${err.message}`
          : "Greška pri učitavanju grafa. Pokrenite aplikaciju preko lokalnog HTTP servera."
      );
    } finally {
      state.loadingGalaxy = false;
      setGalaxyButtonsDisabled(false);
      if (loadSucceeded) {
        dismissLoadingOverlay();
      }
    }
  }

  async function init() {
    const params = new URLSearchParams(window.location.search);
    const rawGalaxy = (params.get("galaxy") || "").trim().toLowerCase();
    const rawTheme = (params.get("theme") || "").trim().toLowerCase();

    const galaxyAliases = {
      all: "x-bookmarks",
      "x-bookmarks": "x-bookmarks",
      tech: "tech",
      zavere: "zavere",
      "web-zavere": "zavere",
      srbija: "srbija",
      random: "random",
    };

    const initialGalaxyKey = galaxyAliases[rawGalaxy] || "x-bookmarks";
    const initialGalaxy = GALAXIES[initialGalaxyKey] || GALAXIES["x-bookmarks"];
    const initialTheme = THEME_PALETTES[rawTheme]
      ? rawTheme
      : initialGalaxy.defaultTheme || "tech";

    applyTheme(initialTheme);
    syncPulseUI();
    updateCanvasSize();
    bindCanvasInteractions();
    bindUIEvents();
    await loadGalaxy(initialGalaxy.key);
  }

  init();
})();
