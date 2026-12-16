/* PTV Visum Web — Interactive MapLibre GL JS Viewer & Editor for Norrköping Car Model */

const BASEMAPS = window.MAPNET_BASEMAPS || {
  positron: {
    tiles: ["https://basemaps.cartocdn.com/rastertiles/light_all/{z}/{x}/{y}.png"],
    attribution: "&copy; OpenStreetMap contributors &copy; CARTO"
  },
  osm: {
    tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"],
    attribution: "&copy; OpenStreetMap contributors"
  }
};

const COLOR_STYLES = {
  vc: {
    title: "Links — V/C Ratio (Vol / Cap)",
    expr: ["case",
      ["<=", ["coalesce", ["get", "assigned_vol_prt"], 0], 0.01], "#64748b",
      ["interpolate", ["linear"], ["get", "vc_ratio"],
        0.0, "#16a34a",
        0.4, "#22c55e",
        0.7, "#eab308",
        0.95, "#f97316",
        1.2, "#dc2626"
      ]
    ],
    legend: [
      ["#64748b", "0 veh (No flow / unused)"],
      ["#16a34a", "> 0 – 0.40 (Free flow)"],
      ["#eab308", "0.70 (Moderate)"],
      ["#f97316", "0.95 (Near capacity)"],
      ["#dc2626", "≥ 1.20 (Congested)"]
    ]
  },
  v0: {
    title: "Links — Free-Flow Speed v0 (km/h)",
    expr: ["interpolate", ["linear"], ["min", ["get", "v0_prt_kmh"], 120],
      10, "#64748b",
      30, "#0284c7",
      50, "#16a34a",
      70, "#eab308",
      90, "#f97316",
      110, "#dc2626"
    ],
    legend: [
      ["#64748b", "10 km/h (Gångfart)"],
      ["#16a34a", "50 km/h"],
      ["#eab308", "70 km/h"],
      ["#f97316", "90 km/h"],
      ["#dc2626", "100–110 km/h (Motorväg)"]
    ]
  },
  cap: {
    title: "Links — Hourly Capacity (cap_prt, veh/h)",
    expr: ["interpolate", ["linear"], ["coalesce", ["get", "cap_prt"], 0],
      0, "#94a3b8",
      300, "#0284c7",
      700, "#16a34a",
      1200, "#eab308",
      2000, "#f97316",
      3000, "#dc2626"
    ],
    legend: [
      ["#94a3b8", "0 veh/h (Closed / one-way)"],
      ["#0284c7", "300 veh/h (Local)"],
      ["#16a34a", "700 veh/h (Collector)"],
      ["#eab308", "1,200 veh/h (Arterial)"],
      ["#f97316", "2,000 veh/h (Express / 2-lane)"],
      ["#dc2626", "≥ 3,000 veh/h (Highway)"]
    ]
  },
  vol: {
    title: "Links — Assigned Car Volume",
    expr: ["case",
      ["<=", ["coalesce", ["get", "assigned_vol_prt"], 0], 0.01], "#64748b",
      ["interpolate", ["linear"], ["get", "assigned_vol_prt"],
        0.01, "#0284c7",
        250, "#0284c7",
        800, "#16a34a",
        1600, "#f59e0b",
        2800, "#dc2626"
      ]
    ],
    legend: [
      ["#64748b", "0 veh (No flow / unused)"],
      ["#0284c7", "250 veh"],
      ["#16a34a", "800 veh"],
      ["#f59e0b", "1,600 veh"],
      ["#dc2626", "≥ 2,800 veh"]
    ]
  },
  tcur: {
    title: "Links — Travel Time tCur (min)",
    expr: ["interpolate", ["linear"], ["coalesce", ["get", "tcur_prt_min"], 0],
      0.1, "#16a34a",
      0.4, "#0284c7",
      1.0, "#eab308",
      2.5, "#f97316",
      5.0, "#dc2626"
    ],
    legend: [
      ["#16a34a", "≤ 0.1 min"],
      ["#0284c7", "0.4 min"],
      ["#eab308", "1.0 min"],
      ["#f97316", "2.5 min"],
      ["#dc2626", "≥ 5.0 min"]
    ]
  },
  tgen: {
    title: "Links — Generalized Time tGen = tCur + Toll (min)",
    expr: ["interpolate", ["linear"], ["coalesce", ["get", "tgen_prt_min"], ["get", "tcur_prt_min"], 0],
      0.1, "#16a34a",
      0.4, "#0284c7",
      1.0, "#eab308",
      2.5, "#f97316",
      5.0, "#dc2626"
    ],
    legend: [
      ["#16a34a", "≤ 0.1 min"],
      ["#0284c7", "0.4 min"],
      ["#eab308", "1.0 min"],
      ["#f97316", "2.5 min"],
      ["#dc2626", "≥ 5.0 min"]
    ]
  },
  delay: {
    title: "Links — Congestion Delay (tcur − t0)",
    expr: ["case",
      ["<=", ["coalesce", ["get", "assigned_vol_prt"], 0], 0.01], "#64748b",
      ["interpolate", ["linear"], ["get", "delay_min"],
        0.0, "#16a34a",
        0.1, "#0284c7",
        0.4, "#eab308",
        1.0, "#f97316",
        2.0, "#dc2626"
      ]
    ],
    legend: [
      ["#64748b", "0 veh (No flow / unused)"],
      ["#16a34a", "0.0 min delay"],
      ["#0284c7", "0.1 min"],
      ["#eab308", "0.4 min"],
      ["#dc2626", "≥ 2.0 min delay"]
    ]
  },
  toll: {
    title: "Links — Link Toll p_a (SEK)",
    expr: ["interpolate", ["linear"], ["coalesce", ["get", "toll_sek"], 0],
      0.0, "#cbd5e1",
      0.01, "#fde047",
      5.0, "#f59e0b",
      15.0, "#ea580c",
      30.0, "#b91c1c"
    ],
    legend: [
      ["#cbd5e1", "0 SEK (No toll)"],
      ["#fde047", "> 0 SEK"],
      ["#f59e0b", "5 SEK"],
      ["#ea580c", "15 SEK"],
      ["#b91c1c", "≥ 30 SEK"]
    ]
  },
  diff_vol: {
    title: "Links — Flow Diff (Δ Vol: Current − Base)",
    expr: ["interpolate", ["linear"], ["coalesce", ["get", "diff_vol"], 0],
      -300, "#15803d",
      -50, "#4ade80",
      0, "#cbd5e1",
      50, "#f97316",
      300, "#dc2626"
    ],
    legend: [
      ["#15803d", "≤ −300 veh (Strong decrease)"],
      ["#4ade80", "−50 veh (Decrease)"],
      ["#cbd5e1", "0 veh (Unchanged)"],
      ["#f97316", "+50 veh (Increase)"],
      ["#dc2626", "≥ +300 veh (Strong increase)"]
    ]
  },
  diff_tcur: {
    title: "Links — Travel Time Diff (Δ tCur: Current − Base)",
    expr: ["interpolate", ["linear"], ["coalesce", ["get", "diff_tcur_min"], 0],
      -0.5, "#15803d",
      -0.08, "#4ade80",
      0.0, "#cbd5e1",
      0.08, "#f97316",
      0.5, "#dc2626"
    ],
    legend: [
      ["#15803d", "≤ −0.50 min (Faster)"],
      ["#4ade80", "−0.08 min"],
      ["#cbd5e1", "0.00 min (Unchanged)"],
      ["#f97316", "+0.08 min"],
      ["#dc2626", "≥ +0.50 min (Slower)"]
    ]
  },
  type: {
    title: "Links — Link Type (Road Class)",
    expr: ["case",
      ["in", "Genomfartsled", ["coalesce", ["get", "link_type_name"], ""]], "#dc2626",
      ["in", "Störd huvudled", ["coalesce", ["get", "link_type_name"], ""]], "#eab308",
      ["in", "Huvudled", ["coalesce", ["get", "link_type_name"], ""]], "#f97316",
      ["in", "Uppsamlingsgata", ["coalesce", ["get", "link_type_name"], ""]], "#16a34a",
      ["in", "Lokalgata", ["coalesce", ["get", "link_type_name"], ""]], "#0284c7",
      ["in", "Enkelriktad", ["coalesce", ["get", "link_type_name"], ""]], "#94a3b8",
      ["match", ["get", "link_type_id"],
        3, "#dc2626",
        8, "#f97316",
        2, "#eab308",
        1, "#16a34a",
        0, "#0284c7",
        "#94a3b8"
      ]
    ],
    legend: [
      ["#dc2626", "Genomfartsled (80–110)"],
      ["#f97316", "Huvudled (40–90)"],
      ["#eab308", "Störd huvudled (30–70)"],
      ["#16a34a", "Uppsamlingsgata (30–40)"],
      ["#0284c7", "Lokalgata (30–60)"],
      ["#94a3b8", "Enkelriktad / Other"]
    ]
  }
};

const WIDTH_STYLES = {
  vol: ["interpolate", ["linear"], ["get", "assigned_vol_prt"], 0, 1.4, 150, 2.8, 450, 4.8, 1000, 7.2, 1800, 9.6],
  tcur: ["interpolate", ["linear"], ["coalesce", ["get", "tcur_prt_min"], 0], 0.1, 1.8, 0.4, 3.2, 1.0, 5.0, 2.5, 7.2, 5.0, 9.4],
  diff_vol: ["interpolate", ["linear"], ["coalesce", ["get", "abs_diff_vol"], 0], 0, 1.2, 25, 3.0, 100, 5.4, 250, 7.6, 500, 9.8],
  cap: ["interpolate", ["linear"], ["coalesce", ["get", "cap_prt"], 0], 0, 1.4, 300, 2.4, 700, 3.8, 1200, 5.4, 2000, 7.4, 3000, 9.4],
  uniform: 3.0
};

let volScaleRef = 1800;
let diffVolScaleRef = 300;

function niceCeil(val) {
  if (!Number.isFinite(val) || val <= 10) return 10;
  const exp = Math.pow(10, Math.floor(Math.log10(val)));
  const norm = val / exp;
  const step = norm <= 1.2 ? 1.2 : norm <= 1.5 ? 1.5 : norm <= 2 ? 2 : norm <= 2.5 ? 2.5 : norm <= 3 ? 3 : norm <= 4 ? 4 : norm <= 5 ? 5 : norm <= 6 ? 6 : norm <= 8 ? 8 : 10;
  return Math.round(step * exp);
}

function updateDynamicVolumeScales() {
  const feats = state.network?.links?.features || [];
  const vols = [];
  for (const f of feats) {
    const v = Number(f.properties.assigned_vol_prt);
    if (Number.isFinite(v) && v > 0) vols.push(v);
  }
  if (!vols.length) return;
  vols.sort((a, b) => a - b);
  // Use 96th percentile so busy corridors reach full width and typical hourly city streets are clearly visible
  const p96 = vols[Math.min(vols.length - 1, Math.floor(vols.length * 0.96))];
  const vRef = niceCeil(Math.max(p96, 50));
  volScaleRef = vRef;

  const s1 = Math.max(1, Math.round(vRef * 0.08));
  const s2 = Math.max(s1 + 1, Math.round(vRef * 0.25));
  const s3 = Math.max(s2 + 1, Math.round(vRef * 0.55));
  const s4 = Math.max(s3 + 1, vRef);

  WIDTH_STYLES.vol = [
    "interpolate", ["linear"], ["get", "assigned_vol_prt"],
    0, 1.4,
    s1, 2.8,
    s2, 4.8,
    s3, 7.2,
    s4, 9.6
  ];

  COLOR_STYLES.vol.expr = [
    "case",
    ["<=", ["coalesce", ["get", "assigned_vol_prt"], 0], 0.01], "#64748b",
    [
      "interpolate", ["linear"], ["get", "assigned_vol_prt"],
      0.01, "#0284c7",
      s1, "#0284c7",
      s2, "#16a34a",
      s3, "#f59e0b",
      s4, "#dc2626"
    ]
  ];
  COLOR_STYLES.vol.legend = [
    ["#64748b", "0 veh (No flow / unused)"],
    ["#0284c7", `${s1.toLocaleString()} veh`],
    ["#16a34a", `${s2.toLocaleString()} veh`],
    ["#f59e0b", `${s3.toLocaleString()} veh`],
    ["#dc2626", `≥ ${s4.toLocaleString()} veh`]
  ];

  // Auto-scale Δ Volume diff color ramp and |Δ Vol| bar widths when Base Scenario exists
  const diffs = [];
  for (const f of feats) {
    const d = Math.abs(Number(f.properties.diff_vol) || 0);
    if (d > 0.5) diffs.push(d);
  }
  if (diffs.length) {
    diffs.sort((a, b) => a - b);
    const p96d = diffs[Math.min(diffs.length - 1, Math.floor(diffs.length * 0.96))];
    const dRef = niceCeil(Math.max(p96d, 20));
    diffVolScaleRef = dRef;
    const dLow = Math.max(1, Math.round(dRef * 0.15));
    const dMid = Math.max(dLow + 1, Math.round(dRef * 0.5));
    COLOR_STYLES.diff_vol.expr = [
      "interpolate", ["linear"], ["coalesce", ["get", "diff_vol"], 0],
      -dRef, "#15803d",
      -dLow, "#4ade80",
      0, "#cbd5e1",
      dLow, "#f97316",
      dRef, "#dc2626"
    ];
    COLOR_STYLES.diff_vol.legend = [
      ["#15803d", `≤ −${dRef.toLocaleString()} veh (Decrease)`],
      ["#4ade80", `−${dLow.toLocaleString()} veh`],
      ["#cbd5e1", "0 veh (Unchanged)"],
      ["#f97316", `+${dLow.toLocaleString()} veh`],
      ["#dc2626", `≥ +${dRef.toLocaleString()} veh (Increase)`]
    ];
    WIDTH_STYLES.diff_vol = [
      "interpolate", ["linear"], ["coalesce", ["get", "abs_diff_vol"], 0],
      0, 1.2,
      dLow, 3.0,
      dMid, 5.8,
      dRef, 9.6
    ];
  }
}

let map;
let rt90Fit = null; // local affine calibration WGS84 -> RT90 for live status bar readout
let state = {
  meta: null,
  network: null,
  turnsByNode: new Map(),
  selected: null,
  selectedLinkIndices: new Set(),
  desireData: null,
  bookmarks: [],
  overrides: { links: {}, connectors: {}, matrix_cells: {} },
  sessionMatrices: {},
  sessionDirty: false,
  activeCFactor: 1.0,
  votSekPerHour: 120.0,
  basemap: "positron",
  colorMode: "vc",
  widthMode: "vol",
  is3DMode: false,
  assignedScenario: null,
  currentRunMeta: null,
  baseScenario: null,
  editedSinceApply: false
};

const popup = new maplibregl.Popup({ closeButton: false, closeOnClick: false, offset: 10 });

function setStatus(msg) {
  const sb = document.getElementById("sb-status-text");
  if (sb) sb.textContent = msg;
}

function toast(msg, isError = false) {
  setStatus(msg);
  const el = document.getElementById("toast");
  el.textContent = msg;
  el.classList.toggle("error", isError);
  el.classList.remove("hidden");
  clearTimeout(toast._t);
  toast._t = setTimeout(() => el.classList.add("hidden"), 3200);
}

function buildMapStyle(basemapKey) {
  const bm = BASEMAPS[basemapKey] || BASEMAPS.positron;
  return {
    version: 8,
    glyphs: "https://demotiles.maplibre.org/font/{fontstack}/{range}.pbf",
    sources: {
      basemap: { type: "raster", tiles: bm.tiles, tileSize: 256, attribution: bm.attribution }
    },
    layers: [{ id: "basemap", type: "raster", source: "basemap" }]
  };
}

// Compute local affine WGS84 -> RT90 approximation from loaded nodes for live status bar readout
function calibrateRt90(nodes) {
  if (!nodes || nodes.length < 3) return;
  const p0 = nodes[0];
  let pLon = nodes[0], pLat = nodes[0];
  for (const n of nodes) {
    if (Math.abs(n.geometry.coordinates[0] - p0.geometry.coordinates[0]) >
        Math.abs(pLon.geometry.coordinates[0] - p0.geometry.coordinates[0])) pLon = n;
    if (Math.abs(n.geometry.coordinates[1] - p0.geometry.coordinates[1]) >
        Math.abs(pLat.geometry.coordinates[1] - p0.geometry.coordinates[1])) pLat = n;
  }
  const lon0 = p0.geometry.coordinates[0], lat0 = p0.geometry.coordinates[1];
  const x0 = p0.properties.x, y0 = p0.properties.y;
  const dlon1 = pLon.geometry.coordinates[0] - lon0, dlat1 = pLon.geometry.coordinates[1] - lat0;
  const dlon2 = pLat.geometry.coordinates[0] - lon0, dlat2 = pLat.geometry.coordinates[1] - lat0;
  const det = dlon1 * dlat2 - dlon2 * dlat1;
  if (Math.abs(det) < 1e-12) return;
  const dx1 = pLon.properties.x - x0, dy1 = pLon.properties.y - y0;
  const dx2 = pLat.properties.x - x0, dy2 = pLat.properties.y - y0;
  rt90Fit = {
    lon0, lat0, x0, y0,
    ax: (dx1 * dlat2 - dx2 * dlat1) / det,
    bx: (dlon1 * dx2 - dlon2 * dx1) / det,
    ay: (dy1 * dlat2 - dy2 * dlat1) / det,
    by: (dlon1 * dy2 - dlon2 * dy1) / det
  };
}

function approxRt90(lon, lat) {
  if (!rt90Fit) return null;
  const dl = lon - rt90Fit.lon0, da = lat - rt90Fit.lat0;
  return {
    x: rt90Fit.x0 + rt90Fit.ax * dl + rt90Fit.bx * da,
    y: rt90Fit.y0 + rt90Fit.ay * dl + rt90Fit.by * da
  };
}

function initMap() {
  map = new maplibregl.Map({
    container: "map",
    style: buildMapStyle(state.basemap),
    center: [16.185, 58.592],
    zoom: 11.4,
    maxPitch: 70,
    antialias: true
  });
  map.addControl(new maplibregl.NavigationControl(), "top-right");
  map.addControl(new maplibregl.ScaleControl({ unit: "metric" }), "bottom-right");
  // Use Shift+Drag for box-selecting links instead of default box-zoom
  if (map.boxZoom) map.boxZoom.disable();

  map.on("zoom", () => {
    document.getElementById("sb-zoom").textContent = `Zoom: ${map.getZoom().toFixed(2)}`;
  });

  map.on("load", async () => {
    await loadAllData();
    addNetworkLayers();
    fitToNetwork();
    bindMapInteractions();
    setStatus("Empty network loaded — open User Equilibrium (UE) to assign a demand matrix");
  });
}

function getBookmarkStorageKey() {
  const src = state.meta?.metadata?.source_file || "default";
  return `mapnet_bookmarks_${src}`;
}

function loadSessionBookmarks(serverSeeds) {
  try {
    const raw = localStorage.getItem(getBookmarkStorageKey());
    if (raw !== null) {
      const parsed = JSON.parse(raw);
      if (Array.isArray(parsed)) return parsed;
    }
  } catch (_) {}
  return Array.isArray(serverSeeds) ? serverSeeds : [];
}

function saveSessionBookmarks() {
  try {
    localStorage.setItem(getBookmarkStorageKey(), JSON.stringify(state.bookmarks));
  } catch (_) {}
}

function markSessionDirty(dirty = true) {
  state.sessionDirty = dirty;
  const btn = document.getElementById("btn-restore-backups");
  if (btn) btn.classList.toggle("hidden", !dirty);
}

function tollTimeMin(tollSek, vot = state.votSekPerHour) {
  const p = Number(tollSek) || 0;
  return (p > 0 && vot > 0) ? (60.0 / vot) * p : 0.0;
}

function getLinkByIndex(linkIndex) {
  if (!state.network) return null;
  return state.network.links.features.find(f => f.properties.link_index === linkIndex) || null;
}

function updateTollCounters() {
  const feats = state.network?.links?.features || [];
  let tolled = 0;
  for (const f of feats) {
    if ((Number(f.properties.toll_sek) || 0) > 0) tolled++;
  }
  const cntEl = document.getElementById("cnt-tolls");
  if (cntEl) cntEl.textContent = String(tolled);
  const badgeEl = document.getElementById("tab-links-badge");
  if (badgeEl) {
    badgeEl.textContent = String(tolled);
    badgeEl.classList.toggle("hidden", tolled === 0);
  }
  const uePill = document.getElementById("ue-toll-pill");
  if (uePill) {
    uePill.textContent = `${tolled} tolled link${tolled === 1 ? "" : "s"} (VoT ${state.votSekPerHour} SEK/h)`;
    uePill.classList.toggle("hidden", tolled === 0);
  }
}

function syncGlobalVoT(newVot, sourceElId = null) {
  const v = parseFloat(newVot);
  if (!(v > 0)) return;
  state.votSekPerHour = v;
  const linksVot = document.getElementById("links-vot");
  const ueVot = document.getElementById("ue-vot");
  if (linksVot && sourceElId !== "links-vot") linksVot.value = v;
  if (ueVot && sourceElId !== "ue-vot") ueVot.value = v;
  const note = document.getElementById("links-vot-note");
  if (note) note.textContent = `10 SEK = +${((60.0 / v) * 10.0).toFixed(2)} min`;

  if (state.network?.links?.features) {
    for (const f of state.network.links.features) {
      const p = f.properties;
      p.tgen_prt_min = Number(p.tcur_prt_min) + tollTimeMin(p.toll_sek, v);
    }
  }
  updateTollCounters();
  if (state.selected?.properties?.feature_type === "link") {
    renderInspector(state.selected);
  }
  const linksModal = document.getElementById("modal-links");
  if (linksModal && !linksModal.classList.contains("hidden")) {
    renderLinksTable();
  }
}

function updateLinkSessionField(linkIndex, changes, { syncMap = true } = {}) {
  const feat = getLinkByIndex(linkIndex);
  if (!feat) return null;
  const p = feat.properties;
  const key = String(linkIndex);
  const prevOv = state.overrides.links[key] ? { ...state.overrides.links[key] } : {};

  if (changes.length_m !== undefined) {
    const len = Number(changes.length_m);
    if (!(len > 0)) return null;
    p.length_m = len;
    p.length_km = len / 1000.0;
    prevOv.length_m = len;
  }
  if (changes.v0_prt_kmh !== undefined) {
    const v0 = Number(changes.v0_prt_kmh);
    if (!(v0 > 0)) return null;
    p.v0_prt_kmh = v0;
    prevOv.v0_prt_kmh = v0;
  }
  if (changes.cap_prt !== undefined) {
    const cap = Math.round(Number(changes.cap_prt));
    if (!(cap > 0)) return null;
    p.cap_prt = cap;
    prevOv.cap_prt = cap;
  }
  if (changes.num_lanes !== undefined) {
    const lanes = Math.round(Number(changes.num_lanes));
    if (lanes >= 0) p.num_lanes = lanes;
  }
  if (changes.link_type_id !== undefined) {
    const ltId = Math.round(Number(changes.link_type_id));
    const ltObj = state.meta?.link_types?.find(lt => Number(lt.link_type_id) === ltId);
    p.link_type_id = ltId;
    p.link_type_name = ltObj ? ltObj.name : "";
  }
  if (changes.vdf_c !== undefined) {
    const c = Number(changes.vdf_c);
    if (!(c > 0)) return null;
    p.vdf_c = c;
    prevOv.vdf_c = c;
    prevOv._base_c = state.activeCFactor || 1.0;
  }
  if (changes.vdf_a !== undefined) {
    const a = Number(changes.vdf_a);
    if (a < 0 || !Number.isFinite(a)) return null;
    p.vdf_a = a;
    prevOv.vdf_a = a;
  }
  if (changes.vdf_b !== undefined) {
    const b = Number(changes.vdf_b);
    if (b < 0 || !Number.isFinite(b)) return null;
    p.vdf_b = b;
    prevOv.vdf_b = b;
  }
  if (changes.toll_sek !== undefined) {
    const toll = Math.max(0, Number(changes.toll_sek) || 0);
    p.toll_sek = Number(toll.toFixed(4));
    prevOv.toll_sek = p.toll_sek;
  }

  const t0Sec = p.length_m / (p.v0_prt_kmh / 3.6);
  const t0Min = t0Sec / 60.0;
  const effCap = p.vdf_c * p.cap_prt;
  const tcurMin = effCap > 0
    ? t0Min * (1 + p.vdf_a * Math.pow(p.assigned_vol_prt / effCap, p.vdf_b))
    : t0Min;
  p.t0_prt_sec = t0Sec;
  p.t0_prt_min = t0Min;
  p.tcur_prt_min = tcurMin;
  p.tgen_prt_min = tcurMin + tollTimeMin(p.toll_sek);
  p.delay_min = Math.max(0, tcurMin - t0Min);
  p.vc_ratio = effCap > 0 ? Number((p.assigned_vol_prt / effCap).toFixed(4)) : 0;

  state.overrides.links[key] = prevOv;
  state.editedSinceApply = true;
  markSessionDirty(true);
  if (syncMap) {
    syncMapFromSessionState();
  }
  return feat;
}

function syncMapFromSessionState() {
  if (!state.network || !map) return;
  if (map.getSource("links")) map.getSource("links").setData(state.network.links);
  if (map.getSource("nodes")) map.getSource("nodes").setData(state.network.nodes);
  if (map.getSource("zones")) map.getSource("zones").setData(state.network.zones);
  if (map.getSource("connectors")) map.getSource("connectors").setData(state.network.connectors);
  updateDynamicVolumeScales();
  updateTollCounters();
  syncLayerVisibility();
  if (map.getLayer("links-line")) {
    map.setPaintProperty("links-line", "line-width", WIDTH_STYLES[state.widthMode]);
    map.setPaintProperty("links-line", "line-color", COLOR_STYLES[state.colorMode].expr);
  }
  renderLegend();
  if (state.selected) {
    renderInspector(state.selected);
  }
}

async function loadAllData() {
  const [metaRes, netRes, bmRes] = await Promise.all([
    fetch("api/metadata"),
    fetch("api/network"),
    fetch("api/bookmarks")
  ]);
  state.meta = await metaRes.json();
  state.network = await netRes.json();
  state.turnsByNode = new Map();
  for (const t of (state.network.turns || [])) {
    let arr = state.turnsByNode.get(t.via_node_id);
    if (!arr) {
      arr = [];
      state.turnsByNode.set(t.via_node_id, arr);
    }
    arr.push(t);
  }
  state.activeCFactor = Number(state.meta?.base_c_factor || 1.0);
  const serverBms = (await bmRes.json()).bookmarks || [];
  state.bookmarks = loadSessionBookmarks(serverBms);
  calibrateRt90(state.network.nodes.features);
  renderBookmarks();

  document.getElementById("stats-badge").textContent =
    `${state.network.nodes.features.length} Nodes · ${state.network.links.features.length} Links · ${state.network.zones.features.length} Zones`;
  const crsName = state.meta?.metadata?.crs_name || "RT90_25_gon_W";
  const tabMeta = document.querySelector(".tab-meta");
  if (tabMeta) tabMeta.textContent = `CRS: ${crsName} · Norrköping`;
  const sbCrs = document.querySelector("#statusbar .sb-cell:last-child");
  if (sbCrs) sbCrs.textContent = crsName.includes("SWEREF99") ? "EPSG:3006 (SWEREF99 TM)" : "EPSG:3021 (RT90 2.5 gon V)";
  document.getElementById("cnt-links").textContent = state.network.links.features.length;
  document.getElementById("cnt-conns").textContent = state.network.connectors.features.length;
  document.getElementById("cnt-nodes").textContent = state.network.nodes.features.length;
  document.getElementById("cnt-zones").textContent = state.network.zones.features.length;
  const nPolys = state.network.zone_polygons?.features?.length || 0;
  document.getElementById("cnt-zone-polys").textContent = nPolys;
  document.getElementById("row-zone-polygons").classList.toggle("hidden", nPolys === 0);
  markSessionDirty(state.sessionDirty);

  updateDynamicVolumeScales();
  updateTollCounters();
  syncLayerVisibility();
  populateMatrixSelect();
  renderLegend();
}

function addArrowImage() {
  if (map.hasImage("link-arrow")) return;
  const size = 24;
  const canvas = document.createElement("canvas");
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext("2d");
  ctx.beginPath();
  ctx.moveTo(5, 5);
  ctx.lineTo(19, 12);
  ctx.lineTo(5, 19);
  ctx.lineTo(9, 12);
  ctx.closePath();
  ctx.fillStyle = "#003A70";
  ctx.fill();
  ctx.lineWidth = 2.0;
  ctx.strokeStyle = "#ffffff";
  ctx.stroke();
  const imgData = ctx.getImageData(0, 0, size, size);
  map.addImage("link-arrow", { width: size, height: size, data: imgData.data }, { pixelRatio: 2 });
}

function addNetworkLayers() {
  if (!state.network) return;
  addArrowImage();

  map.addSource("zone-polygons", {
    type: "geojson",
    data: state.network.zone_polygons || { type: "FeatureCollection", features: [] }
  });
  map.addSource("links", { type: "geojson", data: state.network.links });
  map.addSource("connectors", { type: "geojson", data: state.network.connectors });
  map.addSource("nodes", { type: "geojson", data: state.network.nodes });
  map.addSource("zones", { type: "geojson", data: state.network.zones });
  map.addSource("desire", { type: "geojson", data: { type: "FeatureCollection", features: [] } });
  map.addSource("selected", { type: "geojson", data: { type: "FeatureCollection", features: [] } });

  // Zone boundary polygons (underneath connectors, links, and nodes)
  map.addLayer({
    id: "zone-polygons-fill",
    type: "fill",
    source: "zone-polygons",
    paint: {
      "fill-color": "#38bdf8",
      "fill-opacity": 0.04
    }
  });
  map.addLayer({
    id: "zone-polygons-outline",
    type: "line",
    source: "zone-polygons",
    paint: {
      "line-color": "#1e3a8a",
      "line-width": 2.5,
      "line-opacity": 0.82
    }
  });

  // Connectors (dashed lines)
  map.addLayer({
    id: "connectors-line",
    type: "line",
    source: "connectors",
    paint: {
      "line-color": "#64748b",
      "line-width": 1.3,
      "line-dasharray": [3, 3],
      "line-opacity": 0.7
    }
  });

  // Directed links with right-hand traffic offset so A->B and B->A appear side-by-side
  map.addLayer({
    id: "links-line",
    type: "line",
    source: "links",
    layout: { "line-cap": "round", "line-join": "round" },
    paint: {
      "line-color": COLOR_STYLES[state.colorMode].expr,
      "line-width": WIDTH_STYLES[state.widthMode],
      "line-offset": ["interpolate", ["linear"], ["zoom"], 10, 1.5, 13, 3.2, 16, 5.5],
      "line-opacity": 0.92
    }
  });

  // Direction arrows along links (locally rendered Canvas icon)
  map.addLayer({
    id: "links-arrows",
    type: "symbol",
    source: "links",
    minzoom: 10.5,
    layout: {
      "symbol-placement": "line",
      "symbol-spacing": 85,
      "icon-image": "link-arrow",
      "icon-size": ["interpolate", ["linear"], ["zoom"], 10.5, 0.75, 14, 1.15],
      "icon-offset": [0, 3.2],
      "icon-rotation-alignment": "map",
      "icon-pitch-alignment": "map",
      "icon-keep-upright": false,
      "icon-allow-overlap": true,
      "icon-ignore-placement": true
    }
  });

  // OD Desire lines
  map.addLayer({
    id: "desire-lines",
    type: "line",
    source: "desire",
    layout: { "line-cap": "round" },
    paint: {
      "line-color": "#ec4899",
      "line-width": ["interpolate", ["linear"], ["get", "norm"], 0, 1.4, 1, 7.5],
      "line-opacity": ["interpolate", ["linear"], ["get", "norm"], 0, 0.4, 1, 0.9]
    }
  });

  // Nodes (classic Visum white fill + navy ring)
  map.addLayer({
    id: "nodes-circle",
    type: "circle",
    source: "nodes",
    paint: {
      "circle-radius": ["interpolate", ["linear"], ["zoom"], 9, 2.3, 13, 4.2, 16, 6],
      "circle-color": "#ffffff",
      "circle-stroke-color": "#003A70",
      "circle-stroke-width": 1.6
    }
  });

  // Zone centroids
  map.addLayer({
    id: "zones-circle",
    type: "circle",
    source: "zones",
    paint: {
      "circle-radius": ["interpolate", ["linear"], ["zoom"], 9, 3.8, 13, 6.0],
      "circle-color": "#1e3a8a",
      "circle-stroke-color": "#ffffff",
      "circle-stroke-width": 1.6
    }
  });

  // Zone labels
  map.addLayer({
    id: "zones-label",
    type: "symbol",
    source: "zones",
    layout: {
      visibility: document.getElementById("lyr-zone-labels").checked ? "visible" : "none",
      "text-font": ["Noto Sans Regular"],
      "text-field": ["get", "label"],
      "text-size": 11,
      "text-offset": [0, -1.2],
      "text-anchor": "bottom"
    },
    paint: {
      "text-color": "#1e1b4b",
      "text-halo-color": "#ffffff",
      "text-halo-width": 1.6
    }
  });

  // Selection highlight (Visum cyan/gold marking)
  map.addLayer({
    id: "selected-line",
    type: "line",
    source: "selected",
    filter: ["==", ["geometry-type"], "LineString"],
    paint: {
      "line-color": "#00A3E0",
      "line-width": 7.5,
      "line-offset": ["interpolate", ["linear"], ["zoom"], 10, 1.5, 13, 3.2, 16, 5.5],
      "line-opacity": 0.95
    }
  });
  map.addLayer({
    id: "selected-point",
    type: "circle",
    source: "selected",
    filter: ["==", ["geometry-type"], "Point"],
    paint: {
      "circle-radius": 9.5,
      "circle-color": "rgba(0, 163, 224, 0.25)",
      "circle-stroke-color": "#006BB6",
      "circle-stroke-width": 2.5
    }
  });

  // High-contrast black dashed stripe ON TOP of flow bars AND selection highlight for tolled links (p_a > 0)
  map.addLayer({
    id: "links-toll-halo",
    type: "line",
    source: "links",
    filter: [">", ["coalesce", ["get", "toll_sek"], 0], 0],
    layout: { "line-cap": "butt", "line-join": "round" },
    paint: {
      "line-color": "#111827",
      "line-width": ["interpolate", ["linear"], ["zoom"], 10, 2.8, 13, 3.8, 16, 5.0],
      "line-dasharray": [2.2, 1.6],
      "line-offset": ["interpolate", ["linear"], ["zoom"], 10, 1.5, 13, 3.2, 16, 5.5],
      "line-opacity": 1.0
    }
  });

  // Toll price labels ("20 SEK") centered along tolled links (always on top)
  map.addLayer({
    id: "links-toll-labels",
    type: "symbol",
    source: "links",
    filter: [">", ["coalesce", ["get", "toll_sek"], 0], 0],
    layout: {
      visibility: document.getElementById("lyr-tolls")?.checked ? "visible" : "none",
      "symbol-placement": "line-center",
      "text-font": ["Noto Sans Regular"],
      "text-field": [
        "concat",
        ["to-string", ["/", ["round", ["*", ["get", "toll_sek"], 10]], 10]],
        " SEK"
      ],
      "text-size": 11,
      "text-offset": [0, -1.0],
      "text-allow-overlap": false
    },
    paint: {
      "text-color": "#111827",
      "text-halo-color": "#ffffff",
      "text-halo-width": 2.2
    }
  });

  syncLayerVisibility();
}

function syncLayerVisibility() {
  if (!map) return;
  const mapPairs = [
    ["lyr-links", "links-line"],
    ["lyr-arrows", "links-arrows"],
    ["lyr-tolls", "links-toll-halo"],
    ["lyr-tolls", "links-toll-labels"],
    ["lyr-connectors", "connectors-line"],
    ["lyr-nodes", "nodes-circle"],
    ["lyr-zones", "zones-circle"],
    ["lyr-zone-polygons", "zone-polygons-fill"],
    ["lyr-zone-polygons", "zone-polygons-outline"],
    ["lyr-zone-labels", "zones-label"],
    ["lyr-desire", "desire-lines"],
    ["lyr-buildings-3d", "buildings-3d"]
  ];
  for (const [cbId, lyrId] of mapPairs) {
    if (map.getLayer(lyrId)) {
      const vis = document.getElementById(cbId).checked ? "visible" : "none";
      map.setLayoutProperty(lyrId, "visibility", vis);
    }
  }
}

function get3DBuildingColorExpr(basemapKey) {
  if (basemapKey === "dark" || basemapKey === "dark_nolabels") {
    return [
      "interpolate", ["linear"], ["coalesce", ["get", "render_height"], 9],
      0, "#334155",
      20, "#475569",
      50, "#64748b"
    ];
  }
  return [
    "interpolate", ["linear"], ["coalesce", ["get", "render_height"], 9],
    0, "#d8dee6",
    20, "#c2ccd8",
    50, "#aab7c6"
  ];
}

function ensure3DBuildingsLayer() {
  if (!map || !map.isStyleLoaded()) return;
  if (!map.getSource("openfreemap-buildings")) {
    map.addSource("openfreemap-buildings", {
      type: "vector",
      url: "https://tiles.openfreemap.org/planet"
    });
  }
  if (!map.getLayer("buildings-3d")) {
    // Directional light for crisp 3D roof/wall shading
    if (typeof map.setLight === "function") {
      map.setLight({
        anchor: "viewport",
        color: "#ffffff",
        intensity: 0.45,
        position: [1.35, 195, 38]
      });
    }
    const beforeId = map.getLayer("zones-label") ? "zones-label" : undefined;
    map.addLayer(
      {
        id: "buildings-3d",
        type: "fill-extrusion",
        source: "openfreemap-buildings",
        "source-layer": "building",
        minzoom: 12.5,
        filter: ["!=", ["get", "hide_3d"], true],
        layout: {
          visibility: document.getElementById("lyr-buildings-3d")?.checked ? "visible" : "none"
        },
        paint: {
          "fill-extrusion-color": get3DBuildingColorExpr(state.basemap),
          "fill-extrusion-height": [
            "interpolate", ["linear"], ["zoom"],
            12.5, 0,
            13.5, ["coalesce", ["get", "render_height"], 9]
          ],
          "fill-extrusion-base": [
            "interpolate", ["linear"], ["zoom"],
            12.5, 0,
            13.5, ["coalesce", ["get", "render_min_height"], 0]
          ],
          "fill-extrusion-opacity": 0.86,
          "fill-extrusion-vertical-gradient": true
        }
      },
      beforeId
    );
  }
}

function set3DBuildingsVisible(visible) {
  const cb = document.getElementById("lyr-buildings-3d");
  if (cb) cb.checked = visible;
  if (visible) {
    ensure3DBuildingsLayer();
  }
  if (map && map.getLayer("buildings-3d")) {
    map.setLayoutProperty("buildings-3d", "visibility", visible ? "visible" : "none");
  }
}

function toggle3DView() {
  if (!map) return;
  state.is3DMode = !state.is3DMode;
  const btn = document.getElementById("btn-toggle-3d");
  if (btn) btn.classList.toggle("active-3d", state.is3DMode);

  if (state.is3DMode) {
    set3DBuildingsVisible(true);
    const targetZoom = Math.max(map.getZoom(), 14.0);
    map.easeTo({
      pitch: 52,
      bearing: -18,
      zoom: targetZoom,
      duration: 750
    });
    setStatus("3D Tilt & Buildings ON (Ctrl+Drag or Right-Drag to orbit)");
  } else {
    set3DBuildingsVisible(false);
    map.easeTo({
      pitch: 0,
      bearing: 0,
      duration: 600
    });
    setStatus("2D Top-Down view (3D Buildings OFF)");
  }
}

function renderLegend() {
  const styleDef = COLOR_STYLES[state.colorMode];
  document.getElementById("legend-heading").textContent = styleDef.title;
  const el = document.getElementById("legend");
  const rowsHtml = styleDef.legend
    .map(([col, label]) => `<div class="legend-row"><span class="swatch" style="background:${col}"></span><span>${label}</span></div>`)
    .join("");
  let statusHint = "";
  if (!state.assignedScenario) {
    statusHint = `<div class="legend-row" style="margin-top:4px;color:#64748b;font-size:10.5px;">Unassigned (0 flow) — run <strong>User Equilibrium</strong></div>`;
  } else if (state.widthMode === "diff_vol") {
    statusHint = `<div class="legend-row" style="margin-top:4px;color:#003A70;font-size:10.5px;"><strong>Δ vs Base</strong> · |ΔVol| bars: 0 – ${diffVolScaleRef.toLocaleString()} veh</div>`;
  } else if (state.widthMode === "vol") {
    statusHint = `<div class="legend-row" style="margin-top:4px;color:#003A70;font-size:10.5px;"><strong>${state.assignedScenario}</strong> · Bars: 0 – ${volScaleRef.toLocaleString()} veh</div>`;
  } else {
    statusHint = `<div class="legend-row" style="margin-top:4px;color:#003A70;font-size:10.5px;"><strong>${state.assignedScenario}</strong></div>`;
  }
  el.innerHTML = rowsHtml + statusHint;
  updateMapScenarioBar();
}

function updateMapScenarioBar() {
  const bar = document.getElementById("map-scenario-bar");
  const badge = document.getElementById("msb-badge");
  const txt = document.getElementById("msb-text");
  const right = document.getElementById("msb-right");
  if (!bar || !badge || !txt || !right) return;

  const isDiff = (state.colorMode === "diff_vol" || state.colorMode === "diff_tcur") && Boolean(state.baseScenario);
  bar.classList.toggle("is-diff", isDiff);

  if (isDiff) {
    const metricLbl = state.colorMode === "diff_vol" ? "Compare · Δ Vol" : "Compare · Δ tCur";
    badge.textContent = metricLbl;
    badge.className = "msb-badge diff";
    const currName = state.assignedScenario || "Current";
    const baseName = state.baseScenario.label;
    txt.className = "msb-text";
    txt.innerHTML = `${currName} <span class="msb-op">−</span> Base: ${baseName}`;
    txt.title = `${metricLbl}: ${currName} − Base (${baseName})`;
    right.innerHTML = state.editedSinceApply
      ? `<span class="msb-pill warn">Edits pending UE</span><span>Green = decrease · Red = increase</span>`
      : `<span>Green = decrease · Red = increase</span>`;
    return;
  }

  if (!state.assignedScenario) {
    badge.textContent = "Unassigned";
    badge.className = "msb-badge muted";
    txt.className = "msb-text muted";
    txt.textContent = "Empty network (0 flow) — run User Equilibrium to assign a demand matrix";
    txt.title = txt.textContent;
    right.innerHTML = "";
    return;
  }

  badge.textContent = "Assigned";
  badge.className = "msb-badge";
  txt.className = "msb-text";
  txt.textContent = state.assignedScenario;
  txt.title = `Assigned scenario: ${state.assignedScenario}`;
  const pills = [];
  if (state.editedSinceApply) {
    pills.push(`<span class="msb-pill warn" style="cursor:pointer;" onclick="openUeModal()" title="Link tolls or parameters were changed since the last Apply to Map &amp; Exit — click to run User Equilibrium">Edits not yet assigned (Run UE)</span>`);
  }
  if (state.baseScenario) {
    pills.push(`<span class="msb-pill base" title="Saved Base Scenario (A): ${state.baseScenario.label}">Base: ${state.baseScenario.label}</span>`);
  }
  right.innerHTML = pills.join("");
}

function fitToNetwork() {
  if (!state.network) return;
  const bounds = new maplibregl.LngLatBounds();
  for (const f of state.network.nodes.features) bounds.extend(f.geometry.coordinates);
  for (const f of state.network.zones.features) bounds.extend(f.geometry.coordinates);
  map.fitBounds(bounds, { padding: 40, duration: 500 });
}

function bindMapInteractions() {
  const interactiveLayers = ["zones-circle", "nodes-circle", "links-line", "connectors-line", "desire-lines", "zone-polygons-fill"];

  map.on("mousemove", (e) => {
    // Live coordinates in Visum status bar
    const { lng, lat } = e.lngLat;
    document.getElementById("sb-wgs84").textContent = `WGS84: ${lat.toFixed(5)}° N, ${lng.toFixed(5)}° E`;
    const rt = approxRt90(lng, lat);
    if (rt) {
      document.getElementById("sb-rt90").textContent = `RT90 X: ${Math.round(rt.x).toLocaleString()} m   Y: ${Math.round(rt.y).toLocaleString()} m`;
    }

    const feats = map.queryRenderedFeatures(e.point, { layers: interactiveLayers.filter(l => map.getLayer(l)) });
    if (!feats.length) {
      map.getCanvas().style.cursor = "";
      popup.remove();
      return;
    }
    map.getCanvas().style.cursor = "pointer";
    const f = feats[0];
    const p = f.properties;
    let html = "";
    if (p.feature_type === "link") {
      const tollSek = Number(p.toll_sek) || 0;
      const tollMin = tollTimeMin(tollSek);
      const tollLine = tollSek > 0
        ? `<br/><span style="color:#6b21a8;font-weight:700;">Toll p<sub>a</sub>: ${tollSek.toFixed(2)} SEK (+${tollMin.toFixed(2)} min)</span>`
        : "";
      let diffLine = "";
      if (state.baseScenario && p.base_vol != null) {
        const dv = Number(p.diff_vol) || 0;
        const dt = Number(p.diff_tcur_min) || 0;
        const vCol = dv < -0.5 ? "#15803d" : dv > 0.5 ? "#dc2626" : "#64748b";
        const pctStr = p.diff_vol_pct != null ? ` (${dv >= 0 ? "+" : ""}${Number(p.diff_vol_pct).toFixed(1)}%)` : "";
        diffLine = `<br/><span style="color:${vCol};font-weight:700;">Δ vs Base: ${dv >= 0 ? "+" : ""}${dv.toFixed(1)} veh${pctStr} · ΔtCur ${dt >= 0 ? "+" : ""}${dt.toFixed(2)}m</span>`;
      }
      html = `<strong>Link #${p.link_id}</strong> (${p.from_node_id} → ${p.to_node_id})<br/>
        Type: ${p.link_type_name || p.link_type_id} · Len: ${Number(p.length_m).toFixed(0)} m<br/>
        v0: <b>${Number(p.v0_prt_kmh).toFixed(1)} km/h</b> · Cap: ${p.cap_prt}<br/>
        Vol: <b>${Number(p.assigned_vol_prt).toFixed(1)}</b> · V/C: <b>${Number(p.vc_ratio).toFixed(2)}</b><br/>
        t0: ${Number(p.t0_prt_min).toFixed(2)} min · tcur: ${Number(p.tcur_prt_min).toFixed(2)} min${tollLine}${diffLine}`;
    } else if (p.feature_type === "zone") {
      const hasPolysLayer = Boolean(state.meta?.has_zone_polygons);
      const extTag = hasPolysLayer && !p.has_polygon ? `<br/><em>External cordon zone (entry/exit)</em>` : "";
      const areaLine = hasPolysLayer && p.has_polygon && p.area_km2 != null ? `<br/>Area: <b>${Number(p.area_km2).toFixed(2)} km²</b>` : "";
      const flowLine = p.demand_matrix_code
        ? `<br/>Car Trips (${p.demand_matrix_code}): Orig <b>${Number(p.origin_trips).toFixed(0)}</b> · Dest <b>${Number(p.dest_trips).toFixed(0)}</b>`
        : "";
      html = `<strong>Zone ${p.zone_id}</strong> ${p.name ? "— " + p.name : ""}${extTag}${areaLine}${flowLine}<br/>Coord: (${Number(p.x).toFixed(0)}, ${Number(p.y).toFixed(0)})`;
    } else if (p.feature_type === "zone_polygon") {
      const matCode = p.demand_matrix_code || "TotBil";
      const orig = p.origin_trips != null ? p.origin_trips : p.totbil_origin_trips;
      const dest = p.dest_trips != null ? p.dest_trips : p.totbil_dest_trips;
      html = `<strong>Zone ${p.zone_id}</strong> ${p.name ? "— " + p.name : ""}<br/>
        Area: <b>${Number(p.area_km2).toFixed(2)} km²</b><br/>
        Car Trips (${matCode}): Orig <b>${Number(orig).toFixed(0)}</b> · Dest <b>${Number(dest).toFixed(0)}</b>`;
    } else if (p.feature_type === "node") {
      html = `<strong>Node ${p.node_id}</strong><br/>Coord: (${Number(p.x).toFixed(0)}, ${Number(p.y).toFixed(0)})<br/>Turn Vol: ${Number(p.assigned_node_turn_vol_prt).toFixed(1)}`;
    } else if (p.feature_type === "connector") {
      html = `<strong>Connector</strong> (${p.direction})<br/>Zone ${p.zone_id} ↔ Node ${p.node_id}<br/>Len: ${Number(p.length_m).toFixed(0)} m · t0: ${Number(p.t0_prt_sec).toFixed(0)}s · Vol: ${Number(p.assigned_vol_prt).toFixed(1)}`;
    } else if (p.feature_type === "desire") {
      html = `<strong>OD Desire Line (${p.matrix_code})</strong><br/>
        Zone ${p.origin_zone_id} ${p.origin_name || ""} → Zone ${p.destination_zone_id} ${p.destination_name || ""}<br/>
        Value: <b>${Number(p.value).toFixed(2)}</b>`;
    }
    popup.setLngLat(e.lngLat).setHTML(html).addTo(map);
  });

  let boxDrag = null;
  let suppressNextClick = false;
  const mapContainer = map.getCanvasContainer();
  const boxEl = document.getElementById("box-select-rect");

  mapContainer.addEventListener("mousedown", (ev) => {
    if (!(ev.shiftKey && ev.button === 0)) return;
    ev.preventDefault();
    if (map.dragPan) map.dragPan.disable();
    const rect = mapContainer.getBoundingClientRect();
    boxDrag = {
      startX: ev.clientX - rect.left,
      startY: ev.clientY - rect.top,
      curX: ev.clientX - rect.left,
      curY: ev.clientY - rect.top,
      additive: ev.ctrlKey || ev.metaKey
    };
    if (boxEl) {
      boxEl.style.left = `${boxDrag.startX}px`;
      boxEl.style.top = `${boxDrag.startY}px`;
      boxEl.style.width = "0px";
      boxEl.style.height = "0px";
      boxEl.classList.remove("hidden");
    }
  });

  window.addEventListener("mousemove", (ev) => {
    if (!boxDrag) return;
    const rect = mapContainer.getBoundingClientRect();
    boxDrag.curX = ev.clientX - rect.left;
    boxDrag.curY = ev.clientY - rect.top;
    if (boxEl) {
      const x = Math.min(boxDrag.startX, boxDrag.curX);
      const y = Math.min(boxDrag.startY, boxDrag.curY);
      const w = Math.abs(boxDrag.curX - boxDrag.startX);
      const h = Math.abs(boxDrag.curY - boxDrag.startY);
      boxEl.style.left = `${x}px`;
      boxEl.style.top = `${y}px`;
      boxEl.style.width = `${w}px`;
      boxEl.style.height = `${h}px`;
    }
  });

  window.addEventListener("mouseup", () => {
    if (!boxDrag) return;
    const drag = boxDrag;
    boxDrag = null;
    if (map.dragPan) map.dragPan.enable();
    if (boxEl) boxEl.classList.add("hidden");

    const x1 = Math.min(drag.startX, drag.curX);
    const y1 = Math.min(drag.startY, drag.curY);
    const x2 = Math.max(drag.startX, drag.curX);
    const y2 = Math.max(drag.startY, drag.curY);
    if (x2 - x1 < 4 && y2 - y1 < 4) return;

    suppressNextClick = true;
    setTimeout(() => { suppressNextClick = false; }, 50);

    const hits = map.queryRenderedFeatures([[x1, y1], [x2, y2]], {
      layers: map.getLayer("links-line") ? ["links-line"] : []
    });
    if (!drag.additive) state.selectedLinkIndices.clear();
    let lastFeat = null;
    for (const h of hits) {
      const lidx = h.properties.link_index;
      if (lidx !== undefined && lidx !== null) {
        state.selectedLinkIndices.add(Number(lidx));
        lastFeat = getLinkByIndex(Number(lidx)) || lastFeat;
      }
    }
    if (lastFeat) {
      state.selected = lastFeat;
      renderInspector(lastFeat);
    }
    syncSelectedMapHighlight();
    toast(`Selected ${state.selectedLinkIndices.size} link${state.selectedLinkIndices.size === 1 ? "" : "s"} — click "Edit in Links Tab" to set tolls`);
  });

  map.on("click", (e) => {
    if (suppressNextClick) return;
    const isMulti = Boolean(e.originalEvent && (e.originalEvent.ctrlKey || e.originalEvent.metaKey));
    const queryLayers = isMulti
      ? (map.getLayer("links-line") ? ["links-line"] : [])
      : interactiveLayers.filter(l => map.getLayer(l));
    const feats = map.queryRenderedFeatures(e.point, { layers: queryLayers });
    if (!feats.length) return;
    const hit = feats[0];
    const t = hit.properties.feature_type;
    let full = null;
    if (t === "link") full = state.network.links.features.find(f => f.properties.link_index === hit.properties.link_index);
    else if (t === "zone" || t === "zone_polygon") full = state.network.zones.features.find(f => f.properties.zone_id === hit.properties.zone_id);
    else if (t === "node") full = state.network.nodes.features.find(f => f.properties.node_id === hit.properties.node_id);
    else if (t === "connector") full = state.network.connectors.features.find(f => f.properties.directed_index === hit.properties.directed_index);
    if (!full) return;

    if (isMulti && t === "link") {
      const lidx = full.properties.link_index;
      if (state.selectedLinkIndices.has(lidx)) {
        state.selectedLinkIndices.delete(lidx);
      } else {
        state.selectedLinkIndices.add(lidx);
      }
      state.selected = full;
      highlightActiveNetRow("link");
      renderInspector(full);
      syncSelectedMapHighlight();
      setStatus(`${state.selectedLinkIndices.size} link${state.selectedLinkIndices.size === 1 ? "" : "s"} selected (Ctrl+Click to toggle, Shift+Drag for box)`);
    } else {
      selectFeature(full);
    }
  });
}

function syncSelectedMapHighlight() {
  const feats = [];
  if (state.selectedLinkIndices.size > 0 && state.network) {
    for (const f of state.network.links.features) {
      if (state.selectedLinkIndices.has(f.properties.link_index)) feats.push(f);
    }
  } else if (state.selected) {
    feats.push(state.selected);
  }
  if (map && map.getSource("selected")) {
    map.getSource("selected").setData({ type: "FeatureCollection", features: feats });
  }
  const n = state.selectedLinkIndices.size;
  const banner = document.getElementById("selection-banner");
  const txt = document.getElementById("selection-banner-text");
  if (banner && txt) {
    txt.textContent = `${n} link${n === 1 ? "" : "s"} selected`;
    banner.classList.toggle("hidden", n === 0);
  }
  const bmSelBtn = document.getElementById("btn-bm-selected");
  if (bmSelBtn) bmSelBtn.disabled = !state.selected;
}

function addOppositeDirectionsToSelection() {
  if (!state.network || state.selectedLinkIndices.size === 0) return;
  const selLinkIds = new Set();
  for (const f of state.network.links.features) {
    if (state.selectedLinkIndices.has(f.properties.link_index)) {
      selLinkIds.add(f.properties.link_id);
    }
  }
  const before = state.selectedLinkIndices.size;
  for (const f of state.network.links.features) {
    if (selLinkIds.has(f.properties.link_id)) {
      state.selectedLinkIndices.add(f.properties.link_index);
    }
  }
  const added = state.selectedLinkIndices.size - before;
  syncSelectedMapHighlight();
  const linksModal = document.getElementById("modal-links");
  if (linksModal && !linksModal.classList.contains("hidden")) renderLinksTable();
  toast(added > 0 ? `Added ${added} opposite direction link${added === 1 ? "" : "s"} (${state.selectedLinkIndices.size} selected)` : "All opposite directions already selected");
}

function clearLinkSelection() {
  state.selectedLinkIndices.clear();
  if (state.selected?.properties?.feature_type === "link") {
    state.selected = null;
  }
  syncSelectedMapHighlight();
  const linksModal = document.getElementById("modal-links");
  if (linksModal && !linksModal.classList.contains("hidden")) renderLinksTable();
}

function highlightActiveNetRow(featureType) {
  document.querySelectorAll(".net-row").forEach(r => r.classList.remove("active-row"));
  const mapRow = { node: "lyr-nodes", link: "lyr-links", zone: "lyr-zones", connector: "lyr-connectors" };
  const cb = document.getElementById(mapRow[featureType]);
  if (cb) cb.closest(".net-row").classList.add("active-row");
}

function selectFeature(feature, fly = false) {
  state.selected = feature;
  state.selectedLinkIndices.clear();
  if (feature?.properties?.feature_type === "link") {
    state.selectedLinkIndices.add(feature.properties.link_index);
  }
  highlightActiveNetRow(feature.properties.feature_type);
  syncSelectedMapHighlight();
  if (fly) {
    const g = feature.geometry;
    if (g.type === "Point") {
      map.flyTo({ center: g.coordinates, zoom: Math.max(map.getZoom(), 13.5), duration: 600 });
    } else if (g.type === "LineString") {
      const b = new maplibregl.LngLatBounds();
      g.coordinates.forEach(c => b.extend(c));
      map.fitBounds(b, { padding: 120, maxZoom: 14.5, duration: 600 });
    }
  }
  renderInspector(feature);
}

function renderInspector(feature) {
  const p = feature.properties;
  const titleEl = document.getElementById("inspector-title");
  const badgeEl = document.getElementById("inspector-type");
  const bodyEl = document.getElementById("inspector-body");

  if (p.feature_type === "link") {
    titleEl.textContent = `Quick View — Link #${p.link_id}`;
    badgeEl.textContent = `${p.from_node_id} → ${p.to_node_id}`;
    badgeEl.classList.remove("muted");
    const opposite = state.network.links.features.find(
      f => f.properties.link_id === p.link_id && f.properties.link_index !== p.link_index
    );
    const ltOptions = state.meta.link_types
      .map(lt => `<option value="${lt.link_type_id}" ${Number(lt.link_type_id) === p.link_type_id ? "selected" : ""}>${lt.link_type_id}: ${lt.name || "(unnamed)"}</option>`)
      .join("");
    const vcClass = p.vc_ratio >= 1.0 ? "danger" : p.vc_ratio >= 0.75 ? "warn" : "";
    const v0Warn = p.v0_prt_kmh > 130 ? `<div class="hint" style="border-color:#f59e0b;background:#fef3c7;color:#92400e;margin-bottom:8px;">Note: v0 = ${p.v0_prt_kmh} km/h in source .ver file (likely typo; opposite direction is ${opposite ? opposite.properties.v0_prt_kmh : "?"} km/h).</div>` : "";

    const tollSek = Number(p.toll_sek) || 0;
    const tollMin = tollTimeMin(tollSek);
    const tgenMin = p.tcur_prt_min + tollMin;
    let qvDiffRows = "";
    if (state.baseScenario && p.base_vol != null) {
      const dv = Number(p.diff_vol) || 0;
      const dt = Number(p.diff_tcur_min) || 0;
      const dvCls = dv < -0.5 ? "delta-good" : dv > 0.5 ? "delta-bad" : "delta-neutral";
      const dtCls = dt < -0.005 ? "delta-good" : dt > 0.005 ? "delta-bad" : "delta-neutral";
      const pct = p.diff_vol_pct != null ? ` (${dv >= 0 ? "+" : ""}${Number(p.diff_vol_pct).toFixed(1)}%)` : "";
      qvDiffRows = `
        <tr><th>Δ Vol (vs Base)</th><td class="${dvCls}">${dv >= 0 ? "+" : ""}${dv.toFixed(1)}${pct} <span style="color:#64748b;font-weight:400;">[Base ${Number(p.base_vol).toFixed(1)}]</span></td></tr>
        <tr><th>Δ tCur (vs Base)</th><td class="${dtCls}">${dt >= 0 ? "+" : ""}${dt.toFixed(3)} min</td></tr>
      `;
    }

    bodyEl.innerHTML = `
      ${v0Warn}
      <table class="qv-table">
        <tr><th>Link No / Index</th><td>#${p.link_id} (idx ${p.link_index})</td></tr>
        <tr><th>FromNode → ToNode</th><td>${p.from_node_id} → ${p.to_node_id}</td></tr>
        <tr><th>VolVehPrT (Car)</th><td>${p.assigned_vol_prt.toFixed(1)}</td></tr>
        <tr><th>Vol / Cap (V/C)</th><td class="${vcClass}" id="live-vc">${p.vc_ratio.toFixed(3)}</td></tr>
        <tr><th>t0_PrTSys (Car)</th><td id="live-t0">${p.t0_prt_min.toFixed(3)} min</td></tr>
        <tr><th>tCur_PrTSys (Car)</th><td id="live-tcur">${p.tcur_prt_min.toFixed(3)} min</td></tr>
        <tr><th>Toll Time (VoT ${state.votSekPerHour})</th><td id="live-toll-min">+${tollMin.toFixed(3)} min</td></tr>
        <tr><th>tGen (tCur + Toll)</th><td id="live-tgen"><strong>${tgenMin.toFixed(3)} min</strong></td></tr>
        ${qvDiffRows}
      </table>
      ${opposite ? `<button class="btn secondary btn-sm" style="width:100%;margin-bottom:8px;" id="btn-jump-opp">Opposite Direction (${opposite.properties.from_node_id} → ${opposite.properties.to_node_id})</button>` : ""}
      <form id="edit-link-form" class="card edit-form">
        <h2>Edit Link Attributes</h2>
        <label class="field"><span>TypeNo (Link Type)</span><select name="link_type_id">${ltOptions}</select></label>
        <div class="grid-2">
          <label class="field"><span>v0PrT (km/h)</span><input name="v0_prt_kmh" type="number" step="any" value="${p.v0_prt_kmh}" required /></label>
          <label class="field"><span>CapPrT</span><input name="cap_prt" type="number" step="1" value="${p.cap_prt}" required /></label>
        </div>
        <div class="grid-2">
          <label class="field"><span>Length (m)</span><input name="length_m" type="number" step="any" value="${p.length_m.toFixed(3)}" required /></label>
          <label class="field"><span>NumLanes</span><input name="num_lanes" type="number" step="1" value="${p.num_lanes}" required /></label>
        </div>
        <div class="grid-3">
          <label class="field"><span>BPR c</span><input name="vdf_c" type="number" step="any" value="${p.vdf_c}" required /></label>
          <label class="field"><span>BPR a</span><input name="vdf_a" type="number" step="any" value="${p.vdf_a}" required /></label>
          <label class="field"><span>BPR b</span><input name="vdf_b" type="number" step="any" value="${p.vdf_b}" required /></label>
        </div>
        <div class="qv-toll-row">
          <label class="field" style="margin:0;">
            <span>Congestion Toll p<sub>a</sub> (SEK)</span>
            <input name="toll_sek" type="number" step="any" min="0" value="${tollSek}" required />
          </label>
        </div>
        <div class="form-actions">
          <button type="submit" class="btn primary" style="flex:1">Apply to Scenario</button>
        </div>
      </form>
    `;

    if (opposite) {
      document.getElementById("btn-jump-opp").onclick = () => selectFeature(opposite, false);
    }

    const form = document.getElementById("edit-link-form");
    form.addEventListener("input", () => {
      const fd = new FormData(form);
      const len = parseFloat(fd.get("length_m"));
      const v0 = parseFloat(fd.get("v0_prt_kmh"));
      const cap = parseFloat(fd.get("cap_prt"));
      const c = parseFloat(fd.get("vdf_c"));
      const a = parseFloat(fd.get("vdf_a"));
      const b = parseFloat(fd.get("vdf_b"));
      const toll = Math.max(0, parseFloat(fd.get("toll_sek")) || 0);
      if (len > 0 && v0 > 0 && cap > 0 && c > 0) {
        const t0 = (len / 1000) / v0 * 60;
        const tcur = t0 * (1 + a * Math.pow(p.assigned_vol_prt / (c * cap), b));
        const tToll = tollTimeMin(toll);
        document.getElementById("live-t0").textContent = `${t0.toFixed(3)} min`;
        document.getElementById("live-tcur").textContent = `${tcur.toFixed(3)} min`;
        document.getElementById("live-toll-min").textContent = `+${tToll.toFixed(3)} min`;
        document.getElementById("live-tgen").innerHTML = `<strong>${(tcur + tToll).toFixed(3)} min</strong>`;
        document.getElementById("live-vc").textContent = (p.assigned_vol_prt / (c * cap)).toFixed(3);
      }
    });
    form.addEventListener("submit", (e) => {
      e.preventDefault();
      const fd = new FormData(form);
      const len = parseFloat(fd.get("length_m"));
      const v0 = parseFloat(fd.get("v0_prt_kmh"));
      const cap = parseInt(fd.get("cap_prt"), 10);
      const lanes = parseInt(fd.get("num_lanes"), 10);
      const ltId = parseInt(fd.get("link_type_id"), 10);
      const c = parseFloat(fd.get("vdf_c"));
      const a = parseFloat(fd.get("vdf_a"));
      const b = parseFloat(fd.get("vdf_b"));
      const toll = parseFloat(fd.get("toll_sek"));
      if (!(len > 0) || !(v0 > 0) || !(cap > 0) || !(c > 0) || a < 0 || b < 0 || !(toll >= 0)) {
        return toast("Invalid link attribute values", true);
      }
      updateLinkSessionField(p.link_index, {
        length_m: len,
        v0_prt_kmh: v0,
        cap_prt: cap,
        num_lanes: lanes,
        link_type_id: ltId,
        vdf_c: c,
        vdf_a: a,
        vdf_b: b,
        toll_sek: toll
      });
      toast(`Updated Link #${p.link_id} (p_a = ${toll} SEK) in browser session — re-run UE to recompute flows`);
    });
  } else if (p.feature_type === "zone") {
    titleEl.textContent = `Quick View — Zone ${p.zone_id}`;
    badgeEl.textContent = p.name || "Zone";
    badgeEl.classList.remove("muted");
    const matOpts = state.meta.matrices
      .map(m => `<option value="${m.code}">${m.matrix_id}: ${m.code} — ${m.name}</option>`)
      .join("");

    const hasPolysLayer = Boolean(state.meta?.has_zone_polygons);
    const zoneTypeRow = hasPolysLayer
      ? `<tr><th>Zone Type</th><td>${p.has_polygon ? `Internal (${Number(p.area_km2).toFixed(2)} km²)` : "External cordon (entry/exit)"}</td></tr>`
      : "";
    const demandRows = p.demand_matrix_code
      ? `<tr><th>Origin Trips (${p.demand_matrix_code})</th><td><b>${Number(p.origin_trips).toFixed(1)}</b></td></tr>
         <tr><th>Dest Trips (${p.demand_matrix_code})</th><td><b>${Number(p.dest_trips).toFixed(1)}</b></td></tr>`
      : "";

    bodyEl.innerHTML = `
      <table class="qv-table">
        <tr><th>Zone No</th><td>${p.zone_id}</td></tr>
        <tr><th>Name</th><td>${p.name || "—"}</td></tr>
        ${zoneTypeRow}
        ${demandRows}
        <tr><th>XCoord</th><td>${p.x.toFixed(2)} m</td></tr>
        <tr><th>YCoord</th><td>${p.y.toFixed(2)} m</td></tr>
      </table>
      <div class="card">
        <h2>Desire Lines (OD Flows / Costs)</h2>
        <label class="field"><span>Matrix</span><select id="dl-matrix">${matOpts}</select></label>
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:6px;">
          <button class="btn primary btn-sm" id="btn-dl-out">Outgoing (${p.zone_id} →)</button>
          <button class="btn secondary btn-sm" id="btn-dl-in">Incoming (→ ${p.zone_id})</button>
        </div>
        <button class="btn ghost btn-sm" style="width:100%;margin-top:6px;" id="btn-open-zone-mat">Open Matrix Table for Zone ${p.zone_id}</button>
      </div>
      <form id="edit-zone-form" class="card edit-form">
        <h2>Edit Zone Attributes</h2>
        <label class="field"><span>Name</span><input name="name" type="text" value="${p.name || ""}" /></label>
        <div class="grid-2">
          <label class="field"><span>XCoord (RT90 m)</span><input name="x" type="number" step="any" value="${p.x.toFixed(3)}" required /></label>
          <label class="field"><span>YCoord (RT90 m)</span><input name="y" type="number" step="any" value="${p.y.toFixed(3)}" required /></label>
        </div>
        <div class="form-actions"><button type="submit" class="btn primary" style="flex:1">Apply to Scenario</button></div>
      </form>
    `;

    document.getElementById("btn-dl-out").onclick = () => showDesireLines(document.getElementById("dl-matrix").value, p.zone_id, "outgoing", p.name);
    document.getElementById("btn-dl-in").onclick = () => showDesireLines(document.getElementById("dl-matrix").value, p.zone_id, "incoming", p.name);
    document.getElementById("btn-open-zone-mat").onclick = () => {
      document.getElementById("matrix-select").value = document.getElementById("dl-matrix").value;
      document.getElementById("matrix-origin-filter").value = p.zone_id;
      document.getElementById("matrix-dest-filter").value = "";
      openModal("modal-matrices");
      queryMatrix();
    };
    document.getElementById("edit-zone-form").addEventListener("submit", (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      p.name = String(fd.get("name") || "").trim();
      p.label = `${p.zone_id} ${p.name}`.trim();
      p.x = parseFloat(fd.get("x"));
      p.y = parseFloat(fd.get("y"));
      markSessionDirty(true);
      syncMapFromSessionState();
      toast(`Updated Zone ${p.zone_id} in browser session`);
    });
  } else if (p.feature_type === "connector") {
    titleEl.textContent = `Quick View — Connector`;
    badgeEl.textContent = `${p.direction} · Z${p.zone_id}↔N${p.node_id}`;
    badgeEl.classList.remove("muted");
    bodyEl.innerHTML = `
      <table class="qv-table">
        <tr><th>Direction</th><td>${p.direction}</td></tr>
        <tr><th>ZoneNo</th><td>${p.zone_id} ${p.zone_name || ""}</td></tr>
        <tr><th>NodeNo</th><td>${p.node_id}</td></tr>
        <tr><th>VolVehPrT</th><td>${p.assigned_vol_prt.toFixed(1)}</td></tr>
        <tr><th>t0_PrTSys</th><td>${p.t0_prt_min.toFixed(3)} min</td></tr>
      </table>
      <form id="edit-conn-form" class="card edit-form">
        <h2>Edit Connector Attributes</h2>
        <div class="grid-2">
          <label class="field"><span>Length (m)</span><input name="length_m" type="number" step="any" value="${p.length_m.toFixed(2)}" required /></label>
          <label class="field"><span>t0_PrT (sec)</span><input name="t0_prt_sec" type="number" step="any" value="${p.t0_prt_sec}" required /></label>
        </div>
        <label class="field"><span>CapPrT</span><input name="cap_prt" type="number" step="1" value="${p.cap_prt}" required /></label>
        <div class="form-actions"><button type="submit" class="btn primary" style="flex:1">Apply to Scenario</button></div>
      </form>
    `;
    document.getElementById("edit-conn-form").addEventListener("submit", (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      const len = parseFloat(fd.get("length_m"));
      const t0Sec = parseFloat(fd.get("t0_prt_sec"));
      const cap = parseInt(fd.get("cap_prt"), 10);
      if (!(len >= 0) || !(t0Sec >= 0)) return toast("Invalid connector values", true);
      p.length_m = len;
      p.t0_prt_sec = t0Sec;
      p.t0_prt_min = t0Sec / 60.0;
      p.cap_prt = cap;
      state.overrides.connectors[String(p.directed_index)] = {
        length_m: len,
        t0_prt_sec: t0Sec,
        cap_prt: cap
      };
      state.editedSinceApply = true;
      markSessionDirty(true);
      syncMapFromSessionState();
      toast(`Updated Connector #${p.directed_index} in browser session`);
    });
  } else if (p.feature_type === "node") {
    titleEl.textContent = `Quick View — Node ${p.node_id}`;
    badgeEl.textContent = `Index ${p.node_index}`;
    badgeEl.classList.remove("muted");
    const nodeTurns = state.turnsByNode.get(p.node_id) || [];
    const hasTurnVols = nodeTurns.some(t => (Number(t.vol) || 0) > 0.05);
    const hasBaseTurns = Boolean(state.baseScenario?.turn_vol && state.baseScenario.turn_vol.length === (state.network?.turns?.length || 0));
    const turnsSection = nodeTurns.length ? `
      <div class="card">
        <div class="turn-card-hdr">
          <h2>Turning Movements (${nodeTurns.length})</h2>
          <label class="turn-filter-lbl"><input type="checkbox" id="qv-turns-nz" ${hasTurnVols ? "checked" : ""} /> Non-zero</label>
        </div>
        <div class="turn-scroll">
          <table class="turn-table">
            <thead>
              <tr>
                <th>From → To</th>
                <th>Dir</th>
                <th class="num">t0</th>
                <th class="num">Vol</th>
                ${hasBaseTurns ? `<th class="num">Δ Vol</th>` : ""}
              </tr>
            </thead>
            <tbody id="qv-turns-tbody"></tbody>
          </table>
        </div>
        <div class="turn-note">${
          !state.assignedScenario
            ? "Run User Equilibrium (with Turn delays checked) to compute turning volumes. Hover any row to highlight the movement on the map."
            : (state.currentRunMeta && state.currentRunMeta.use_turns === false)
              ? "Turn delays were unchecked in the last UE run — check Turn delays in UE to compute turning volumes."
              : "Hover a movement to highlight incoming → outgoing links on the map."
        }</div>
      </div>
    ` : "";

    bodyEl.innerHTML = `
      <table class="qv-table">
        <tr><th>Node No</th><td>${p.node_id}</td></tr>
        <tr><th>VolVehPrT (Turns)</th><td>${p.assigned_node_turn_vol_prt.toFixed(1)}</td></tr>
        <tr><th>ZCoord</th><td>${p.z.toFixed(2)} m</td></tr>
      </table>
      ${turnsSection}
      <form id="edit-node-form" class="card edit-form">
        <h2>Edit Node Coordinates (RT90)</h2>
        <div class="grid-2">
          <label class="field"><span>XCoord (RT90 m)</span><input name="x" type="number" step="any" value="${p.x.toFixed(3)}" required /></label>
          <label class="field"><span>YCoord (RT90 m)</span><input name="y" type="number" step="any" value="${p.y.toFixed(3)}" required /></label>
        </div>
        <div class="form-actions"><button type="submit" class="btn primary" style="flex:1">Apply to Scenario</button></div>
      </form>
    `;

    if (nodeTurns.length) {
      const nzCb = document.getElementById("qv-turns-nz");
      const tbody = document.getElementById("qv-turns-tbody");
      const dirBadge = (t) => {
        if (!t.car_allowed) return `<span class="turn-dir turn-dir-ban">✕ Ban</span>`;
        if (t.orientation === "left") return `<span class="turn-dir turn-dir-left">← L</span>`;
        if (t.orientation === "straight") return `<span class="turn-dir turn-dir-straight">↑ S</span>`;
        if (t.orientation === "right") return `<span class="turn-dir turn-dir-right">→ R</span>`;
        if (t.orientation === "uturn" || t.is_uturn) return `<span class="turn-dir turn-dir-uturn">↺ U</span>`;
        return `<span class="turn-dir turn-dir-other">•</span>`;
      };
      const renderTurnsRows = () => {
        const nzOnly = Boolean(nzCb?.checked);
        let rows = nodeTurns.filter(t => {
          if (!nzOnly) return true;
          const v = Number(t.vol) || 0;
          const dv = hasBaseTurns ? Math.abs(Number(t.diff_vol) || 0) : 0;
          return v > 0.05 || dv > 0.05;
        });
        rows.sort((a, b) => (Number(b.vol) || 0) - (Number(a.vol) || 0) || a.from_node_id - b.from_node_id || a.to_node_id - b.to_node_id);
        if (!rows.length) {
          tbody.innerHTML = `<tr><td colspan="${hasBaseTurns ? 5 : 4}" style="text-align:center;color:#64748b;padding:10px;">No non-zero turns — uncheck "Non-zero" to view all movements.</td></tr>`;
          return;
        }
        tbody.innerHTML = rows.map(t => {
          const v = Number(t.vol) || 0;
          const cls = !t.car_allowed ? "turn-banned" : (v <= 0.05 ? "turn-zero" : "");
          const t0Txt = t.t0_prt_sec > 0 ? `${Math.round(t.t0_prt_sec)}s` : "0s";
          let diffTd = "";
          if (hasBaseTurns) {
            const dv = Number(t.diff_vol) || 0;
            diffTd = `<td class="num">${fmtDeltaCell(dv, 1, true)}</td>`;
          }
          return `<tr class="${cls}" data-fl="${t.from_link_index}" data-tl="${t.to_link_index}" title="Link #${t.from_link_id} (${t.from_node_id}→${t.via_node_id}) → Link #${t.to_link_id} (${t.via_node_id}→${t.to_node_id})${t.car_allowed ? "" : " [Prohibited]"}">
            <td><strong>${t.from_node_id}</strong> → <strong>${t.to_node_id}</strong></td>
            <td>${dirBadge(t)}</td>
            <td class="num">${t0Txt}</td>
            <td class="num">${v > 0.05 ? `<strong>${v.toFixed(1)}</strong>` : "0.0"}</td>
            ${diffTd}
          </tr>`;
        }).join("");
      };
      renderTurnsRows();
      if (nzCb) nzCb.addEventListener("change", renderTurnsRows);
      if (tbody) {
        tbody.addEventListener("mouseover", (ev) => {
          const tr = ev.target.closest("tr[data-fl]");
          if (!tr || !map || !map.getSource("selected")) return;
          const fl = getLinkByIndex(Number(tr.dataset.fl));
          const tl = getLinkByIndex(Number(tr.dataset.tl));
          const feats = [feature];
          if (fl) feats.push(fl);
          if (tl && tl !== fl) feats.push(tl);
          map.getSource("selected").setData({ type: "FeatureCollection", features: feats });
        });
        tbody.addEventListener("mouseleave", () => {
          syncSelectedMapHighlight();
        });
      }
    }
    document.getElementById("edit-node-form").addEventListener("submit", (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      p.x = parseFloat(fd.get("x"));
      p.y = parseFloat(fd.get("y"));
      markSessionDirty(true);
      syncMapFromSessionState();
      toast(`Updated Node ${p.node_id} in browser session`);
    });
  }
}

async function refreshNetworkAndReselect(type, id) {
  await loadAllData();
  map.getSource("links").setData(state.network.links);
  map.getSource("nodes").setData(state.network.nodes);
  map.getSource("zones").setData(state.network.zones);
  map.getSource("connectors").setData(state.network.connectors);
  if (map.getLayer("links-line")) {
    map.setPaintProperty("links-line", "line-width", WIDTH_STYLES[state.widthMode]);
    map.setPaintProperty("links-line", "line-color", COLOR_STYLES[state.colorMode].expr);
  }

  let found = null;
  if (type === "link") found = state.network.links.features.find(f => f.properties.link_index === id);
  else if (type === "zone") found = state.network.zones.features.find(f => f.properties.zone_id === id);
  else if (type === "node") found = state.network.nodes.features.find(f => f.properties.node_id === id);
  else if (type === "connector") found = state.network.connectors.features.find(f => f.properties.directed_index === id);
  if (found) selectFeature(found, false);
}

async function showDesireLines(code, zoneId = null, direction = "outgoing", zoneName = "") {
  const qs = new URLSearchParams({ top: zoneId ? "50" : "60" });
  if (zoneId !== null) {
    qs.set("zone_id", String(zoneId));
    qs.set("direction", direction);
  }
  const res = await fetch(`api/matrices/${encodeURIComponent(code)}/desire_lines?${qs.toString()}`);
  const fc = await res.json();
  state.desireData = fc;
  map.getSource("desire").setData(fc);
  document.getElementById("cnt-desire").textContent = fc.features.length;
  document.getElementById("desire-banner-text").textContent = zoneId !== null
    ? `Desire lines: ${code} (${direction} ${direction === "outgoing" ? "from" : "to"} Zone ${zoneId}${zoneName ? " " + zoneName : ""}, top ${fc.features.length})`
    : `Desire lines: ${code} (top ${fc.features.length} OD pairs across network — click any Zone to filter)`;
  document.getElementById("desire-banner").classList.remove("hidden");
  document.getElementById("lyr-desire").checked = true;
  syncLayerVisibility();
  setStatus(`Showing ${fc.features.length} OD desire lines (${code})`);
}

// ---------------------------------------------------------------------------
// Links Dialog (Parameters, BPR & Congestion Tolls p_a)
// ---------------------------------------------------------------------------

function populateLinksTypeFilter() {
  const sel = document.getElementById("links-filter-type");
  if (!sel || !state.meta?.link_types) return;
  const prev = sel.value || "all";
  sel.innerHTML = `<option value="all">All Link Types</option>` + state.meta.link_types
    .map(lt => `<option value="${lt.link_type_id}">${lt.link_type_id}: ${lt.name || "(unnamed)"}</option>`)
    .join("");
  sel.value = prev;
}

function getFilteredLinks() {
  const feats = state.network?.links?.features || [];
  const mode = document.getElementById("links-filter-mode")?.value || "all";
  const typeFilter = document.getElementById("links-filter-type")?.value || "all";
  const q = (document.getElementById("links-search")?.value || "").trim().toLowerCase();

  return feats.filter(f => {
    const p = f.properties;
    if (mode === "selected" && !state.selectedLinkIndices.has(p.link_index)) return false;
    if (mode === "tolled" && !((Number(p.toll_sek) || 0) > 0)) return false;
    if (typeFilter !== "all" && String(p.link_type_id) !== typeFilter) return false;
    if (q) {
      const hay = `${p.link_id} ${p.link_index} ${p.from_node_id} ${p.to_node_id} ${p.link_type_name || ""} ${p.name || ""}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });
}

function openLinksModal(preferSelected = false) {
  if (!state.network) return;
  populateLinksTypeFilter();
  const modeSel = document.getElementById("links-filter-mode");
  if (modeSel) {
    if (preferSelected && state.selectedLinkIndices.size > 0) {
      modeSel.value = "selected";
    } else if (state.selectedLinkIndices.size > 1) {
      modeSel.value = "selected";
    } else if (modeSel.value === "selected" && state.selectedLinkIndices.size === 0) {
      modeSel.value = "all";
    }
  }
  const votInp = document.getElementById("links-vot");
  if (votInp) votInp.value = state.votSekPerHour;
  const note = document.getElementById("links-vot-note");
  if (note) note.textContent = `10 SEK = +${((60.0 / state.votSekPerHour) * 10.0).toFixed(2)} min`;
  renderLinksTable();
  openModal("modal-links");
}

function renderLinksTable() {
  if (!state.network) return;
  const allFeats = state.network.links.features;
  const rows = getFilteredLinks();
  const tbody = document.getElementById("links-tbody");
  const statsEl = document.getElementById("links-stats");
  const bulkLbl = document.getElementById("links-bulk-label");
  const checkAll = document.getElementById("links-check-all");

  let tolledCount = 0;
  let tolledKm = 0;
  let totalRev = 0;
  for (const f of allFeats) {
    const p = f.properties;
    const toll = Number(p.toll_sek) || 0;
    if (toll > 0) {
      tolledCount++;
      tolledKm += Number(p.length_m || 0) / 1000.0;
      totalRev += toll * Number(p.assigned_vol_prt || 0);
    }
  }

  const selCount = state.selectedLinkIndices.size;
  if (bulkLbl) bulkLbl.textContent = `${selCount} link${selCount === 1 ? "" : "s"} selected`;
  if (statsEl) {
    statsEl.innerHTML = `
      <span>Showing: <strong>${rows.length}</strong> / ${allFeats.length}</span>
      <span>Selected: <strong>${selCount}</strong></span>
      <span>Tolled (p<sub>a</sub> &gt; 0): <strong>${tolledCount}</strong> (${tolledKm.toFixed(2)} km)</span>
      <span>Est. Toll Revenue: <strong>${fmtNum(totalRev, 1)} SEK</strong></span>
      <span>Global VoT: <strong>${state.votSekPerHour} SEK/h</strong></span>
    `;
  }

  if (checkAll) {
    const allVisSel = rows.length > 0 && rows.every(f => state.selectedLinkIndices.has(f.properties.link_index));
    checkAll.checked = allVisSel;
  }

  if (!rows.length) {
    tbody.innerHTML = `<tr><td colspan="17" class="ue-empty-row">No links match the current filter. Use Ctrl+Click or Shift+Drag on the map to select links.</td></tr>`;
    return;
  }

  tbody.innerHTML = rows.map(f => {
    const p = f.properties;
    const lidx = p.link_index;
    const checked = state.selectedLinkIndices.has(lidx);
    const toll = Number(p.toll_sek) || 0;
    const tToll = tollTimeMin(toll);
    const tgen = Number(p.tcur_prt_min) + tToll;
    const rev = toll * Number(p.assigned_vol_prt || 0);
    const rowCls = `${checked ? "is-selected" : ""} ${toll > 0 ? "is-tolled" : ""}`.trim();
    return `<tr data-lidx="${lidx}" class="${rowCls}">
      <td style="text-align:center;"><input type="checkbox" class="link-row-cb" data-lidx="${lidx}" ${checked ? "checked" : ""} /></td>
      <td class="num"><button class="link-loc-btn" data-locate-lidx="${lidx}" title="Locate on map">#${p.link_id}</button></td>
      <td>${p.from_node_id} → ${p.to_node_id}</td>
      <td>${p.link_type_name || p.link_type_id}</td>
      <td class="num"><input class="link-num-in" data-field="length_m" data-lidx="${lidx}" type="number" step="any" min="0.1" value="${Number(p.length_m).toFixed(1)}" /></td>
      <td class="num"><input class="link-num-in" data-field="v0_prt_kmh" data-lidx="${lidx}" type="number" step="any" min="1" value="${Number(p.v0_prt_kmh).toFixed(1)}" /></td>
      <td class="num"><input class="link-num-in" data-field="cap_prt" data-lidx="${lidx}" type="number" step="1" min="1" value="${Math.round(p.cap_prt)}" /></td>
      <td class="num"><input class="link-num-in" data-field="vdf_c" data-lidx="${lidx}" type="number" step="any" min="0.001" value="${Number(p.vdf_c).toFixed(2)}" /></td>
      <td class="num"><input class="link-num-in" data-field="vdf_a" data-lidx="${lidx}" type="number" step="any" min="0" value="${Number(p.vdf_a).toFixed(3)}" /></td>
      <td class="num"><input class="link-num-in" data-field="vdf_b" data-lidx="${lidx}" type="number" step="any" min="0" value="${Number(p.vdf_b).toFixed(2)}" /></td>
      <td class="num"><input class="link-num-in toll-in ${toll > 0 ? "has-toll" : ""}" data-field="toll_sek" data-lidx="${lidx}" type="number" step="any" min="0" value="${toll}" /></td>
      <td class="num" data-cell="toll_min">${tToll > 0 ? "+" + tToll.toFixed(2) : "0.00"}</td>
      <td class="num">${Number(p.assigned_vol_prt).toFixed(1)}</td>
      <td class="num">${Number(p.vc_ratio).toFixed(2)}</td>
      <td class="num" data-cell="tcur">${Number(p.tcur_prt_min).toFixed(2)}</td>
      <td class="num" data-cell="tgen">${tgen.toFixed(2)}</td>
      <td class="num" data-cell="rev">${rev > 0 ? rev.toFixed(1) : "—"}</td>
    </tr>`;
  }).join("");
}

function applyBulkTollAction(mode) {
  if (!state.network) return;
  if (mode === "clear_all") {
    let cleared = 0;
    for (const f of state.network.links.features) {
      if ((Number(f.properties.toll_sek) || 0) > 0) {
        updateLinkSessionField(f.properties.link_index, { toll_sek: 0 }, { syncMap: false });
        cleared++;
      }
    }
    syncMapFromSessionState();
    renderLinksTable();
    toast(cleared > 0 ? `Cleared tolls (p_a = 0) on all ${cleared} tolled links` : "No tolled links to clear");
    return;
  }

  if (state.selectedLinkIndices.size === 0) {
    return toast("Select one or more links first (Ctrl+Click or Shift+Drag on map, or check rows)", true);
  }

  let fixedSek = 0;
  let kmRate = 0;
  if (mode === "fixed") {
    fixedSek = parseFloat(document.getElementById("bulk-toll-sek").value);
    if (!(fixedSek >= 0)) return toast("Enter a valid toll p_a ≥ 0 SEK", true);
  } else if (mode === "km") {
    kmRate = parseFloat(document.getElementById("bulk-toll-km").value);
    if (!(kmRate >= 0)) return toast("Enter a valid kilometer charge ≥ 0 SEK/km", true);
  }

  let count = 0;
  for (const lidx of state.selectedLinkIndices) {
    const feat = getLinkByIndex(lidx);
    if (!feat) continue;
    let newToll = 0;
    if (mode === "fixed") newToll = fixedSek;
    else if (mode === "km") newToll = Number((kmRate * (Number(feat.properties.length_m) / 1000.0)).toFixed(4));
    else if (mode === "zero") newToll = 0;
    updateLinkSessionField(lidx, { toll_sek: newToll }, { syncMap: false });
    count++;
  }
  syncMapFromSessionState();
  renderLinksTable();
  if (mode === "fixed") toast(`Set fixed toll p_a = ${fixedSek} SEK on ${count} selected links`);
  else if (mode === "km") toast(`Set km charge ${kmRate} SEK/km on ${count} selected links`);
  else toast(`Reset toll p_a = 0 SEK on ${count} selected links`);
}

function downloadCsvWithPrompt(csvContent, defaultFilename) {
  const raw = window.prompt("Filename for CSV export:", defaultFilename);
  if (raw === null) return false;
  let name = raw.trim().replace(/[<>:"/\\|?*]+/g, "_");
  if (!name) name = defaultFilename;
  if (!/\.csv$/i.test(name)) name += ".csv";
  const blob = new Blob([csvContent], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
  toast(`Exported "${name}"`);
  return true;
}

function parseCsvLine(line, sep) {
  const out = [];
  let cur = "";
  let inQ = false;
  for (let i = 0; i < line.length; i++) {
    const ch = line[i];
    if (inQ) {
      if (ch === '"' && line[i + 1] === '"') { cur += '"'; i++; }
      else if (ch === '"') inQ = false;
      else cur += ch;
    } else {
      if (ch === '"') inQ = true;
      else if (ch === sep) { out.push(cur); cur = ""; }
      else cur += ch;
    }
  }
  out.push(cur);
  return out;
}

function exportLinksCsv() {
  const rows = getFilteredLinks();
  if (!rows.length) return toast("No links to export", true);
  const mode = document.getElementById("links-filter-mode")?.value || "all";
  const defaultName = mode === "selected" ? "links_selected_tolls.csv" : mode === "tolled" ? "links_tolled.csv" : "links_all_tolls.csv";
  const header = "link_index,link_id,from_node_id,to_node_id,link_type_id,link_type_name,length_m,v0_prt_kmh,cap_prt,vdf_c,vdf_a,vdf_b,toll_sek,toll_time_min,assigned_vol_prt,vc_ratio,t0_prt_min,tcur_prt_min,tgen_prt_min,toll_revenue_sek\n";
  const body = rows.map(f => {
    const p = f.properties;
    const toll = Number(p.toll_sek) || 0;
    const tToll = tollTimeMin(toll);
    const tgen = Number(p.tcur_prt_min) + tToll;
    const rev = toll * Number(p.assigned_vol_prt || 0);
    const ltName = String(p.link_type_name || "").replace(/"/g, '""');
    return `${p.link_index},${p.link_id},${p.from_node_id},${p.to_node_id},${p.link_type_id},"${ltName}",${p.length_m},${p.v0_prt_kmh},${p.cap_prt},${p.vdf_c},${p.vdf_a},${p.vdf_b},${toll},${tToll.toFixed(4)},${p.assigned_vol_prt},${p.vc_ratio},${p.t0_prt_min},${p.tcur_prt_min},${tgen.toFixed(4)},${rev.toFixed(2)}`;
  }).join("\n");
  downloadCsvWithPrompt(header + body + "\n", defaultName);
}

async function importLinksCsvFile(file) {
  if (!file || !state.network) return;
  try {
    const text = (await file.text()).replace(/^\uFEFF/, "");
    const rawLines = text.split(/\r?\n/);
    const headerIndex = rawLines.findIndex(line => line.trim());
    if (headerIndex < 0 || !rawLines.slice(headerIndex + 1).some(line => line.trim())) {
      return toast("CSV file is empty or missing data rows", true);
    }

    const headerLine = rawLines[headerIndex];
    const sep = (headerLine.split(";").length > headerLine.split(",").length) ? ";" : ",";
    const headers = parseCsvLine(headerLine, sep).map(h => h.trim().toLowerCase());
    const idxLinkIndex = headers.indexOf("link_index");
    const idxLinkId = headers.indexOf("link_id");
    const idxFrom = headers.indexOf("from_node_id");
    const idxTo = headers.indexOf("to_node_id");
    const idxToll = headers.indexOf("toll_sek");
    const tripleColumns = [idxLinkId, idxFrom, idxTo];
    const hasTripleColumns = tripleColumns.every(index => index >= 0);

    if (idxLinkIndex < 0 && !hasTripleColumns) {
      return toast('CSV must contain "link_index" (or "link_id", "from_node_id", "to_node_id")', true);
    }

    const byIndex = new Map();
    const byTriple = new Map();
    for (const f of state.network.links.features) {
      const p = f.properties;
      byIndex.set(Number(p.link_index), f);
      byTriple.set(`${p.link_id}_${p.from_node_id}_${p.to_node_id}`, f);
    }

    const parseNum = (s) => {
      if (s == null) return NaN;
      const cleaned = String(s).trim().replace(/\s+/g, "");
      if (!cleaned) return NaN;
      return Number(sep === ";" ? cleaned.replace(",", ".") : cleaned);
    };

    const matched = [];
    const seen = new Set();
    for (let r = headerIndex + 1; r < rawLines.length; r++) {
      if (!rawLines[r].trim()) continue;
      const cols = parseCsvLine(rawLines[r], sep);
      const indexCell = cols[idxLinkIndex]?.trim();
      const tripleCells = hasTripleColumns ? tripleColumns.map(index => cols[index]?.trim()) : [];
      const hasIndex = Boolean(indexCell);
      const hasTriple = tripleCells.some(Boolean);
      const linkIndex = parseNum(indexCell);
      const triple = tripleCells.map(parseNum);
      if (hasIndex && !Number.isSafeInteger(linkIndex)) {
        return toast(`CSV row ${r + 1}: link_index must be an integer`, true);
      }
      if (hasTriple && !triple.every(Number.isSafeInteger)) {
        return toast(`CSV row ${r + 1}: link_id, from_node_id and to_node_id must all be integers`, true);
      }

      const indexMatch = hasIndex ? byIndex.get(linkIndex) : undefined;
      const tripleMatch = hasTriple ? byTriple.get(triple.join("_")) : undefined;
      if (hasIndex && hasTriple && indexMatch !== tripleMatch) {
        return toast(`CSV row ${r + 1}: link_index conflicts with link_id, from_node_id and to_node_id`, true);
      }

      const feat = indexMatch || tripleMatch;
      if (!feat) continue;
      const lidx = feat.properties.link_index;
      if (seen.has(lidx)) continue;
      seen.add(lidx);
      const tollVal = idxToll >= 0 ? parseNum(cols[idxToll]) : NaN;
      matched.push({ feat, toll: Number.isFinite(tollVal) && tollVal >= 0 ? tollVal : null });
    }

    if (!matched.length) {
      return toast(`No matching network links found in "${file.name}"`, true);
    }

    const hasTollsInFile = matched.some(m => m.toll !== null);
    if (hasTollsInFile) {
      const otherTolled = state.network.links.features.filter(
        f => (Number(f.properties.toll_sek) || 0) > 0 && !seen.has(f.properties.link_index)
      );
      if (otherTolled.length > 0) {
        const clearOthers = confirm(
          `There are currently ${otherTolled.length} tolled link(s) outside "${file.name}".\n\n` +
          `• Click OK to CLEAR those other tolls and use only tolls from "${file.name}".\n` +
          `• Click Cancel to KEEP existing tolls on other links and merge the imported file.`
        );
        if (clearOthers) {
          for (const f of otherTolled) {
            updateLinkSessionField(f.properties.link_index, { toll_sek: 0 }, { syncMap: false });
          }
        }
      }
    }

    state.selectedLinkIndices.clear();
    let tolledCount = 0;
    for (const m of matched) {
      const lidx = m.feat.properties.link_index;
      state.selectedLinkIndices.add(lidx);
      if (m.toll !== null) {
        updateLinkSessionField(lidx, { toll_sek: m.toll }, { syncMap: false });
        if (m.toll > 0) tolledCount++;
      }
    }

    const modeSel = document.getElementById("links-filter-mode");
    if (modeSel) modeSel.value = "selected";
    syncMapFromSessionState();
    syncSelectedMapHighlight();
    renderLinksTable();
    toast(
      `Imported ${matched.length} link${matched.length === 1 ? "" : "s"} from "${file.name}"` +
      (hasTollsInFile ? ` (${tolledCount} tolled) — run User Equilibrium to recompute flows` : " (selection restored)")
    );
  } catch (err) {
    toast(`CSV import failed: ${err.message || err}`, true);
  }
}

// ---------------------------------------------------------------------------
// Matrices Dialog
// ---------------------------------------------------------------------------

function storeSessionMatricesFromPayload(sm, metaLabel = "") {
  if (!sm || !Array.isArray(sm.zone_ids)) return;
  const zids = sm.zone_ids;
  const suffix = metaLabel ? ` (${metaLabel})` : "";
  if (sm.adjusted_demand) {
    state.sessionMatrices.SESSION_ADJ_DEMAND = {
      code: "SESSION_ADJ_DEMAND",
      name: `Adjusted Car Demand — Elastic${suffix}`,
      description: `In-browser elastic equilibrium car demand T_ij computed via Logit Eq. (1)${suffix}`,
      zone_ids: zids,
      values: sm.adjusted_demand
    };
  }
  if (sm.tgen_skim) {
    state.sessionMatrices.SESSION_SKIM_TGEN = {
      code: "SESSION_SKIM_TGEN",
      name: `Car Generalized Time Skim (tGen, min)${suffix}`,
      description: `Shortest-path OD car generalized travel time (tCur + (60/VoT)·p_a + turns + connectors) in minutes`,
      zone_ids: zids,
      values: sm.tgen_skim
    };
  }
  if (sm.tcur_skim) {
    state.sessionMatrices.SESSION_SKIM_TCUR = {
      code: "SESSION_SKIM_TCUR",
      name: `Car Physical Time Skim (tCur, min)${suffix}`,
      description: `Shortest-path OD physical car travel time (BPR tCur + turns + connectors, excluding toll time) in minutes`,
      zone_ids: zids,
      values: sm.tcur_skim
    };
  }
  if (sm.t0_skim) {
    state.sessionMatrices.SESSION_SKIM_T0 = {
      code: "SESSION_SKIM_T0",
      name: `Car Free-Flow Time Skim (t0, min)${suffix}`,
      description: `Shortest-path OD free-flow car travel time (t0 + turns + connectors) in minutes`,
      zone_ids: zids,
      values: sm.t0_skim
    };
  }
  if (sm.alt_time_skim) {
    state.sessionMatrices.SESSION_SKIM_ALT = {
      code: "SESSION_SKIM_ALT",
      name: `Alt Mode Time Skim (c_alt, min)`,
      description: `Fixed multimodal comparison travel time c_alt = ${state.meta?.alt_mode_description || "min(Bike, PuT)"} in minutes`,
      zone_ids: zids,
      values: sm.alt_time_skim
    };
  }
  populateMatrixSelect();
}

function populateMatrixSelect() {
  const sel = document.getElementById("matrix-select");
  const prev = sel.value;
  const sessList = Object.values(state.sessionMatrices);
  let html = "";
  if (sessList.length) {
    html += `<optgroup label="Session Computed (Skims &amp; Elastic)">` +
      sessList.map(m => `<option value="${m.code}">${m.name}</option>`).join("") +
      `</optgroup>`;
  }
  html += `<optgroup label="Model Matrices (CSV)">` +
    state.meta.matrices
      .map(m => `<option value="${m.code}">${m.matrix_id}. ${m.code} — ${m.name}</option>`)
      .join("") +
    `</optgroup>`;
  sel.innerHTML = html;
  if (prev && (state.sessionMatrices[prev] || state.meta.matrices.some(m => m.code === prev))) {
    sel.value = prev;
  }

  const ueSel = document.getElementById("ue-matrix");
  if (ueSel) {
    const prevUe = ueSel.value;
    if (state.meta?.has_timeperiods) {
      const byCode = new Map(state.meta.matrices.map(m => [m.code, m]));
      const tpOptions = [
        {
          code: "TotBil_FM",
          label: `${byCode.get("TotBil_FM")?.matrix_id || 301}. TotBil_FM — Morning Peak (FM maxtimme)`
        },
        {
          code: "TotBil_EM",
          label: `${byCode.get("TotBil_EM")?.matrix_id || 401}. TotBil_EM — Afternoon Peak (EM maxtimme)`
        },
        {
          code: "TotBil_LT",
          label: `${byCode.get("TotBil_LT")?.matrix_id || 501}. TotBil_LT — Off-Peak (LT lågtrafik)`
        },
        {
          code: "DAILY_COMPOSITE",
          label: "Daily Composite — 1.85·FM + 2.95·EM + 8.40·LT"
        }
      ];
      if (byCode.has("OD_3111_1214")) {
        const mOd = byCode.get("OD_3111_1214");
        tpOptions.push({
          code: "OD_3111_1214",
          label: `${mOd.matrix_id}. OD_3111_1214 — Elementhusen (3111) → Sandbyhov (1214) [1000 veh/h]`
        });
      }
      ueSel.innerHTML = tpOptions
        .map(o => `<option value="${o.code}">${o.label}</option>`)
        .join("");
      if (prevUe && tpOptions.some(o => o.code === prevUe)) {
        ueSel.value = prevUe;
      } else {
        ueSel.value = "TotBil_FM";
        syncUeDefaultCFactor();
      }
    } else {
      ueSel.innerHTML = state.meta.matrices
        .map(m => `<option value="${m.code}">${m.matrix_id}. ${m.code} — ${m.name}</option>`)
        .join("");
      if (prevUe && state.meta.matrices.some(m => m.code === prevUe)) {
        ueSel.value = prevUe;
      } else {
        const def =
          state.meta.matrices.find(m => m.code === "TotBil" || String(m.matrix_id) === "201") ||
          state.meta.matrices.find(m => m.code === "AdjD") ||
          state.meta.matrices.find(m => m.code === "C") ||
          state.meta.matrices[0];
        if (def) ueSel.value = def.code;
        syncUeDefaultCFactor();
      }
    }
  }
}

async function queryMatrix() {
  const code = document.getElementById("matrix-select").value;
  const orig = document.getElementById("matrix-origin-filter").value;
  const dest = document.getElementById("matrix-dest-filter").value;
  const nz = document.getElementById("matrix-nonzero").checked;

  // Handle in-browser session matrices (computed skims & elastic demand)
  const sessMat = state.sessionMatrices[code];
  if (sessMat) {
    const zids = sessMat.zone_ids;
    const vals = sessMat.values;
    const zNames = new Map((state.network?.zones?.features || []).map(f => [f.properties.zone_id, f.properties.name || ""]));
    const origNum = orig ? Number(orig) : null;
    const destNum = dest ? Number(dest) : null;
    let totalSum = 0, diagSum = 0, nzCells = 0, maxVal = 0, totalMatching = 0;
    const entries = [];
    for (let i = 0; i < zids.length; i++) {
      const oz = zids[i];
      const row = vals[i];
      for (let j = 0; j < zids.length; j++) {
        const v = row[j];
        if (v == null || !Number.isFinite(v)) continue;
        totalSum += v;
        if (i === j) diagSum += v;
        if (v !== 0) nzCells++;
        if (v > maxVal) maxVal = v;
        if (origNum !== null && oz !== origNum) continue;
        const dz = zids[j];
        if (destNum !== null && dz !== destNum) continue;
        if (nz && v === 0) continue;
        totalMatching++;
        if (entries.length < 300) {
          entries.push({
            origin_zone_id: oz,
            origin_name: zNames.get(oz) || "",
            destination_zone_id: dz,
            destination_name: zNames.get(dz) || "",
            value: v
          });
        }
      }
    }
    document.getElementById("matrix-subtitle").textContent = sessMat.description;
    document.getElementById("matrix-stats").innerHTML = `
      <span>Sum: <strong>${totalSum.toLocaleString(undefined, { maximumFractionDigits: 2 })}</strong></span>
      <span>Diagonal: <strong>${diagSum.toFixed(2)}</strong></span>
      <span>Non-zero: <strong>${nzCells}</strong></span>
      <span>Max: <strong>${maxVal.toFixed(3)}</strong></span>
      <span>Showing <strong>${entries.length}</strong> / ${totalMatching}</span>
    `;
    const tbody = document.getElementById("matrix-tbody");
    tbody.innerHTML = entries.map(e => `
      <tr>
        <td>${e.origin_zone_id}</td>
        <td>${e.origin_name || "—"}</td>
        <td>${e.destination_zone_id}</td>
        <td>${e.destination_name || "—"}</td>
        <td class="num">${Number(e.value).toFixed(3)}</td>
        <td><span class="badge muted">Session</span></td>
      </tr>
    `).join("");
    return;
  }

  const qs = new URLSearchParams({ nonzero: nz ? "1" : "0", limit: "300" });
  if (orig) qs.set("origin", orig);
  if (dest) qs.set("dest", dest);

  const res = await fetch(`api/matrices/${encodeURIComponent(code)}?${qs.toString()}`);
  const data = await res.json();
  const m = data.meta;
  document.getElementById("matrix-subtitle").textContent = m.description;
  document.getElementById("matrix-stats").innerHTML = `
    <span>Sum: <strong>${Number(m.total_sum).toLocaleString(undefined, { maximumFractionDigits: 2 })}</strong></span>
    <span>Diagonal: <strong>${Number(m.diag_sum).toFixed(2)}</strong></span>
    <span>Non-zero: <strong>${m.nonzero_cells}</strong></span>
    <span>Max: <strong>${Number(m.max_value).toFixed(3)}</strong></span>
    <span>Showing <strong>${data.entries.length}</strong> / ${data.total_matching}</span>
  `;

  const ovCells = state.overrides.matrix_cells[code] || [];
  const ovLookup = new Map(ovCells.map(c => [`${c.origin_zone_id}_${c.destination_zone_id}`, c.value]));

  const tbody = document.getElementById("matrix-tbody");
  tbody.innerHTML = data.entries.map(e => {
    const key = `${e.origin_zone_id}_${e.destination_zone_id}`;
    const displayVal = ovLookup.has(key) ? ovLookup.get(key) : e.value;
    return `
    <tr>
      <td>${e.origin_zone_id}</td>
      <td>${e.origin_name || "—"}</td>
      <td>${e.destination_zone_id}</td>
      <td>${e.destination_name || "—"}</td>
      <td class="num"><input class="cell-input" type="number" step="any" value="${displayVal}" data-oz="${e.origin_zone_id}" data-dz="${e.destination_zone_id}" /></td>
      <td><button class="btn-xs btn-save-cell" data-oz="${e.origin_zone_id}" data-dz="${e.destination_zone_id}">Apply</button></td>
    </tr>
  `;
  }).join("");

  tbody.querySelectorAll(".btn-save-cell").forEach(btn => {
    btn.addEventListener("click", () => {
      const oz = Number(btn.dataset.oz);
      const dz = Number(btn.dataset.dz);
      const inp = tbody.querySelector(`input[data-oz="${oz}"][data-dz="${dz}"]`);
      const val = parseFloat(inp.value);
      if (!Number.isFinite(val)) return toast("Invalid matrix value", true);
      const list = state.overrides.matrix_cells[code] || [];
      const idx = list.findIndex(c => c.origin_zone_id === oz && c.destination_zone_id === dz);
      if (idx >= 0) list[idx].value = val;
      else list.push({ origin_zone_id: oz, destination_zone_id: dz, value: val });
      state.overrides.matrix_cells[code] = list;
      state.editedSinceApply = true;
      markSessionDirty(true);
      toast(`Updated ${code}[${oz} → ${dz}] = ${val} in browser session`);
    });
  });
}

async function exportCurrentMatrixCsv() {
  const code = document.getElementById("matrix-select").value;
  if (!code) return;
  const orig = document.getElementById("matrix-origin-filter").value;
  const dest = document.getElementById("matrix-dest-filter").value;
  const nz = document.getElementById("matrix-nonzero").checked;
  const sessMat = state.sessionMatrices[code];
  if (sessMat) {
    const zids = sessMat.zone_ids;
    const vals = sessMat.values;
    const origNum = orig ? Number(orig) : null;
    const destNum = dest ? Number(dest) : null;
    const lines = ["origin_zone_id,destination_zone_id,value"];
    for (let i = 0; i < zids.length; i++) {
      if (origNum !== null && zids[i] !== origNum) continue;
      for (let j = 0; j < zids.length; j++) {
        if (destNum !== null && zids[j] !== destNum) continue;
        const v = vals[i][j];
        if (v == null || !Number.isFinite(v)) continue;
        if (nz && v === 0) continue;
        lines.push(`${zids[i]},${zids[j]},${v}`);
      }
    }
    downloadCsvWithPrompt(lines.join("\n") + "\n", `${code.toLowerCase()}.csv`);
    return;
  }
  const qs = new URLSearchParams({ nonzero: nz ? "1" : "0" });
  if (orig) qs.set("origin", orig);
  if (dest) qs.set("dest", dest);
  try {
    const res = await fetch(`api/matrices/${encodeURIComponent(code)}/export?${qs.toString()}`);
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    downloadCsvWithPrompt(await res.text(), `matrix_${code}.csv`);
  } catch (err) {
    toast(`Matrix export failed: ${err.message || err}`, true);
  }
}

// ---------------------------------------------------------------------------
// Wardrop User Equilibrium Dialog (Frank-Wolfe + Armijo Backtracking)
// ---------------------------------------------------------------------------

const ueState = {
  running: false,
  hasResult: false,
  applied: true,
  lastResult: null,
  abortCtrl: null,
  elasticMode: false,
  rows: [],
  chartRows: [],
  elasticRows: [],
  elasticChartRows: [],
  initInfo: null
};

function setUeChartLayout(isElastic) {
  const grid = document.getElementById("ue-charts-grid");
  const leftTitle = document.getElementById("ue-chart-left-title");
  const elasticPanel = document.getElementById("ue-chart-elastic-panel");
  const leftSvg = document.getElementById("ue-svg");
  if (grid) grid.classList.toggle("dual", isElastic);
  if (leftTitle) leftTitle.classList.toggle("hidden", !isElastic);
  if (elasticPanel) elasticPanel.classList.toggle("hidden", !isElastic);
  if (leftSvg) leftSvg.setAttribute("viewBox", isElastic ? "0 0 440 135" : "0 0 840 135");
}

function syncUeElasticControls() {
  const cb = document.getElementById("ue-elastic");
  const th = document.getElementById("ue-theta");
  const mo = document.getElementById("ue-max-outer");
  const enabled = Boolean(cb && cb.checked);
  if (th) th.disabled = ueState.running || !enabled;
  if (mo) mo.disabled = ueState.running || !enabled;
  const altLbl = document.getElementById("ue-alt-label");
  if (altLbl && state.meta?.alt_mode_description) {
    altLbl.textContent = state.meta.has_multimodal_alt ? "min(Bike, PuT)" : state.meta.alt_mode_description;
  }
  if (!ueState.running) {
    setUeChartLayout(enabled);
    drawUeChart(ueState.chartRows);
    if (enabled) drawElasticDemandChart(ueState.elasticChartRows);
  }
}

function drawElasticDemandChart(rows, periodLabel = null) {
  const svg = document.getElementById("ue-svg-elastic");
  if (!svg) return;
  const W = 440, H = 135, padL = 60, padR = 12, padT = 16, padB = 22;
  if (!rows.length) {
    svg.innerHTML = `
      <line x1="${padL}" y1="${H - padB}" x2="${W - padR}" y2="${H - padB}" stroke="#cbd5e1" />
      <line x1="${padL}" y1="${padT}" x2="${padL}" y2="${H - padB}" stroke="#cbd5e1" />
      <text x="${(padL + W - padR) / 2}" y="${H / 2}" fill="#94a3b8" font-size="10.5" text-anchor="middle">Outer Total Car Demand (Logit Eq. 1)</text>
    `;
    return;
  }
  const maxIter = Math.max(rows[rows.length - 1].outer_iter, 2);
  let yMin = Infinity, yMax = -Infinity;
  const baseDem = Number(rows[0].base_demand);
  if (Number.isFinite(baseDem)) {
    yMin = Math.min(yMin, baseDem);
    yMax = Math.max(yMax, baseDem);
  }
  for (const r of rows) {
    for (const v of [r.total_demand, r.target_demand]) {
      if (Number.isFinite(v)) {
        if (v < yMin) yMin = v;
        if (v > yMax) yMax = v;
      }
    }
  }
  const span = Math.max(yMax - yMin, Math.abs(yMax) * 0.02, 1.0);
  yMin = Math.max(0, yMin - span * 0.14);
  yMax += span * 0.14;

  const sx = k => padL + ((k - 1) / Math.max(maxIter - 1, 1)) * (W - padL - padR);
  const sy = v => H - padB - ((v - yMin) / (yMax - yMin)) * (H - padT - padB);

  const curPath = rows.map((r, i) => `${i === 0 ? "M" : "L"}${sx(r.outer_iter).toFixed(1)},${sy(r.total_demand).toFixed(1)}`).join(" ");
  const tgtPath = rows.map((r, i) => `${i === 0 ? "M" : "L"}${sx(r.outer_iter).toFixed(1)},${sy(r.target_demand).toFixed(1)}`).join(" ");
  const last = rows[rows.length - 1];
  const baseYNum = sy(baseDem);
  const baseY = baseYNum.toFixed(1);
  const endXNum = sx(last.outer_iter);
  const endYNum = sy(last.target_demand);
  const endLblY = (endYNum > padT + 28) ? (endYNum - 7) : (endYNum + 13);
  const showYMax = !Number.isFinite(baseDem) || Math.abs(baseYNum - padT) > 13;
  const showYMin = !Number.isFinite(baseDem) || Math.abs((H - padB) - baseYNum) > 13;
  const baseTickLbl = Number.isFinite(baseDem)
    ? `<line x1="${padL - 3}" y1="${baseY}" x2="${padL}" y2="${baseY}" stroke="#475569" />
       <text x="${padL - 5}" y="${(baseYNum + 3).toFixed(1)}" fill="#334155" font-size="9.5" font-weight="700" text-anchor="end">${fmtNum(baseDem, 0)}</text>`
    : "";
  const endValLbl = Number.isFinite(last.target_demand)
    ? `<text x="${(endXNum - 6).toFixed(1)}" y="${endLblY.toFixed(1)}" fill="#b45309" font-size="10" font-weight="700" text-anchor="end" paint-order="stroke" stroke="#ffffff" stroke-width="3">${fmtNum(last.target_demand, 0)}</text>`
    : "";
  const pTag = periodLabel ? `<text x="${padL + 4}" y="${padT + 3}" fill="#14532D" font-size="9.5" font-weight="700">${periodLabel}</text>` : "";

  svg.innerHTML = `
    <line x1="${padL}" y1="${H - padB}" x2="${W - padR}" y2="${H - padB}" stroke="#94a3b8" />
    <line x1="${padL}" y1="${padT}" x2="${padL}" y2="${H - padB}" stroke="#94a3b8" />
    <line x1="${padL}" y1="${baseY}" x2="${W - padR}" y2="${baseY}" stroke="#94a3b8" stroke-dasharray="4,3" />
    <path d="${curPath}" fill="none" stroke="#006BB6" stroke-width="2" />
    <path d="${tgtPath}" fill="none" stroke="#d97706" stroke-width="1.8" stroke-dasharray="5,3" />
    <circle cx="${endXNum.toFixed(1)}" cy="${sy(last.total_demand).toFixed(1)}" r="3.2" fill="#006BB6" />
    <circle cx="${endXNum.toFixed(1)}" cy="${endYNum.toFixed(1)}" r="3.2" fill="#d97706" />
    ${pTag}
    ${showYMax ? `<text x="${padL - 5}" y="${padT + 4}" fill="#64748b" font-size="9" text-anchor="end">${fmtNum(yMax, 0)}</text>` : ""}
    ${showYMin ? `<text x="${padL - 5}" y="${H - padB + 3}" fill="#64748b" font-size="9" text-anchor="end">${fmtNum(yMin, 0)}</text>` : ""}
    ${baseTickLbl}
    ${endValLbl}
    <text x="${padL}" y="${H - 6}" fill="#475569" font-size="9.5">Outer 1</text>
    <text x="${W - padR}" y="${H - 6}" fill="#475569" font-size="9.5" text-anchor="end">Outer ${last.outer_iter}</text>
    <rect x="${W - 294}" y="${padT - 2}" width="10" height="3" fill="#006BB6" />
    <text x="${W - 280}" y="${padT + 3}" fill="#003A70" font-size="9.5" font-weight="600">UE Input T(m)</text>
    <line x1="${W - 198}" y1="${padT}" x2="${W - 186}" y2="${padT}" stroke="#d97706" stroke-width="2" stroke-dasharray="3,2" />
    <text x="${W - 182}" y="${padT + 3}" fill="#b45309" font-size="9.5" font-weight="600">Logit Output T̂(m)</text>
    <line x1="${W - 84}" y1="${padT}" x2="${W - 72}" y2="${padT}" stroke="#94a3b8" stroke-width="1.5" stroke-dasharray="3,2" />
    <text x="${W - 68}" y="${padT + 3}" fill="#64748b" font-size="9.5">Base T⁰</text>
  `;
}

function syncUeDefaultCFactor() {
  syncUeTruckControl();
}

function syncUeTruckControl() {
  const sel = document.getElementById("ue-matrix");
  const wrap = document.getElementById("ue-trucks-wrap");
  const cb = document.getElementById("ue-include-trucks");
  const lbl = document.getElementById("ue-truck-label");
  const pcu = document.getElementById("ue-truck-pcu");
  if (!sel || !wrap || !cb || !pcu) return;
  const paired = state.meta?.truck_matrix_map?.[sel.value] || null;
  wrap.classList.toggle("hidden", !paired);
  if (paired) {
    if (lbl) lbl.textContent = `Pre-assign ${paired}`;
    pcu.disabled = ueState.running || !cb.checked;
  } else {
    pcu.disabled = true;
  }
}

function openUeModal() {
  const ueSel = document.getElementById("ue-matrix");
  if (ueSel && !ueSel.options.length && state.meta?.matrices) {
    populateMatrixSelect();
  }
  const ueVot = document.getElementById("ue-vot");
  if (ueVot) ueVot.value = state.votSekPerHour;
  updateTollCounters();
  const hasTurns = Boolean(state.meta?.has_turns);
  const turnsWrap = document.getElementById("ue-turns-wrap");
  const turnsCb = document.getElementById("ue-use-turns");
  if (turnsWrap) turnsWrap.classList.toggle("hidden", !hasTurns);
  if (turnsCb && !hasTurns) turnsCb.checked = false;
  syncUeTruckControl();
  syncUeElasticControls();
  if (!ueState.chartRows.length && !ueState.elasticChartRows.length) {
    if (document.getElementById("ue-elastic")?.checked) drawElasticDemandChart([]);
    else drawUeChart([]);
  }
  openModal("modal-ue");
}

function closeUeModal() {
  if (ueState.running && ueState.abortCtrl) {
    ueState.abortCtrl.abort();
  }
  closeModal("modal-ue");
}

function fmtNum(v, decimals = 2) {
  if (v == null || !Number.isFinite(v)) return "—";
  return Number(v).toLocaleString(undefined, {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals
  });
}

function fmtRelErr(r) {
  if (r == null || !Number.isFinite(r)) return "—";
  return `${r.toExponential(3)} (${(r * 100).toFixed(4)}%)`;
}

function fmtAlpha(a) {
  if (a == null || !Number.isFinite(a)) return "—";
  if (a === 0) return "0";
  if (a >= 0.0001) return Number(a.toFixed(6)).toString();
  return a.toExponential(2);
}

function drawUeChart(rows, periodLabel = null) {
  const svg = document.getElementById("ue-svg");
  if (!svg) return;
  const isDual = Boolean(document.getElementById("ue-charts-grid")?.classList.contains("dual"));
  const W = isDual ? 440 : 840;
  const H = 135;
  const padL = isDual ? 66 : 78;
  const padR = isDual ? 12 : 16;
  const padT = 16;
  const padB = isDual ? 22 : 24;
  if (!rows.length) {
    svg.innerHTML = `
      <line x1="${padL}" y1="${H - padB}" x2="${W - padR}" y2="${H - padB}" stroke="#cbd5e1" />
      <line x1="${padL}" y1="${padT}" x2="${padL}" y2="${H - padB}" stroke="#cbd5e1" />
      <text x="${(padL + W - padR) / 2}" y="${H / 2}" fill="#94a3b8" font-size="${isDual ? 10.5 : 11.5}" text-anchor="middle">${isDual ? "Inner Frank–Wolfe UB & LB convergence" : "Upper Bound (UB) & Lower Bound (LB) convergence plot will appear here during execution"}</text>
    `;
    return;
  }

  const maxIter = Math.max(rows[rows.length - 1].iter, 2);
  let yMin = Infinity, yMax = -Infinity;
  for (const r of rows) {
    if (Number.isFinite(r.ub)) {
      if (r.ub < yMin) yMin = r.ub;
      if (r.ub > yMax) yMax = r.ub;
    }
    if (Number.isFinite(r.lb)) {
      if (r.lb < yMin) yMin = r.lb;
      if (r.lb > yMax) yMax = r.lb;
    }
  }
  if (!Number.isFinite(yMin) || !Number.isFinite(yMax)) return;
  const span = Math.max(yMax - yMin, Math.abs(yMax) * 1e-4, 1e-6);
  yMin -= span * 0.06;
  yMax += span * 0.06;

  const sx = k => padL + ((k - 1) / Math.max(maxIter - 1, 1)) * (W - padL - padR);
  const sy = v => H - padB - ((v - yMin) / (yMax - yMin)) * (H - padT - padB);

  const ubPath = rows.map((r, i) => `${i === 0 ? "M" : "L"}${sx(r.iter).toFixed(1)},${sy(r.ub).toFixed(1)}`).join(" ");
  const lbPath = rows.map((r, i) => `${i === 0 ? "M" : "L"}${sx(r.iter).toFixed(1)},${sy(r.lb).toFixed(1)}`).join(" ");
  const last = rows[rows.length - 1];
  const fs = isDual ? 9.5 : 10;
  const pTag = periodLabel ? `<text x="${padL + 5}" y="${padT + 3}" fill="#003A70" font-size="${fs}" font-weight="700">${periodLabel}</text>` : "";
  const legendHtml = isDual
    ? `<rect x="${W - 144}" y="${padT - 2}" width="10" height="3" fill="#006BB6" />
       <text x="${W - 130}" y="${padT + 3}" fill="#003A70" font-size="9.5" font-weight="600">UB</text>
       <line x1="${W - 102}" y1="${padT}" x2="${W - 92}" y2="${padT}" stroke="#16a34a" stroke-width="2" stroke-dasharray="3,2" />
       <text x="${W - 88}" y="${padT + 3}" fill="#15803d" font-size="9.5" font-weight="600">LB</text>`
    : `<rect x="${W - 215}" y="${padT - 2}" width="12" height="3" fill="#006BB6" />
       <text x="${W - 198}" y="${padT + 3}" fill="#003A70" font-size="10.5" font-weight="600">Upper Bound (UB)</text>
       <line x1="${W - 102}" y1="${padT}" x2="${W - 90}" y2="${padT}" stroke="#16a34a" stroke-width="2" stroke-dasharray="4,2" />
       <text x="${W - 85}" y="${padT + 3}" fill="#15803d" font-size="10.5" font-weight="600">Lower Bound</text>`;

  svg.innerHTML = `
    <line x1="${padL}" y1="${H - padB}" x2="${W - padR}" y2="${H - padB}" stroke="#94a3b8" />
    <line x1="${padL}" y1="${padT}" x2="${padL}" y2="${H - padB}" stroke="#94a3b8" />
    <line x1="${padL}" y1="${padT}" x2="${W - padR}" y2="${padT}" stroke="#e2e8f0" stroke-dasharray="3,3" />
    <path d="${ubPath}" fill="none" stroke="#006BB6" stroke-width="2" />
    <path d="${lbPath}" fill="none" stroke="#16a34a" stroke-width="1.8" stroke-dasharray="5,3" />
    <circle cx="${sx(last.iter).toFixed(1)}" cy="${sy(last.ub).toFixed(1)}" r="3" fill="#006BB6" />
    <circle cx="${sx(last.iter).toFixed(1)}" cy="${sy(last.lb).toFixed(1)}" r="3" fill="#16a34a" />
    ${pTag}
    <text x="${padL - 5}" y="${padT + 4}" fill="#475569" font-size="${fs}" text-anchor="end">${fmtNum(yMax, 0)}</text>
    <text x="${padL - 5}" y="${H - padB + 3}" fill="#475569" font-size="${fs}" text-anchor="end">${fmtNum(yMin, 0)}</text>
    <text x="${padL}" y="${H - 6}" fill="#475569" font-size="${fs}">Iter 1</text>
    <text x="${W - padR}" y="${H - 6}" fill="#475569" font-size="${fs}" text-anchor="end">Iter ${last.iter}</text>
    ${legendHtml}
  `;
}

function setUeControlsRunning(running) {
  ueState.running = running;
  document.getElementById("btn-ue-run").disabled = running;
  document.getElementById("btn-ue-stop").disabled = !running;
  document.getElementById("btn-ue-apply").disabled = running || !ueState.hasResult;
  document.getElementById("btn-ue-export").disabled = (ueState.rows.length === 0 && ueState.elasticRows.length === 0);
  ["ue-matrix", "ue-vot", "ue-max-iter", "ue-rel-tol", "ue-sigma", "ue-beta", "ue-use-turns", "ue-include-trucks", "ue-truck-pcu", "ue-elastic", "ue-theta", "ue-max-outer"].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.disabled = running;
  });
  if (!running) {
    syncUeTruckControl();
    syncUeElasticControls();
  }
}

async function runUserEquilibrium() {
  if (ueState.running) return;
  const matrixCode = document.getElementById("ue-matrix").value;
  const cFactor = Number(state.meta?.base_c_factor || 1.0);
  const votSekPerH = parseFloat(document.getElementById("ue-vot")?.value || String(state.votSekPerHour));
  const maxIter = parseInt(document.getElementById("ue-max-iter").value, 10);
  const relTol = parseFloat(document.getElementById("ue-rel-tol").value);
  const sigma = parseFloat(document.getElementById("ue-sigma").value);
  const beta = parseFloat(document.getElementById("ue-beta").value);
  const useTurns = Boolean(state.meta?.has_turns && document.getElementById("ue-use-turns")?.checked);
  const pairedTruck = state.meta?.truck_matrix_map?.[matrixCode] || null;
  const includeTrucks = Boolean(pairedTruck && document.getElementById("ue-include-trucks")?.checked);
  const truckPcu = parseFloat(document.getElementById("ue-truck-pcu")?.value || "1.0");
  const elasticDemand = Boolean(document.getElementById("ue-elastic")?.checked);
  const theta = parseFloat(document.getElementById("ue-theta")?.value || "0.05");
  const maxOuterIter = parseInt(document.getElementById("ue-max-outer")?.value || "15", 10);

  if (!matrixCode || !(cFactor > 0) || !(votSekPerH > 0) || !(maxIter >= 1) || !(relTol > 0) || !(sigma > 0 && sigma < 1) || !(beta > 0 && beta < 1) || (includeTrucks && !(truckPcu > 0)) || (elasticDemand && (!(theta > 0) || !(maxOuterIter >= 1)))) {
    return toast("Please check UE parameters (VoT > 0, θ > 0, PCU > 0, max_iter ≥ 1, tol > 0, 0 < σ,β < 1)", true);
  }
  syncGlobalVoT(votSekPerH, "ue-vot");

  ueState.elasticMode = elasticDemand;
  ueState.rows = [];
  ueState.chartRows = [];
  ueState.elasticRows = [];
  ueState.elasticChartRows = [];
  ueState.initInfo = null;
  ueState.hasResult = false;
  ueState.lastResult = null;
  ueState.abortCtrl = new AbortController();

  const tbody = document.getElementById("ue-log-tbody");
  const scrollBox = document.getElementById("ue-log-scroll");
  tbody.innerHTML = "";
  setUeChartLayout(elasticDemand);
  drawUeChart([]);
  if (elasticDemand) drawElasticDemandChart([]);

  document.getElementById("ue-state-badge").textContent = elasticDemand ? "Preparing untolled baseline…" : "Initializing…";
  document.getElementById("ue-stat-iter").textContent = "0 / " + (elasticDemand ? maxOuterIter : maxIter);
  document.getElementById("ue-stat-rel").textContent = "—";
  document.getElementById("ue-stat-trips").textContent = "—";
  document.getElementById("ue-stat-time").textContent = "0.00 s";
  setUeControlsRunning(true);

  try {
    const res = await fetch("api/ue/run", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      signal: ueState.abortCtrl.signal,
      body: JSON.stringify({
        matrix_code: matrixCode,
        c_factor: cFactor,
        vot_sek_per_h: votSekPerH,
        max_iter: maxIter,
        rel_tol: relTol,
        armijo_sigma: sigma,
        armijo_beta: beta,
        use_turns: useTurns,
        include_trucks: includeTrucks,
        truck_pcu: truckPcu,
        elastic_demand: elasticDemand,
        theta: theta,
        max_outer_iter: maxOuterIter,
        overrides: state.overrides
      })
    });

    if (!res.ok) {
      let msg = "Failed to start User Equilibrium";
      try { msg = (await res.json()).error || msg; } catch (_) {}
      document.getElementById("ue-state-badge").textContent = "Error";
      toast(msg, true);
      setUeControlsRunning(false);
      return;
    }

    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";

    const handleEvent = (ev) => {
      const pPrefix = ev.period_key ? `[${ev.period_key}] ` : "";
      if (ev.type === "period_start") {
        ueState.chartRows = [];
        ueState.elasticChartRows = [];
        drawUeChart([]);
        if (elasticDemand) drawElasticDemandChart([]);
        document.getElementById("ue-state-badge").textContent =
          `Period ${ev.period_index}/${ev.period_total}: ${ev.period_label}…`;
        const tr = document.createElement("tr");
        tr.className = "ue-stage-row";
        tr.innerHTML = `<td colspan="6">
          <strong>Period ${ev.period_index}/${ev.period_total} — ${ev.period_label} (${ev.matrix_code}, daily weight ${ev.weight}×)</strong>
        </td>`;
        tbody.appendChild(tr);
        scrollBox.scrollTop = scrollBox.scrollHeight;
      } else if (ev.type === "elastic_baseline_start") {
        document.getElementById("ue-state-badge").textContent =
          `${pPrefix}Preparing fixed untolled baseline & multimodal c_alt…`;
      } else if (ev.type === "elastic_baseline_iter") {
        document.getElementById("ue-state-badge").textContent =
          `${pPrefix}Computing untolled baseline skim (FW iter ${ev.iter})…`;
        document.getElementById("ue-stat-iter").textContent = `Base FW ${ev.iter}`;
        document.getElementById("ue-stat-rel").textContent = fmtRelErr(ev.rel_err);
        document.getElementById("ue-stat-time").textContent = `${Number(ev.elapsed_s).toFixed(2)} s`;
      } else if (ev.type === "elastic_baseline_done") {
        const tr = document.createElement("tr");
        tr.className = "ue-stage-row";
        tr.innerHTML = `<td colspan="6">
          <strong>${pPrefix}Untolled baseline skim (c<sub>car,0</sub> &amp; c<sub>alt</sub>):</strong>
          ${ev.from_cache
            ? "reused from memory cache (0.00 s)"
            : `computed in ${ev.base_iters} FW iter (${Number(ev.elapsed_s).toFixed(2)} s) and cached`}
        </td>`;
        tbody.appendChild(tr);
        scrollBox.scrollTop = scrollBox.scrollHeight;
      } else if (ev.type === "elastic_init") {
        ueState.initInfo = ev;
        document.getElementById("ue-state-badge").textContent =
          `${pPrefix}Elastic UE (θ=${ev.theta}, VoT=${ev.vot_sek_per_h})…`;
        document.getElementById("ue-stat-trips").textContent =
          `${pPrefix}Base ${fmtNum(ev.base_demand, 0)} car (T_max ${fmtNum(ev.potential_demand, 0)})`;
        const tr = document.createElement("tr");
        tr.className = "ue-stage-row";
        tr.innerHTML = `<td colspan="6">
          <strong>${pPrefix}Elastic Demand (Logit Eq. 1, θ=${ev.theta}):</strong>
          Base car demand = <strong>${fmtNum(ev.base_demand, 1)}</strong> · Potential T<sub>max</sub> = ${fmtNum(ev.potential_demand, 1)} (base share ${ev.base_car_share_pct}%) · Alt: ${ev.alt_label} · ${ev.tolled_links} tolled link${ev.tolled_links === 1 ? "" : "s"}
        </td>`;
        tbody.appendChild(tr);
        scrollBox.scrollTop = scrollBox.scrollHeight;
      } else if (ev.type === "elastic_outer_start") {
        ueState.chartRows = [];
        drawUeChart([], `Outer #${ev.outer_iter}`);
        const leftTitle = document.getElementById("ue-chart-left-title");
        if (leftTitle) leftTitle.textContent = `Inner Frank–Wolfe UE — ${pPrefix}Outer #${ev.outer_iter} (UB & LB)`;
        document.getElementById("ue-state-badge").textContent =
          `${pPrefix}Outer #${ev.outer_iter}/${ev.max_outer_iter} — solving inner Frank–Wolfe UE…`;
        document.getElementById("ue-stat-iter").textContent = `Outer #${ev.outer_iter} · FW 0/${maxIter}`;
        const tr = document.createElement("tr");
        tr.className = "ue-stage-row";
        tr.innerHTML = `<td colspan="6">
          <strong>${pPrefix}Outer Iteration #${ev.outer_iter} / ${ev.max_outer_iter}:</strong>
          Assigning <strong>${fmtNum(ev.assigned_demand, 1)}</strong> car trips — solving inner Frank–Wolfe UE…
        </td>`;
        tbody.appendChild(tr);
        scrollBox.scrollTop = scrollBox.scrollHeight;
      } else if (ev.type === "elastic_inner_iter") {
        ueState.chartRows.push(ev);
        const iterCell = `${ev.period_key ? ev.period_key + " " : ""}#${ev.outer_iter}.${ev.iter}`;
        const tr = document.createElement("tr");
        tr.className = "ue-inner-row";
        tr.innerHTML = `
          <td class="num">${iterCell}</td>
          <td class="num">${fmtNum(ev.ub, 2)}</td>
          <td class="num">${fmtNum(ev.lb, 2)}</td>
          <td class="num">${fmtRelErr(ev.rel_err)}</td>
          <td class="num">${fmtAlpha(ev.alpha)}<span class="ue-bt-note">(${ev.backtracks} bt)</span></td>
          <td class="num">${Number(ev.elapsed_s).toFixed(2)}</td>
        `;
        tbody.appendChild(tr);
        scrollBox.scrollTop = scrollBox.scrollHeight;

        document.getElementById("ue-state-badge").textContent =
          `${pPrefix}Outer #${ev.outer_iter}/${maxOuterIter} · Inner FW ${ev.iter}/${maxIter}`;
        document.getElementById("ue-stat-iter").textContent = `Outer #${ev.outer_iter} · FW ${ev.iter}/${maxIter}`;
        document.getElementById("ue-stat-rel").textContent = fmtRelErr(ev.rel_err);
        document.getElementById("ue-stat-time").textContent = `${Number(ev.elapsed_s).toFixed(2)} s`;
        drawUeChart(ueState.chartRows, `${pPrefix}Outer #${ev.outer_iter}`);
      } else if (ev.type === "elastic_iter") {
        ueState.elasticRows.push(ev);
        ueState.elasticChartRows.push(ev);
        const iterCell = ev.period_key ? `${ev.period_key} #${ev.outer_iter}` : `#${ev.outer_iter}`;
        const sign = ev.demand_change_pct > 0 ? "+" : "";
        const revPart = ev.toll_revenue_sek > 0 ? ` · Toll Rev <strong>${fmtNum(ev.toll_revenue_sek, 0)} SEK</strong>` : "";
        const tr = document.createElement("tr");
        tr.className = "ue-outer-summary-row";
        tr.innerHTML = `<td colspan="6">
          <strong>${pPrefix}Outer #${ev.outer_iter} Logit Eq. (1) update:</strong>
          Assigned <strong>${fmtNum(ev.total_demand, 1)}</strong> &rarr; Target <strong>${fmtNum(ev.target_demand, 1)}</strong>
          (<strong>${sign}${Number(ev.demand_change_pct).toFixed(2)}%</strong> vs base, car share ${ev.car_share_pct}%) ·
          Mean tGen ${Number(ev.mean_tgen_min).toFixed(2)} min · Max |&Delta;T<sub>ij</sub>| = ${Number(ev.max_cell_diff).toFixed(3)} ·
          ${ev.inner_iters} FW iter${revPart} (${Number(ev.elapsed_s).toFixed(2)} s)
        </td>`;
        tbody.appendChild(tr);
        scrollBox.scrollTop = scrollBox.scrollHeight;

        document.getElementById("ue-stat-iter").textContent = `${iterCell} / ${maxOuterIter} (${ev.inner_iters} FW)`;
        document.getElementById("ue-stat-rel").textContent = fmtRelErr(ev.rel_l1_diff);
        document.getElementById("ue-stat-trips").textContent =
          `${pPrefix}${fmtNum(ev.target_demand, 0)} / ${fmtNum(ev.base_demand, 0)} (${sign}${Number(ev.demand_change_pct).toFixed(1)}%)`;
        document.getElementById("ue-stat-time").textContent = `${Number(ev.elapsed_s).toFixed(2)} s`;
        drawElasticDemandChart(ueState.elasticChartRows, ev.period_key ? `${ev.period_key} period` : null);
      } else if (ev.type === "truck_start") {
        document.getElementById("ue-state-badge").textContent =
          `${pPrefix}Stage 1: Assigning ${ev.truck_matrix_code} (PCU=${ev.truck_pcu})…`;
      } else if (ev.type === "truck_done") {
        const tr = document.createElement("tr");
        tr.className = "ue-stage-row";
        tr.innerHTML = `<td colspan="6">
          <strong>${pPrefix}Stage 1 — Truck background flow (${ev.truck_matrix_code}):</strong>
          ${fmtNum(ev.truck_trips_veh, 0)} trucks × ${ev.truck_pcu} PCU = <strong>${fmtNum(ev.truck_trips_pcu, 0)} PCU</strong>
          (${ev.truck_iters} iter, Rel. Err ${ev.truck_rel_err.toExponential(2)}, ${ev.penalized_links} links with 3 min truck penalty, ${Number(ev.elapsed_s).toFixed(2)} s)
        </td>`;
        tbody.appendChild(tr);
        scrollBox.scrollTop = scrollBox.scrollHeight;
      } else if (ev.type === "init") {
        ueState.initInfo = ev;
        const turnTag = ev.use_turns ? `turns ON` : "turns OFF";
        const bgTag = ev.truck_info ? ` + ${ev.truck_info.truck_matrix_code} bg` : "";
        document.getElementById("ue-state-badge").textContent = `${pPrefix}Running (${turnTag}${bgTag})…`;
        const extraUnreach = ev.unreachable_trips > 0.01 ? ` (${fmtNum(ev.unreachable_trips, 0)} unreach.)` : "";
        const bgTrips = ev.truck_info ? ` + ${fmtNum(ev.truck_info.truck_trips_pcu, 0)} truck PCU` : "";
        document.getElementById("ue-stat-trips").textContent =
          `${pPrefix}${fmtNum(ev.assigned_trips, 0)} car${bgTrips}${extraUnreach}`;
      } else if (ev.type === "iter") {
        ueState.rows.push(ev);
        ueState.chartRows.push(ev);
        const iterCell = ev.period_key ? `${ev.period_key} ${ev.iter}` : `${ev.iter}`;
        const tr = document.createElement("tr");
        tr.innerHTML = `
          <td class="num">${iterCell}</td>
          <td class="num">${fmtNum(ev.ub, 2)}</td>
          <td class="num">${fmtNum(ev.lb, 2)}</td>
          <td class="num">${fmtRelErr(ev.rel_err)}</td>
          <td class="num">${fmtAlpha(ev.alpha)}<span class="ue-bt-note">(${ev.backtracks} bt)</span></td>
          <td class="num">${Number(ev.elapsed_s).toFixed(2)}</td>
        `;
        tbody.appendChild(tr);
        scrollBox.scrollTop = scrollBox.scrollHeight;

        document.getElementById("ue-stat-iter").textContent = `${iterCell} / ${maxIter}`;
        document.getElementById("ue-stat-rel").textContent = fmtRelErr(ev.rel_err);
        document.getElementById("ue-stat-time").textContent = `${Number(ev.elapsed_s).toFixed(2)} s`;
        drawUeChart(ueState.chartRows, ev.period_key ? `${ev.period_key} period` : null);
      } else if (ev.type === "period_done") {
        const tr = document.createElement("tr");
        tr.className = "ue-stage-row";
        tr.innerHTML = `<td colspan="6">
          <strong>${ev.period_label} done:</strong>
          ${ev.iterations} iter, Rel. Err ${ev.final_rel_err.toExponential(2)},
          Max V/C ${Number(ev.summary.max_vc).toFixed(2)} (${ev.summary.congested_links} links ≥ 1.0)
        </td>`;
        tbody.appendChild(tr);
        scrollBox.scrollTop = scrollBox.scrollHeight;
      } else if (ev.type === "done") {
        ueState.lastResult = ev.result || null;
        ueState.hasResult = Boolean(ueState.lastResult);
        ueState.applied = false;
        const isDaily = ueState.lastResult?.matrix_code === "DAILY_COMPOSITE";
        const isElastic = Boolean(ev.summary?.elastic_demand || ev.elastic_demand);
        if (ueState.lastResult?.session_matrices) {
          if (!isElastic) delete state.sessionMatrices.SESSION_ADJ_DEMAND;
          const skimTag = isElastic
            ? `${ueState.lastResult.matrix_code}, θ=${ev.summary?.theta || theta}`
            : `${ueState.lastResult.matrix_code}`;
          storeSessionMatricesFromPayload(ueState.lastResult.session_matrices, skimTag);
        }
        const label = isDaily
          ? `${isElastic ? "Elastic " : ""}Daily Composite (${ev.iterations} iter)`
          : isElastic
            ? (ev.converged ? `Elastic converged (${ev.iterations} outer)` : `Elastic max outer (${ev.iterations})`)
            : (ev.converged
              ? `Converged (${ev.iterations} iter)`
              : (ev.stop_reason === "min_step" ? `Min step (${ev.iterations} iter)` : `Max iter (${ev.iterations})`));
        document.getElementById("ue-state-badge").textContent = label;
        document.getElementById("ue-stat-rel").textContent = fmtRelErr(ev.final_rel_err);
        const rev = Number(ev.summary?.toll_revenue_sek || 0);
        const revTag = rev > 0 ? ` · Toll Rev ${fmtNum(rev, 0)} SEK` : "";
        if (isDaily) {
          document.getElementById("ue-stat-iter").textContent = `${ev.iterations} (FM+EM+LT)`;
          const trPcu = ev.summary.daily_truck_pcu > 0 ? ` + ${fmtNum(ev.summary.daily_truck_pcu, 0)} truck PCU` : "";
          const elDelta = isElastic ? ` (${ev.summary.demand_change_pct >= 0 ? "+" : ""}${ev.summary.demand_change_pct}%)` : "";
          document.getElementById("ue-stat-trips").textContent =
            `${fmtNum(ev.summary.daily_car_trips, 0)} car${elDelta}${trPcu} / day`;
          document.getElementById("ue-stat-time").textContent =
            `${Number(ev.elapsed_s).toFixed(2)} s · Daily avg Max V/C ${Number(ev.summary.max_vc).toFixed(2)} (${ev.summary.congested_links} links ≥ 1.0)${revTag}`;
          const tr = document.createElement("tr");
          tr.className = "ue-stage-row";
          tr.innerHTML = `<td colspan="6">
            <strong>${isElastic ? "Elastic " : ""}Daily Composite combined (1.85·FM + 2.95·EM + 8.40·LT):</strong>
            ${fmtNum(ev.summary.daily_car_trips, 0)} car trips/day${elDelta}${trPcu},
            Daily avg Max V/C ${Number(ev.summary.max_vc).toFixed(2)} (${ev.summary.congested_links} links ≥ 1.0)${revTag},
            total ${Number(ev.elapsed_s).toFixed(2)} s
          </td>`;
          tbody.appendChild(tr);
          scrollBox.scrollTop = scrollBox.scrollHeight;
        } else if (isElastic) {
          const sign = ev.summary.demand_change_pct > 0 ? "+" : "";
          document.getElementById("ue-stat-trips").textContent =
            `${fmtNum(ev.summary.final_demand, 0)} / ${fmtNum(ev.summary.base_demand, 0)} (${sign}${ev.summary.demand_change_pct}%)`;
          document.getElementById("ue-stat-time").textContent =
            `${Number(ev.elapsed_s).toFixed(2)} s · Max V/C ${Number(ev.summary.max_vc).toFixed(2)} (${ev.summary.congested_links} links ≥ 1.0)${revTag}`;
          const tr = document.createElement("tr");
          tr.className = "ue-stage-row";
          tr.innerHTML = `<td colspan="6">
            <strong>Elastic Equilibrium complete:</strong>
            Car demand <strong>${fmtNum(ev.summary.final_demand, 1)}</strong> vs base ${fmtNum(ev.summary.base_demand, 1)}
            (<strong>${sign}${ev.summary.demand_change_pct}%</strong>, car share ${ev.summary.car_share_pct}%)${revTag}.
            Adjusted demand &amp; tGen/tCur skims saved to <strong>Matrices</strong> tab.
          </td>`;
          tbody.appendChild(tr);
          scrollBox.scrollTop = scrollBox.scrollHeight;
        } else {
          document.getElementById("ue-stat-time").textContent =
            `${Number(ev.elapsed_s).toFixed(2)} s · Max V/C ${Number(ev.summary.max_vc).toFixed(2)} (${ev.summary.congested_links} links ≥ 1.0)${revTag}`;
        }
        setStatus(`Wardrop UE finished: ${label}, Rel. Err ${ev.final_rel_err.toExponential(2)}`);
      } else if (ev.type === "error") {
        document.getElementById("ue-state-badge").textContent = "Error";
        toast(ev.error || "UE solver error", true);
      }
    };

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split("\n");
      buffer = lines.pop() || "";
      for (const line of lines) {
        const trimmed = line.trim();
        if (!trimmed) continue;
        handleEvent(JSON.parse(trimmed));
      }
    }
    if (buffer.trim()) {
      handleEvent(JSON.parse(buffer.trim()));
    }
  } catch (err) {
    if (err && err.name === "AbortError") {
      document.getElementById("ue-state-badge").textContent =
        `Stopped at iter ${ueState.rows.length}`;
      setStatus(`Wardrop UE stopped at iteration ${ueState.rows.length}`);
    } else {
      document.getElementById("ue-state-badge").textContent = "Error";
      toast(`UE error: ${err.message || err}`, true);
    }
  } finally {
    ueState.abortCtrl = null;
    setUeControlsRunning(false);
  }
}

function applyUeAndExit() {
  const res = ueState.lastResult;
  if (!res || ueState.running || !state.network) return;

  const links = state.network.links.features;
  const linkTgen = res.link_tgen || null;
  for (let i = 0; i < links.length && i < res.link_vol.length; i++) {
    const p = links[i].properties;
    p.assigned_vol_prt = Number(res.link_vol[i]);
    if (res.link_tcur[i] !== null && res.link_tcur[i] !== undefined) {
      p.tcur_prt_min = Number(res.link_tcur[i]);
    }
    if (linkTgen && linkTgen[i] !== null && linkTgen[i] !== undefined) {
      p.tgen_prt_min = Number(linkTgen[i]);
    } else {
      p.tgen_prt_min = p.tcur_prt_min + tollTimeMin(p.toll_sek);
    }
    if (res.link_c_eff[i] !== null && res.link_c_eff[i] !== undefined) {
      p.vdf_c = Number(res.link_c_eff[i]);
    }
    p.delay_min = Math.max(0, p.tcur_prt_min - p.t0_prt_min);
    p.vc_ratio = (p.cap_prt > 0 && p.vdf_c > 0)
      ? Number((p.assigned_vol_prt / (p.vdf_c * p.cap_prt)).toFixed(4))
      : 0;
    p.applied_toll_sek = Number(p.toll_sek) || 0;
    p.applied_tgen_prt_min = p.tgen_prt_min;
  }

  const conns = state.network.connectors.features;
  for (let i = 0; i < conns.length && i < res.conn_vol.length; i++) {
    conns[i].properties.assigned_vol_prt = Number(res.conn_vol[i]);
  }

  const nodes = state.network.nodes.features;
  for (let i = 0; i < nodes.length && i < res.node_turn_vol.length; i++) {
    nodes[i].properties.assigned_node_turn_vol_prt = Number(res.node_turn_vol[i]);
  }

  const turns = state.network.turns || [];
  if (Array.isArray(res.turn_vol)) {
    for (let i = 0; i < turns.length && i < res.turn_vol.length; i++) {
      turns[i].vol = Number(res.turn_vol[i]);
    }
  } else {
    for (let i = 0; i < turns.length; i++) turns[i].vol = 0;
  }

  state.activeCFactor = Number(res.c_factor || 1.0);
  const isElastic = Boolean(res.summary?.elastic_demand);
  const scenPrefix = isElastic ? "Elastic " : "";
  const tollCount = Number(res.summary?.tolled_links || 0);
  const tollTag = tollCount > 0 ? `, ${tollCount} tolls` : ", 0 tolls";
  const tagParts = [];
  if (Number(res.c_factor || 1) !== 1) tagParts.push(`c=${res.c_factor}`);
  if (isElastic) tagParts.push(`θ=${res.summary.theta}`);
  tagParts.push(tollCount > 0 ? `${tollCount} tolls` : "0 tolls");
  const detailTag = ` (${tagParts.join(", ")})`;
  const toastLabel = res.matrix_code === "DAILY_COMPOSITE"
    ? `${scenPrefix}Daily Composite (1.85·FM + 2.95·EM + 8.40·LT${tollTag})`
    : `${scenPrefix}${res.matrix_code}${detailTag}`;
  state.assignedScenario = toastLabel;
  let totalDemand = null;
  if (isElastic && res.summary?.final_demand != null) totalDemand = Number(res.summary.final_demand);
  else if (res.summary?.daily_car_trips != null) totalDemand = Number(res.summary.daily_car_trips);
  else if (ueState.initInfo?.assigned_trips != null) totalDemand = Number(ueState.initInfo.assigned_trips);
  state.currentRunMeta = {
    label: toastLabel,
    matrix_code: res.matrix_code,
    c_factor: state.activeCFactor,
    elastic_demand: isElastic,
    theta: res.summary?.theta || null,
    vot_sek_per_h: res.vot_sek_per_h || state.votSekPerHour,
    total_demand: totalDemand,
    tstt_veh_min: Number(res.summary?.tstt_veh_min || 0),
    toll_revenue_sek: Number(res.summary?.toll_revenue_sek || 0),
    max_vc: Number(res.summary?.max_vc || 0),
    congested_links: Number(res.summary?.congested_links || 0),
    use_turns: Boolean(res.use_turns ?? res.summary?.use_turns),
    session_matrices: res.session_matrices || null
  };
  state.editedSinceApply = false;
  ueState.applied = true;
  recomputeScenarioDiffs();
  markSessionDirty(true);
  closeModal("modal-ue");
  syncMapFromSessionState();
  const rev = Number(res.summary?.toll_revenue_sek || 0);
  const revSuffix = rev > 0 ? ` · Toll Rev ${fmtNum(rev, 0)} SEK` : "";
  toast(
    `Applied UE (${toastLabel}) to browser session — Max V/C ${Number(res.summary.max_vc).toFixed(2)}, ${res.summary.congested_links} congested links${revSuffix}`
  );
}

// ---------------------------------------------------------------------------
// Scenario Comparison (Base Scenario A vs. Current Scenario B)
// ---------------------------------------------------------------------------

function computeScenarioKpis(links, conns, runMeta = null, subsetIndices = null) {
  let vkt = 0;
  let linkTsttMin = 0;
  let rev = 0;
  let maxVc = 0;
  let congLinks = 0;
  let volSum = 0;
  let vcSum = 0;
  let linkCount = 0;

  for (const f of links) {
    const p = f.properties;
    if (subsetIndices && !subsetIndices.has(p.link_index)) continue;
    const v = Number(p.assigned_vol_prt) || 0;
    const lenKm = Number(p.length_m || 0) / 1000.0;
    const tcur = Number(p.tcur_prt_min) || 0;
    const vc = Number(p.vc_ratio) || 0;
    const toll = Number(p.toll_sek) || 0;
    vkt += v * lenKm;
    linkTsttMin += v * tcur;
    rev += v * toll;
    volSum += v;
    vcSum += vc;
    linkCount++;
    if (vc > maxVc) maxVc = vc;
    if (vc >= 1.0) congLinks++;
  }

  let totalDemand = runMeta?.total_demand ?? null;
  if (totalDemand == null && conns) {
    totalDemand = 0;
    for (const c of conns) {
      if (String(c.properties.direction || "").toLowerCase() === "origin") {
        totalDemand += Number(c.properties.assigned_vol_prt) || 0;
      }
    }
  }
  const tsttVehMin = (!subsetIndices && runMeta?.tstt_veh_min > 0) ? runMeta.tstt_veh_min : linkTsttMin;
  return {
    total_demand: totalDemand || 0,
    vkt_veh_km: vkt,
    tstt_veh_h: tsttVehMin / 60.0,
    link_vol_sum: volSum,
    avg_vc: linkCount > 0 ? vcSum / linkCount : 0,
    max_vc: maxVc,
    congested_links: congLinks,
    toll_revenue_sek: (!subsetIndices && runMeta?.toll_revenue_sek != null) ? runMeta.toll_revenue_sek : rev,
    link_count: linkCount
  };
}

function captureCurrentScenarioSnapshot() {
  if (!state.network || !state.assignedScenario) return null;
  const links = state.network.links.features;
  const conns = state.network.connectors.features;
  const kpis = computeScenarioKpis(links, conns, state.currentRunMeta);
  return {
    label: state.assignedScenario,
    savedAt: new Date().toLocaleTimeString(),
    kpis,
    link_vol: links.map(f => Number(f.properties.assigned_vol_prt) || 0),
    link_tcur: links.map(f => Number(f.properties.tcur_prt_min) || 0),
    link_tgen: links.map(f => Number(f.properties.applied_tgen_prt_min ?? f.properties.tgen_prt_min ?? f.properties.tcur_prt_min) || 0),
    link_vc: links.map(f => Number(f.properties.vc_ratio) || 0),
    link_toll: links.map(f => Number(f.properties.applied_toll_sek ?? f.properties.toll_sek) || 0),
    turn_vol: (state.network.turns || []).map(t => Number(t.vol) || 0),
    session_matrices: state.currentRunMeta?.session_matrices || null
  };
}

function recomputeScenarioDiffs() {
  if (!state.network) return;
  const links = state.network.links.features;
  const base = state.baseScenario;
  for (let i = 0; i < links.length; i++) {
    const p = links[i].properties;
    if (base && i < base.link_vol.length) {
      const bv = base.link_vol[i];
      const bt = base.link_tcur[i];
      const bg = base.link_tgen[i];
      const bvc = base.link_vc[i];
      const dv = (Number(p.assigned_vol_prt) || 0) - bv;
      p.base_vol = bv;
      p.base_tcur_min = bt;
      p.diff_vol = Number(dv.toFixed(4));
      p.abs_diff_vol = Number(Math.abs(dv).toFixed(4));
      p.diff_vol_pct = bv > 0.1 ? Number(((dv / bv) * 100.0).toFixed(2)) : null;
      p.diff_tcur_min = Number(((Number(p.tcur_prt_min) || 0) - bt).toFixed(4));
      p.diff_tgen_min = Number(((Number(p.tgen_prt_min ?? p.tcur_prt_min) || 0) - bg).toFixed(4));
      p.diff_vc = Number(((Number(p.vc_ratio) || 0) - bvc).toFixed(4));
    } else {
      p.base_vol = null;
      p.base_tcur_min = null;
      p.diff_vol = 0;
      p.abs_diff_vol = 0;
      p.diff_vol_pct = null;
      p.diff_tcur_min = 0;
      p.diff_tgen_min = 0;
      p.diff_vc = 0;
    }
  }

  const turns = state.network.turns || [];
  for (let i = 0; i < turns.length; i++) {
    const t = turns[i];
    if (base && Array.isArray(base.turn_vol) && i < base.turn_vol.length) {
      t.base_vol = base.turn_vol[i];
      t.diff_vol = Number(((Number(t.vol) || 0) - base.turn_vol[i]).toFixed(4));
    } else {
      t.base_vol = null;
      t.diff_vol = 0;
    }
  }

  // Build OD Demand & Generalized Time difference matrices when both scenarios have session_matrices
  delete state.sessionMatrices.SESSION_DIFF_DEMAND;
  delete state.sessionMatrices.SESSION_DIFF_TGEN;
  const smA = base?.session_matrices;
  const smB = state.currentRunMeta?.session_matrices;
  if (smA && smB && smA.zone_ids && smB.zone_ids && smA.zone_ids.length === smB.zone_ids.length) {
    const n = smA.zone_ids.length;
    if (smA.adjusted_demand && smB.adjusted_demand) {
      const dDem = [];
      for (let i = 0; i < n; i++) {
        const row = [];
        for (let j = 0; j < n; j++) {
          const a = smA.adjusted_demand[i][j];
          const b = smB.adjusted_demand[i][j];
          row.push((a != null && b != null) ? Number((b - a).toFixed(4)) : null);
        }
        dDem.push(row);
      }
      state.sessionMatrices.SESSION_DIFF_DEMAND = {
        code: "SESSION_DIFF_DEMAND",
        name: "Demand Diff (Δ T_ij: Current − Base)",
        description: `OD car demand difference (Current − Base): ${state.assignedScenario || "Current"} minus ${base.label}`,
        zone_ids: smB.zone_ids,
        values: dDem
      };
    }
    if (smA.tgen_skim && smB.tgen_skim) {
      const dTgen = [];
      for (let i = 0; i < n; i++) {
        const row = [];
        for (let j = 0; j < n; j++) {
          const a = smA.tgen_skim[i][j];
          const b = smB.tgen_skim[i][j];
          row.push((a != null && b != null) ? Number((b - a).toFixed(3)) : null);
        }
        dTgen.push(row);
      }
      state.sessionMatrices.SESSION_DIFF_TGEN = {
        code: "SESSION_DIFF_TGEN",
        name: "Car Time Diff (Δ tGen: Current − Base, min)",
        description: `OD generalized car travel-time difference (Current − Base) in minutes`,
        zone_ids: smB.zone_ids,
        values: dTgen
      };
    }
    populateMatrixSelect();
  }
}

function updateCompareBadges() {
  const hasBase = Boolean(state.baseScenario);
  const badge = document.getElementById("tab-compare-badge");
  if (badge) badge.classList.toggle("hidden", !hasBase);
  const showVol = document.getElementById("btn-cmp-show-vol");
  const showTcur = document.getElementById("btn-cmp-show-tcur");
  const expBtn = document.getElementById("btn-cmp-export");
  const clrBtn = document.getElementById("btn-cmp-clear-base");
  if (showVol) showVol.disabled = !hasBase;
  if (showTcur) showTcur.disabled = !hasBase;
  if (expBtn) expBtn.disabled = !hasBase;
  if (clrBtn) clrBtn.disabled = !hasBase;
}

function saveCurrentAsBaseScenario() {
  if (!state.assignedScenario) {
    return toast("Run and Apply a User Equilibrium assignment first before saving as Base Scenario", true);
  }
  if (ueState.hasResult && !ueState.applied) {
    const ok = confirm(
      `You have a completed User Equilibrium result that has not been applied to the map yet.\n\n` +
      `• To save that NEW result as Base, click Cancel, open User Equilibrium, click "Apply to Map & Exit", then click Save Base.\n` +
      `• Click OK to save the PREVIOUSLY applied assignment ("${state.assignedScenario}") as Base (A).`
    );
    if (!ok) return toast('Open User Equilibrium and click "Apply to Map & Exit" first, then click Save Base');
  } else if (state.editedSinceApply) {
    const ok = confirm(
      `You have edited link tolls or attributes since the last User Equilibrium run.\n` +
      `Last applied assignment: "${state.assignedScenario}"\n\n` +
      `• To save the NEW edited/tolled network as Base, click Cancel, run User Equilibrium → Apply to Map & Exit, then click Save Base.\n` +
      `• Click OK only to save the LAST APPLIED assignment (WITHOUT your recent unapplied edits) as Base (A).`
    );
    if (!ok) return toast("Run User Equilibrium → Apply to Map & Exit first to include your edits in Base");
  }
  state.baseScenario = captureCurrentScenarioSnapshot();
  recomputeScenarioDiffs();
  updateCompareBadges();
  syncMapFromSessionState();
  const cmpModal = document.getElementById("modal-compare");
  if (cmpModal && !cmpModal.classList.contains("hidden")) renderCompareModal();
  toast(`Saved "${state.baseScenario.label}" as Base Scenario (A)`);
}

function clearBaseScenario() {
  state.baseScenario = null;
  recomputeScenarioDiffs();
  updateCompareBadges();
  if (state.colorMode === "diff_vol" || state.colorMode === "diff_tcur") {
    exitMapDiffMode();
  } else {
    syncMapFromSessionState();
  }
  const cmpModal = document.getElementById("modal-compare");
  if (cmpModal && !cmpModal.classList.contains("hidden")) renderCompareModal();
  toast("Cleared Base Scenario");
}

function showMapDiffMode(mode = "diff_vol") {
  if (!state.baseScenario) {
    return toast("Save a Base Scenario first (click Save Base after applying a baseline UE)", true);
  }
  recomputeScenarioDiffs();
  syncMapFromSessionState();
  setColorMode(mode);
  state.widthMode = (mode === "diff_vol") ? "diff_vol" : "vol";
  const wSel = document.getElementById("width-mode");
  if (wSel) wSel.value = state.widthMode;
  if (map.getLayer("links-line")) {
    map.setPaintProperty("links-line", "line-width", WIDTH_STYLES[state.widthMode]);
  }
  renderLegend();
  const banner = document.getElementById("compare-banner");
  const txt = document.getElementById("compare-banner-text");
  if (banner && txt) {
    txt.textContent = `${mode === "diff_vol" ? "Flow Diff (Δ Vol)" : "Time Diff (Δ tCur)"}: ${state.assignedScenario || "Current"} − ${state.baseScenario.label}`;
    banner.classList.remove("hidden");
  }
  closeModal("modal-compare");
}

function exitMapDiffMode() {
  setColorMode("vc");
  state.widthMode = "vol";
  const wSel = document.getElementById("width-mode");
  if (wSel) wSel.value = "vol";
  if (map.getLayer("links-line")) {
    map.setPaintProperty("links-line", "line-width", WIDTH_STYLES.vol);
  }
  renderLegend();
  const banner = document.getElementById("compare-banner");
  if (banner) banner.classList.add("hidden");
}

function openCompareModal() {
  recomputeScenarioDiffs();
  updateCompareBadges();
  const subSel = document.getElementById("cmp-subset-mode");
  if (subSel) {
    if (state.selectedLinkIndices.size > 0) subSel.value = "selected";
    else subSel.value = "tolled";
  }
  renderCompareModal();
  openModal("modal-compare");
}

function fmtDeltaCell(diff, decimals = 1, lowerIsBetter = true) {
  if (!Number.isFinite(diff) || Math.abs(diff) < Math.pow(10, -decimals - 1)) {
    return `<span class="delta-neutral">0</span>`;
  }
  const sign = diff > 0 ? "+" : "";
  const isGood = lowerIsBetter ? (diff < 0) : (diff > 0);
  const cls = isGood ? "delta-good" : "delta-bad";
  return `<span class="${cls}">${sign}${fmtNum(diff, decimals)}</span>`;
}

function fmtPctCell(baseVal, currVal, lowerIsBetter = true) {
  if (!Number.isFinite(baseVal) || Math.abs(baseVal) < 1e-6) return `<span class="delta-neutral">—</span>`;
  const pct = ((currVal - baseVal) / baseVal) * 100.0;
  if (Math.abs(pct) < 0.05) return `<span class="delta-neutral">0.0%</span>`;
  const sign = pct > 0 ? "+" : "";
  const isGood = lowerIsBetter ? (pct < 0) : (pct > 0);
  return `<span class="${isGood ? "delta-good" : "delta-bad"}">${sign}${pct.toFixed(1)}%</span>`;
}

function renderCompareModal() {
  const emptyEl = document.getElementById("compare-empty");
  const contEl = document.getElementById("compare-content");
  const base = state.baseScenario;
  if (!base || !state.network) {
    if (emptyEl) emptyEl.classList.remove("hidden");
    if (contEl) contEl.classList.add("hidden");
    return;
  }
  if (emptyEl) emptyEl.classList.add("hidden");
  if (contEl) contEl.classList.remove("hidden");

  const links = state.network.links.features;
  const conns = state.network.connectors.features;
  const currK = computeScenarioKpis(links, conns, state.currentRunMeta);
  const baseK = base.kpis;

  document.getElementById("cmp-base-name").textContent = `${base.label} (saved ${base.savedAt})`;
  document.getElementById("cmp-curr-name").textContent = state.assignedScenario || "Unassigned";

  const warnEl = document.getElementById("compare-stale-warn");
  const warnTxt = document.getElementById("compare-stale-text");
  if (warnEl && warnTxt) {
    if (ueState.hasResult && !ueState.applied) {
      warnTxt.innerHTML = `<strong>Unapplied UE result:</strong> You ran User Equilibrium, but have not clicked <strong>Apply to Map &amp; Exit</strong> yet — Current (B) still shows the previous flows.`;
      warnEl.classList.remove("hidden");
    } else if (state.editedSinceApply) {
      warnTxt.innerHTML = `<strong>Network edited since last assignment:</strong> Link tolls or parameters were changed after the last <strong>Apply to Map &amp; Exit</strong>, so Current (B) still shows the previous flows. Run <strong>User Equilibrium</strong> and click <strong>Apply to Map &amp; Exit</strong> to recompute.`;
      warnEl.classList.remove("hidden");
    } else {
      warnEl.classList.add("hidden");
    }
  }

  const netRows = [
    ["Total Car Demand (trips)", baseK.total_demand, currK.total_demand, 1, true],
    ["Vehicle-km (VKT, veh·km)", baseK.vkt_veh_km, currK.vkt_veh_km, 1, true],
    ["Total Travel Time (veh·h)", baseK.tstt_veh_h, currK.tstt_veh_h, 2, true],
    ["Congested Links (V/C ≥ 1.0)", baseK.congested_links, currK.congested_links, 0, true],
    ["Max Link V/C", baseK.max_vc, currK.max_vc, 3, true],
    ["Toll Revenue (SEK)", baseK.toll_revenue_sek, currK.toll_revenue_sek, 0, false]
  ];
  document.getElementById("cmp-net-kpi-tbody").innerHTML = netRows.map(([lbl, a, b, dec, lib]) => `
    <tr>
      <td>${lbl}</td>
      <td class="num">${fmtNum(a, dec)}</td>
      <td class="num">${fmtNum(b, dec)}</td>
      <td class="num">${fmtDeltaCell(b - a, dec, lib)}</td>
      <td class="num">${fmtPctCell(a, b, lib)}</td>
    </tr>
  `).join("");

  // Focus Subset KPIs
  const subMode = document.getElementById("cmp-subset-mode")?.value || "tolled";
  const subSet = new Set();
  if (subMode === "selected") {
    for (const id of state.selectedLinkIndices) subSet.add(id);
  } else {
    for (const f of links) {
      if ((Number(f.properties.toll_sek) || 0) > 0) subSet.add(f.properties.link_index);
    }
  }
  const subTbody = document.getElementById("cmp-sub-kpi-tbody");
  if (subSet.size === 0) {
    subTbody.innerHTML = `<tr><td colspan="5" class="ue-empty-row" style="padding:18px 8px!important;">
      ${subMode === "selected" ? "No links selected on map (use Ctrl+Click or Shift+Drag)." : "No tolled links (p_a > 0) in current scenario."}
    </td></tr>`;
  } else {
    let bVolSum = 0, bVkt = 0, bTsttMin = 0, bVcSum = 0, bRev = 0;
    for (let i = 0; i < links.length; i++) {
      const p = links[i].properties;
      if (!subSet.has(p.link_index)) continue;
      const bv = base.link_vol[i] || 0;
      const bt = base.link_tcur[i] || 0;
      const bvc = base.link_vc[i] || 0;
      const btoll = base.link_toll[i] || 0;
      bVolSum += bv;
      bVkt += bv * (Number(p.length_m || 0) / 1000.0);
      bTsttMin += bv * bt;
      bVcSum += bvc;
      bRev += bv * btoll;
    }
    const cSub = computeScenarioKpis(links, conns, null, subSet);
    const bAvgVc = bVcSum / subSet.size;
    const subRows = [
      [`Subset Links (${subSet.size}) Flow Sum`, bVolSum, cSub.link_vol_sum, 1, true],
      ["Subset VKT (veh·km)", bVkt, cSub.vkt_veh_km, 1, true],
      ["Subset Travel Time (veh·h)", bTsttMin / 60.0, cSub.tstt_veh_h, 2, true],
      ["Subset Mean V/C", bAvgVc, cSub.avg_vc, 3, true],
      ["Subset Toll Revenue (SEK)", bRev, cSub.toll_revenue_sek, 0, false]
    ];
    subTbody.innerHTML = subRows.map(([lbl, a, b, dec, lib]) => `
      <tr>
        <td>${lbl}</td>
        <td class="num">${fmtNum(a, dec)}</td>
        <td class="num">${fmtNum(b, dec)}</td>
        <td class="num">${fmtDeltaCell(b - a, dec, lib)}</td>
        <td class="num">${fmtPctCell(a, b, lib)}</td>
      </tr>
    `).join("");
  }

  // Link-by-link differences table
  const sortBy = document.getElementById("cmp-sort-by")?.value || "abs_vol";
  const q = (document.getElementById("cmp-link-search")?.value || "").trim().toLowerCase();
  const changedOnly = Boolean(document.getElementById("cmp-changed-only")?.checked);

  let rows = links.map((f, i) => {
    const p = f.properties;
    const bv = base.link_vol[i] || 0;
    const cv = Number(p.assigned_vol_prt) || 0;
    const bt = base.link_tcur[i] || 0;
    const ct = Number(p.tcur_prt_min) || 0;
    const toll = Number(p.toll_sek) || 0;
    return {
      lidx: p.link_index,
      link_id: p.link_id,
      from: p.from_node_id,
      to: p.to_node_id,
      type: p.link_type_name || String(p.link_type_id),
      bv,
      cv,
      dv: cv - bv,
      bt,
      ct,
      dt: ct - bt,
      toll,
      rev: toll * cv
    };
  });

  if (changedOnly) {
    rows = rows.filter(r => Math.abs(r.dv) >= 0.5 || Math.abs(r.dt) >= 0.005 || r.toll > 0);
  }
  if (q) {
    rows = rows.filter(r => `${r.link_id} ${r.from} ${r.to} ${r.type}`.toLowerCase().includes(q));
  }

  if (sortBy === "abs_vol") rows.sort((a, b) => Math.abs(b.dv) - Math.abs(a.dv));
  else if (sortBy === "vol_dec") rows.sort((a, b) => a.dv - b.dv);
  else if (sortBy === "vol_inc") rows.sort((a, b) => b.dv - a.dv);
  else if (sortBy === "abs_tcur") rows.sort((a, b) => Math.abs(b.dt) - Math.abs(a.dt));
  else if (sortBy === "rev") rows.sort((a, b) => b.rev - a.rev);

  const countEl = document.getElementById("cmp-links-count");
  if (countEl) countEl.textContent = `Showing ${Math.min(rows.length, 250)} of ${rows.length} links`;

  const tbody = document.getElementById("cmp-links-tbody");
  if (!rows.length) {
    tbody.innerHTML = `<tr><td colspan="12" class="ue-empty-row">No changed links match the current filter.</td></tr>`;
    return;
  }
  tbody.innerHTML = rows.slice(0, 250).map(r => `
    <tr>
      <td class="num"><button class="link-loc-btn" data-cmp-locate="${r.lidx}" title="Locate on map">#${r.link_id}</button></td>
      <td>${r.from} → ${r.to}</td>
      <td>${r.type}</td>
      <td class="num">${r.bv.toFixed(1)}</td>
      <td class="num">${r.cv.toFixed(1)}</td>
      <td class="num">${fmtDeltaCell(r.dv, 1, true)}</td>
      <td class="num">${fmtPctCell(r.bv, r.cv, true)}</td>
      <td class="num">${r.bt.toFixed(2)}</td>
      <td class="num">${r.ct.toFixed(2)}</td>
      <td class="num">${fmtDeltaCell(r.dt, 2, true)}</td>
      <td class="num">${r.toll > 0 ? r.toll.toFixed(2) : "—"}</td>
      <td class="num">${r.rev > 0 ? r.rev.toFixed(0) : "—"}</td>
    </tr>
  `).join("");
}

function exportComparisonCsv() {
  const base = state.baseScenario;
  if (!base || !state.network) return toast("Save a Base Scenario first", true);
  const links = state.network.links.features;
  const header = "link_index,link_id,from_node_id,to_node_id,link_type,length_m,base_vol,curr_vol,diff_vol,diff_vol_pct,base_tcur_min,curr_tcur_min,diff_tcur_min,toll_sek,toll_revenue_sek\n";
  const body = links.map((f, i) => {
    const p = f.properties;
    const bv = base.link_vol[i] || 0;
    const cv = Number(p.assigned_vol_prt) || 0;
    const dv = cv - bv;
    const pct = bv > 0.1 ? ((dv / bv) * 100.0).toFixed(2) : "";
    const bt = base.link_tcur[i] || 0;
    const ct = Number(p.tcur_prt_min) || 0;
    const dt = ct - bt;
    const toll = Number(p.toll_sek) || 0;
    const lt = String(p.link_type_name || "").replace(/"/g, '""');
    return `${p.link_index},${p.link_id},${p.from_node_id},${p.to_node_id},"${lt}",${p.length_m},${bv.toFixed(4)},${cv.toFixed(4)},${dv.toFixed(4)},${pct},${bt.toFixed(4)},${ct.toFixed(4)},${dt.toFixed(4)},${toll},${(toll * cv).toFixed(2)}`;
  }).join("\n");
  downloadCsvWithPrompt(header + body + "\n", "scenario_comparison.csv");
}

function exportUeLogCsv() {
  const mat = document.getElementById("ue-matrix").value || "ue";
  if (ueState.elasticMode && ueState.elasticRows.length) {
    const hasPeriod = ueState.elasticRows.some(r => r.period_key);
    const header = hasPeriod
      ? "period,outer_iter,total_demand,target_demand,base_demand,demand_change_pct,car_share_pct,mean_tgen_min,toll_revenue_sek,max_cell_diff,rel_l1_diff,inner_iters,elapsed_s\n"
      : "outer_iter,total_demand,target_demand,base_demand,demand_change_pct,car_share_pct,mean_tgen_min,toll_revenue_sek,max_cell_diff,rel_l1_diff,inner_iters,elapsed_s\n";
    const body = ueState.elasticRows
      .map(r => hasPeriod
        ? `${r.period_key || ""},${r.outer_iter},${r.total_demand},${r.target_demand},${r.base_demand},${r.demand_change_pct},${r.car_share_pct},${r.mean_tgen_min},${r.toll_revenue_sek},${r.max_cell_diff},${r.rel_l1_diff},${r.inner_iters},${r.elapsed_s}`
        : `${r.outer_iter},${r.total_demand},${r.target_demand},${r.base_demand},${r.demand_change_pct},${r.car_share_pct},${r.mean_tgen_min},${r.toll_revenue_sek},${r.max_cell_diff},${r.rel_l1_diff},${r.inner_iters},${r.elapsed_s}`)
      .join("\n");
    downloadCsvWithPrompt(header + body + "\n", `ue_elastic_${mat}.csv`);
    return;
  }
  if (!ueState.rows.length) return;
  const hasPeriod = ueState.rows.some(r => r.period_key);
  const header = hasPeriod
    ? "period,iter,upper_bound,lower_bound,rel_error,step_size_alpha,backtracks,elapsed_s\n"
    : "iter,upper_bound,lower_bound,rel_error,step_size_alpha,backtracks,elapsed_s\n";
  const body = ueState.rows
    .map(r => hasPeriod
      ? `${r.period_key || ""},${r.iter},${r.ub},${r.lb},${r.rel_err},${r.alpha},${r.backtracks},${r.elapsed_s}`
      : `${r.iter},${r.ub},${r.lb},${r.rel_err},${r.alpha},${r.backtracks},${r.elapsed_s}`)
    .join("\n");
  downloadCsvWithPrompt(header + body + "\n", `ue_frank_wolfe_${mat}.csv`);
}

// ---------------------------------------------------------------------------
// Search, Menus & UI Wiring
// ---------------------------------------------------------------------------

function handleSearch(q) {
  const box = document.getElementById("search-results");
  q = q.trim().toLowerCase();
  if (!q || !state.network) { box.classList.add("hidden"); return; }

  const hits = [];
  for (const z of state.network.zones.features) {
    const p = z.properties;
    if (String(p.zone_id).includes(q) || (p.name && p.name.toLowerCase().includes(q))) {
      hits.push({ tag: "Zone", label: `${p.zone_id} ${p.name || ""}`.trim(), feature: z });
    }
  }
  for (const lk of state.network.links.features) {
    const p = lk.properties;
    if (String(p.link_id) === q || `link ${p.link_id}` === q) {
      hits.push({ tag: "Link", label: `#${p.link_id} (${p.from_node_id}→${p.to_node_id}, v0=${p.v0_prt_kmh})`, feature: lk });
    }
  }
  for (const n of state.network.nodes.features) {
    if (String(n.properties.node_id) === q) {
      hits.push({ tag: "Node", label: `Node ${n.properties.node_id}`, feature: n });
    }
  }

  if (!hits.length) { box.classList.add("hidden"); return; }
  box.innerHTML = hits.slice(0, 15).map((h, i) =>
    `<div class="search-item" data-idx="${i}"><span>${h.label}</span><span class="search-tag">${h.tag}</span></div>`
  ).join("");
  box.classList.remove("hidden");
  box.querySelectorAll(".search-item").forEach(el => {
    el.onclick = () => {
      selectFeature(hits[Number(el.dataset.idx)].feature, true);
      box.classList.add("hidden");
    };
  });
}

function setColorMode(mode) {
  if ((mode === "diff_vol" || mode === "diff_tcur") && !state.baseScenario) {
    toast("Save a Base Scenario first (click Save Base after applying a baseline UE)", true);
    document.getElementById("color-mode").value = state.colorMode;
    return;
  }
  state.colorMode = mode;
  document.getElementById("color-mode").value = mode;
  if (map.getLayer("links-line")) map.setPaintProperty("links-line", "line-color", COLOR_STYLES[mode].expr);
  const cmpBanner = document.getElementById("compare-banner");
  if (cmpBanner) {
    const isDiff = (mode === "diff_vol" || mode === "diff_tcur") && Boolean(state.baseScenario);
    cmpBanner.classList.toggle("hidden", !isDiff);
    if (isDiff) {
      const txt = document.getElementById("compare-banner-text");
      if (txt) txt.textContent = `${mode === "diff_vol" ? "Flow Diff (Δ Vol)" : "Time Diff (Δ tCur)"}: ${state.assignedScenario || "Current"} − ${state.baseScenario.label}`;
    }
  }
  renderLegend();
}

function setBasemap(key) {
  state.basemap = key;
  const sel = document.getElementById("basemap-select");
  if (sel) sel.value = key;
  if (!map) return;
  const style = map.getStyle();
  if (!style) {
    map.once("load", () => setBasemap(key));
    return;
  }

  const bm = BASEMAPS[key] || BASEMAPS.positron;
  // Swap only the bottom raster basemap source/layer in place so all model layers
  // (links, arrows, zones, polygons, nodes, connectors, desire lines, selection) stay intact.
  const firstOverlay = (style.layers || []).find(l => l.id !== "basemap");
  const beforeId = firstOverlay ? firstOverlay.id : undefined;

  if (map.getLayer("basemap")) map.removeLayer("basemap");
  if (map.getSource("basemap")) map.removeSource("basemap");
  map.addSource("basemap", {
    type: "raster",
    tiles: bm.tiles,
    tileSize: 256,
    attribution: bm.attribution
  });
  map.addLayer(
    { id: "basemap", type: "raster", source: "basemap" },
    beforeId
  );
  if (map.getLayer("buildings-3d")) {
    map.setPaintProperty("buildings-3d", "fill-extrusion-color", get3DBuildingColorExpr(key));
  }
  setStatus(`Background map: ${bm.label || key}`);
}

async function restoreBackups() {
  if (!confirm("Discard your in-browser edits, tolls, and UE results and reload the server's baseline model?")) return;
  state.overrides = { links: {}, connectors: {}, matrix_cells: {} };
  state.sessionMatrices = {};
  state.selectedLinkIndices.clear();
  state.votSekPerHour = 120.0;
  state.assignedScenario = null;
  state.currentRunMeta = null;
  state.baseScenario = null;
  state.editedSinceApply = false;
  updateCompareBadges();
  const cmpBanner = document.getElementById("compare-banner");
  if (cmpBanner) cmpBanner.classList.add("hidden");
  if (state.colorMode === "diff_vol" || state.colorMode === "diff_tcur") {
    state.colorMode = "vc";
    state.widthMode = "vol";
    document.getElementById("color-mode").value = "vc";
    document.getElementById("width-mode").value = "vol";
  }
  ueState.lastResult = null;
  ueState.hasResult = false;
  ueState.applied = true;
  markSessionDirty(false);
  syncGlobalVoT(120.0);
  await refreshNetworkAndReselect(state.selected?.properties?.feature_type, state.selected?.id);
  syncSelectedMapHighlight();
  populateMatrixSelect();
  toast("Reset browser session to server baseline");
}

function renderBookmarks() {
  const container = document.getElementById("bookmarks-list");
  if (!container) return;
  if (!state.bookmarks.length) {
    container.innerHTML = `<span class="bm-empty">Save a map view or selected object here.</span>`;
    return;
  }
  container.innerHTML = state.bookmarks.map(bm => `
    <span class="pill" data-bm-id="${bm.id}" title="${bm.kind === "view" ? "Jump to saved map view" : `Jump to ${bm.kind} #${bm.target_id}`}">
      <span class="bm-jump">${bm.label}</span>
      <button class="pill-del" data-bm-del="${bm.id}" title="Remove bookmark">&times;</button>
    </span>
  `).join("");

  container.querySelectorAll("[data-bm-id]").forEach(el => {
    el.addEventListener("click", (e) => {
      if (e.target.closest("[data-bm-del]")) return;
      const bm = state.bookmarks.find(b => b.id === el.dataset.bmId);
      if (!bm) return;
      if (bm.kind === "view" && bm.center) {
        map.flyTo({ center: bm.center, zoom: bm.zoom || 12.5, duration: 600 });
        setStatus(`Jumped to bookmark: ${bm.label}`);
      } else if (state.network) {
        let feat = null;
        if (bm.kind === "link") feat = state.network.links.features.find(f => f.properties.link_index === bm.target_id);
        else if (bm.kind === "zone") feat = state.network.zones.features.find(f => f.properties.zone_id === bm.target_id);
        else if (bm.kind === "node") feat = state.network.nodes.features.find(f => f.properties.node_id === bm.target_id);
        else if (bm.kind === "connector") feat = state.network.connectors.features.find(f => f.properties.directed_index === bm.target_id);
        if (feat) selectFeature(feat, true);
        else toast(`Bookmarked ${bm.kind} #${bm.target_id} not found in current model`, true);
      }
    });
  });

  container.querySelectorAll("[data-bm-del]").forEach(btn => {
    btn.addEventListener("click", (e) => {
      e.stopPropagation();
      const id = btn.dataset.bmDel;
      state.bookmarks = state.bookmarks.filter(b => b.id !== id);
      saveSessionBookmarks();
      renderBookmarks();
    });
  });
}

function addViewBookmark() {
  const label = prompt("Bookmark name for current map view:", `View (z${map.getZoom().toFixed(1)})`);
  if (!label || !label.trim()) return;
  const c = map.getCenter();
  state.bookmarks.push({
    id: Math.random().toString(36).slice(2, 10),
    label: label.trim(),
    kind: "view",
    center: [Number(c.lng.toFixed(6)), Number(c.lat.toFixed(6))],
    zoom: Number(map.getZoom().toFixed(2))
  });
  saveSessionBookmarks();
  renderBookmarks();
  toast(`Saved bookmark "${label.trim()}" in browser`);
}

function addSelectedBookmark() {
  if (!state.selected) return toast("Select a Link, Zone, Node, or Connector on the map first", true);
  const p = state.selected.properties;
  let defaultLabel = "";
  let targetId = null;
  if (p.feature_type === "link") {
    defaultLabel = `Link #${p.link_id} (${p.from_node_id}→${p.to_node_id})`;
    targetId = p.link_index;
  } else if (p.feature_type === "zone") {
    defaultLabel = `Zone ${p.zone_id}${p.name ? " " + p.name : ""}`;
    targetId = p.zone_id;
  } else if (p.feature_type === "node") {
    defaultLabel = `Node ${p.node_id}`;
    targetId = p.node_id;
  } else if (p.feature_type === "connector") {
    defaultLabel = `Conn Z${p.zone_id}↔N${p.node_id}`;
    targetId = p.directed_index;
  } else {
    return;
  }
  const label = prompt("Bookmark label:", defaultLabel);
  if (!label || !label.trim()) return;
  state.bookmarks.push({
    id: Math.random().toString(36).slice(2, 10),
    label: label.trim(),
    kind: p.feature_type,
    target_id: targetId
  });
  saveSessionBookmarks();
  renderBookmarks();
  toast(`Bookmarked "${label.trim()}" in browser`);
}

function openModal(id) { document.getElementById(id).classList.remove("hidden"); }
function closeModal(id) { document.getElementById(id).classList.add("hidden"); }

document.addEventListener("DOMContentLoaded", () => {
  initMap();

  document.getElementById("color-mode").addEventListener("change", (e) => setColorMode(e.target.value));
  document.getElementById("width-mode").addEventListener("change", (e) => {
    state.widthMode = e.target.value;
    if (map.getLayer("links-line")) map.setPaintProperty("links-line", "line-width", WIDTH_STYLES[state.widthMode]);
    renderLegend();
  });
  document.getElementById("basemap-select").addEventListener("change", (e) => setBasemap(e.target.value));

  ["lyr-links", "lyr-arrows", "lyr-tolls", "lyr-connectors", "lyr-nodes", "lyr-zones", "lyr-zone-polygons", "lyr-zone-labels"].forEach(id => {
    document.getElementById(id).addEventListener("change", syncLayerVisibility);
  });
  document.getElementById("lyr-desire").addEventListener("change", (e) => {
    if (e.target.checked && (!state.desireData || !state.desireData.features.length)) {
      const defaultCode = state.meta?.metadata?.assigned_demand_matrix_code || state.meta?.matrices?.[0]?.code || "AdjD";
      showDesireLines(defaultCode);
    } else {
      syncLayerVisibility();
      if (!e.target.checked) document.getElementById("desire-banner").classList.add("hidden");
      else if (state.desireData && state.desireData.features.length) document.getElementById("desire-banner").classList.remove("hidden");
    }
  });

  document.getElementById("lyr-buildings-3d").addEventListener("change", (e) => {
    set3DBuildingsVisible(e.target.checked);
    const btn = document.getElementById("btn-toggle-3d");
    if (!e.target.checked && state.is3DMode) {
      state.is3DMode = false;
      if (btn) btn.classList.remove("active-3d");
    }
  });
  document.getElementById("btn-toggle-3d").addEventListener("click", toggle3DView);

  document.getElementById("search-input").addEventListener("input", (e) => handleSearch(e.target.value));
  document.getElementById("btn-fit-bounds").addEventListener("click", fitToNetwork);

  document.getElementById("btn-bm-view").addEventListener("click", addViewBookmark);
  document.getElementById("btn-bm-selected").addEventListener("click", addSelectedBookmark);

  const toggleDock = (side, forceHidden = null) => {
    const dock = document.getElementById(side === "left" ? "sidebar-left" : "sidebar-right");
    const expandBtn = document.getElementById(side === "left" ? "btn-expand-left" : "btn-expand-right");
    if (!dock) return;
    const shouldHide = forceHidden !== null ? forceHidden : !dock.classList.contains("hidden");
    dock.classList.toggle("hidden", shouldHide);
    if (expandBtn) expandBtn.classList.toggle("hidden", !shouldHide);
    setTimeout(() => map && map.resize(), 50);
  };

  document.getElementById("btn-collapse-left")?.addEventListener("click", () => toggleDock("left", true));
  document.getElementById("btn-expand-left")?.addEventListener("click", () => toggleDock("left", false));
  document.getElementById("btn-collapse-right")?.addEventListener("click", () => toggleDock("right", true));
  document.getElementById("btn-expand-right")?.addEventListener("click", () => toggleDock("right", false));

  // Keep MapLibre canvas synced whenever toolbar wraps or docks resize
  const mapContainerEl = document.getElementById("map-container");
  if (mapContainerEl && typeof ResizeObserver !== "undefined") {
    new ResizeObserver(() => {
      if (map) map.resize();
    }).observe(mapContainerEl);
  }

  // Menu actions & editor tabs
  document.querySelectorAll("[data-action]").forEach(el => {
    el.addEventListener("click", () => {
      const act = el.dataset.action;
      if (act === "fit-bounds") fitToNetwork();
      else if (act === "open-links") openLinksModal(false);
      else if (act === "open-matrices") { openModal("modal-matrices"); queryMatrix(); }
      else if (act === "open-ue") openUeModal();
      else if (act === "open-compare") openCompareModal();
      else if (act === "open-about") openModal("modal-about");
      else if (act === "restore-backups") restoreBackups();
      else if (act === "bookmark-view") addViewBookmark();
      else if (act === "bookmark-selected") addSelectedBookmark();
      else if (act === "toggle-left-dock") {
        toggleDock("left");
      } else if (act === "toggle-right-dock") {
        toggleDock("right");
      } else if (act === "toggle-zone-labels") {
        const cb = document.getElementById("lyr-zone-labels");
        cb.checked = !cb.checked;
        syncLayerVisibility();
      } else if (act === "toggle-3d") {
        toggle3DView();
      } else if (act === "toggle-desire") {
        const cb = document.getElementById("lyr-desire");
        cb.checked = !cb.checked;
        cb.dispatchEvent(new Event("change"));
      }
    });
  });

  document.querySelectorAll("[data-open-matrix]").forEach(el => {
    el.addEventListener("click", () => {
      document.getElementById("matrix-select").value = el.dataset.openMatrix;
      openModal("modal-matrices");
      queryMatrix();
    });
  });
  document.querySelectorAll("[data-set-color]").forEach(el => {
    el.addEventListener("click", () => setColorMode(el.dataset.setColor));
  });
  document.querySelectorAll("[data-set-basemap]").forEach(el => {
    el.addEventListener("click", () => setBasemap(el.dataset.setBasemap));
  });

  document.getElementById("btn-clear-desire").addEventListener("click", () => {
    state.desireData = null;
    map.getSource("desire").setData({ type: "FeatureCollection", features: [] });
    document.getElementById("cnt-desire").textContent = "";
    document.getElementById("lyr-desire").checked = false;
    document.getElementById("desire-banner").classList.add("hidden");
  });

  document.getElementById("btn-open-links")?.addEventListener("click", () => openLinksModal(false));
  document.getElementById("btn-save-base")?.addEventListener("click", saveCurrentAsBaseScenario);
  document.getElementById("btn-open-compare")?.addEventListener("click", openCompareModal);
  document.getElementById("btn-cmp-save-base")?.addEventListener("click", saveCurrentAsBaseScenario);
  document.getElementById("btn-cmp-show-vol")?.addEventListener("click", () => showMapDiffMode("diff_vol"));
  document.getElementById("btn-cmp-show-tcur")?.addEventListener("click", () => showMapDiffMode("diff_tcur"));
  document.getElementById("btn-cmp-export")?.addEventListener("click", exportComparisonCsv);
  document.getElementById("btn-cmp-clear-base")?.addEventListener("click", clearBaseScenario);
  document.getElementById("btn-cmp-map-vol")?.addEventListener("click", () => showMapDiffMode("diff_vol"));
  document.getElementById("btn-cmp-map-time")?.addEventListener("click", () => showMapDiffMode("diff_tcur"));
  document.getElementById("btn-cmp-map-summary")?.addEventListener("click", openCompareModal);
  document.getElementById("btn-cmp-map-exit")?.addEventListener("click", exitMapDiffMode);
  document.getElementById("cmp-subset-mode")?.addEventListener("change", renderCompareModal);
  document.getElementById("cmp-sort-by")?.addEventListener("change", renderCompareModal);
  document.getElementById("cmp-link-search")?.addEventListener("input", renderCompareModal);
  document.getElementById("cmp-changed-only")?.addEventListener("change", renderCompareModal);
  document.getElementById("cmp-links-tbody")?.addEventListener("click", (e) => {
    const locBtn = e.target.closest("[data-cmp-locate]");
    if (locBtn) {
      const feat = getLinkByIndex(Number(locBtn.dataset.cmpLocate));
      if (feat) {
        closeModal("modal-compare");
        selectFeature(feat, true);
      }
    }
  });
  document.getElementById("btn-sel-edit-links")?.addEventListener("click", () => openLinksModal(true));
  document.getElementById("btn-sel-add-opp")?.addEventListener("click", addOppositeDirectionsToSelection);
  document.getElementById("btn-sel-clear")?.addEventListener("click", clearLinkSelection);

  document.getElementById("links-vot")?.addEventListener("change", (e) => syncGlobalVoT(e.target.value, "links-vot"));
  document.getElementById("ue-vot")?.addEventListener("change", (e) => syncGlobalVoT(e.target.value, "ue-vot"));
  document.getElementById("links-filter-mode")?.addEventListener("change", renderLinksTable);
  document.getElementById("links-filter-type")?.addEventListener("change", renderLinksTable);
  document.getElementById("links-search")?.addEventListener("input", renderLinksTable);

  document.getElementById("btn-bulk-set-toll")?.addEventListener("click", () => applyBulkTollAction("fixed"));
  document.getElementById("btn-bulk-set-km")?.addEventListener("click", () => applyBulkTollAction("km"));
  document.getElementById("btn-bulk-zero-toll")?.addEventListener("click", () => applyBulkTollAction("zero"));
  document.getElementById("btn-links-clear-all-tolls")?.addEventListener("click", () => applyBulkTollAction("clear_all"));
  document.getElementById("btn-links-add-opp")?.addEventListener("click", addOppositeDirectionsToSelection);
  document.getElementById("btn-links-clear-sel")?.addEventListener("click", clearLinkSelection);
  document.getElementById("btn-links-import")?.addEventListener("click", () => {
    const inp = document.getElementById("links-import-file");
    if (inp) { inp.value = ""; inp.click(); }
  });
  document.getElementById("links-import-file")?.addEventListener("change", (e) => {
    const file = e.target.files?.[0];
    if (file) importLinksCsvFile(file);
  });
  document.getElementById("btn-links-export")?.addEventListener("click", exportLinksCsv);
  document.getElementById("btn-links-select-vis")?.addEventListener("click", () => {
    for (const f of getFilteredLinks()) state.selectedLinkIndices.add(f.properties.link_index);
    syncSelectedMapHighlight();
    renderLinksTable();
  });
  document.getElementById("links-check-all")?.addEventListener("change", (e) => {
    const checked = e.target.checked;
    for (const f of getFilteredLinks()) {
      if (checked) state.selectedLinkIndices.add(f.properties.link_index);
      else state.selectedLinkIndices.delete(f.properties.link_index);
    }
    syncSelectedMapHighlight();
    renderLinksTable();
  });

  // Event delegation for Links table checkboxes, locate button, and inline parameter edits
  const linksTbody = document.getElementById("links-tbody");
  linksTbody.addEventListener("click", (e) => {
    const locBtn = e.target.closest("[data-locate-lidx]");
    if (locBtn) {
      const feat = getLinkByIndex(Number(locBtn.dataset.locateLidx));
      if (feat) {
        closeModal("modal-links");
        selectFeature(feat, true);
      }
    }
  });
  linksTbody.addEventListener("change", (e) => {
    const cb = e.target.closest(".link-row-cb");
    if (cb) {
      const lidx = Number(cb.dataset.lidx);
      if (cb.checked) state.selectedLinkIndices.add(lidx);
      else state.selectedLinkIndices.delete(lidx);
      syncSelectedMapHighlight();
      const tr = cb.closest("tr");
      if (tr) tr.classList.toggle("is-selected", cb.checked);
      const selCount = state.selectedLinkIndices.size;
      const bulkLbl = document.getElementById("links-bulk-label");
      if (bulkLbl) bulkLbl.textContent = `${selCount} link${selCount === 1 ? "" : "s"} selected`;
      return;
    }
    const inp = e.target.closest(".link-num-in");
    if (inp) {
      const lidx = Number(inp.dataset.lidx);
      const field = inp.dataset.field;
      const val = parseFloat(inp.value);
      if (!Number.isFinite(val)) return;
      const updated = updateLinkSessionField(lidx, { [field]: val });
      if (!updated) {
        toast(`Invalid value for ${field}`, true);
        renderLinksTable();
        return;
      }
      const p = updated.properties;
      const tr = inp.closest("tr");
      if (tr) {
        const toll = Number(p.toll_sek) || 0;
        const tToll = tollTimeMin(toll);
        const tgen = Number(p.tcur_prt_min) + tToll;
        const rev = toll * Number(p.assigned_vol_prt || 0);
        tr.classList.toggle("is-tolled", toll > 0);
        if (field === "toll_sek") inp.classList.toggle("has-toll", toll > 0);
        const cToll = tr.querySelector('[data-cell="toll_min"]');
        const cTcur = tr.querySelector('[data-cell="tcur"]');
        const cTgen = tr.querySelector('[data-cell="tgen"]');
        const cRev = tr.querySelector('[data-cell="rev"]');
        if (cToll) cToll.textContent = tToll > 0 ? "+" + tToll.toFixed(2) : "0.00";
        if (cTcur) cTcur.textContent = Number(p.tcur_prt_min).toFixed(2);
        if (cTgen) cTgen.textContent = tgen.toFixed(2);
        if (cRev) cRev.textContent = rev > 0 ? rev.toFixed(1) : "—";
      }
      // Refresh summary stats strip without losing focus
      const allFeats = state.network.links.features;
      let tolledCount = 0, tolledKm = 0, totalRev = 0;
      for (const f of allFeats) {
        const fp = f.properties;
        const t = Number(fp.toll_sek) || 0;
        if (t > 0) {
          tolledCount++;
          tolledKm += Number(fp.length_m || 0) / 1000.0;
          totalRev += t * Number(fp.assigned_vol_prt || 0);
        }
      }
      const statsEl = document.getElementById("links-stats");
      if (statsEl) {
        statsEl.innerHTML = `
          <span>Showing: <strong>${linksTbody.querySelectorAll("tr[data-lidx]").length}</strong> / ${allFeats.length}</span>
          <span>Selected: <strong>${state.selectedLinkIndices.size}</strong></span>
          <span>Tolled (p<sub>a</sub> &gt; 0): <strong>${tolledCount}</strong> (${tolledKm.toFixed(2)} km)</span>
          <span>Est. Toll Revenue: <strong>${fmtNum(totalRev, 1)} SEK</strong></span>
          <span>Global VoT: <strong>${state.votSekPerHour} SEK/h</strong></span>
        `;
      }
    }
  });

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      const openModals = document.querySelectorAll(".modal:not(.hidden)");
      if (openModals.length) {
        openModals.forEach(m => {
          if (m.id === "modal-ue") closeUeModal();
          else closeModal(m.id);
        });
      } else if (state.selectedLinkIndices.size > 0) {
        clearLinkSelection();
      }
    }
  });

  document.getElementById("btn-open-matrices")?.addEventListener("click", () => {
    openModal("modal-matrices");
    queryMatrix();
  });
  document.getElementById("btn-open-ue")?.addEventListener("click", openUeModal);
  document.getElementById("btn-cmp-open-ue")?.addEventListener("click", () => {
    closeModal("modal-compare");
    openUeModal();
  });
  document.getElementById("btn-ue-close")?.addEventListener("click", closeUeModal);
  document.getElementById("ue-matrix")?.addEventListener("change", syncUeDefaultCFactor);
  document.getElementById("ue-include-trucks")?.addEventListener("change", syncUeTruckControl);
  document.getElementById("ue-elastic")?.addEventListener("change", syncUeElasticControls);
  document.getElementById("btn-ue-run")?.addEventListener("click", runUserEquilibrium);
  document.getElementById("btn-ue-stop")?.addEventListener("click", () => {
    if (ueState.abortCtrl) ueState.abortCtrl.abort();
  });
  document.getElementById("btn-ue-apply")?.addEventListener("click", applyUeAndExit);
  document.getElementById("btn-ue-export")?.addEventListener("click", exportUeLogCsv);

  document.getElementById("btn-matrix-refresh")?.addEventListener("click", queryMatrix);
  document.getElementById("matrix-select")?.addEventListener("change", queryMatrix);
  document.getElementById("btn-matrix-export")?.addEventListener("click", exportCurrentMatrixCsv);

  document.getElementById("btn-restore-backups")?.addEventListener("click", restoreBackups);

  document.querySelectorAll("[data-close]").forEach(btn => {
    btn.addEventListener("click", () => closeModal(btn.dataset.close));
  });
});
