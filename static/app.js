/* 书刊拼版折手系统前端（原生 JS，无框架） */
"use strict";

const $ = (id) => document.getElementById(id);
const SVG_NS = "http://www.w3.org/2000/svg";

let PRESETS = null;
let RESULT = null;
let PLAN = null;
let PARAMS = null;
const UI = {
  sig: 0,
  side: "A",
  view: "plate",
  foldT: 0,
  playing: false,
  raf: 0,
};

const SIDE_LABEL = { A: "正面 / 正版", B: "反面 / 反版" };
const HEAD_LABEL = { top: "天头朝上", right: "头朝右", bottom: "天头朝下", left: "头朝左" };

/* 各模板在印版坐标中的折痕标注（仅用于二维印版示意；折叠模拟使用 fold 操作） */
const PLATE_FOLD_LABELS = {
  "cross-16": {
    x: { 0: "第3折", 1: "第1折", 2: "第3折" },
    y: { 0: "第2折" },
  },
  "cross-8": { x: { 0: "第1折" }, y: { 0: "第2折" } },
  "cross-4": { x: { 0: "对折" }, y: {} },
  "parallel-16": {
    x: { 0: "第3折", 1: "第2折", 2: "第1折" },
    y: { 0: "书脊成型折" },
  },
  "parallel-8": { x: { 0: "折痕", 1: "折痕", 2: "折痕" }, y: {} },
};

init().catch((err) => showError(String(err && err.message ? err.message : err)));

async function init() {
  const resp = await fetch("/api/presets");
  const data = await resp.json();
  if (!data.ok) throw new Error(data.error || "预设加载失败");
  PRESETS = data.presets;
  populatePresetSelects();
  bindEvents();
  await generatePlan();
}

function populatePresetSelects() {
  const formatSel = $("formatPreset");
  formatSel.innerHTML = "";
  Object.entries(PRESETS.formats).forEach(([key, item]) => {
    const opt = document.createElement("option");
    opt.value = key;
    opt.textContent = item.name;
    formatSel.appendChild(opt);
  });
  formatSel.value = "da16";

  const sheetSel = $("sheetPreset");
  sheetSel.innerHTML = "";
  Object.entries(PRESETS.sheets).forEach(([key, item]) => {
    const opt = document.createElement("option");
    opt.value = key;
    opt.textContent = item.name;
    sheetSel.appendChild(opt);
  });
  sheetSel.value = "dui_da_horizontal";

  const stockSel = $("paperStock");
  stockSel.innerHTML = "";
  Object.entries(PRESETS.papers).forEach(([key, item]) => {
    const opt = document.createElement("option");
    opt.value = key;
    opt.textContent = item.name;
    stockSel.appendChild(opt);
  });
  stockSel.value = "80";
  syncPresetFields();
}

function bindEvents() {
  $("jobForm").addEventListener("submit", (e) => {
    e.preventDefault();
    generatePlan();
  });
  $("resetBtn").addEventListener("click", () => {
    applyParamsToForm(PRESETS.defaults);
    generatePlan();
  });

  $("formatPreset").addEventListener("change", syncPresetFields);
  $("sheetPreset").addEventListener("change", syncPresetFields);
  $("paperStock").addEventListener("change", syncPresetFields);

  document.querySelectorAll("#viewTabs button").forEach((btn) => {
    btn.addEventListener("click", () => {
      UI.view = btn.dataset.view;
      document.querySelectorAll("#viewTabs button").forEach((b) => b.classList.toggle("active", b === btn));
      renderCurrentView();
    });
  });
  document.querySelectorAll("#sideTabs button").forEach((btn) => {
    btn.addEventListener("click", () => {
      UI.side = btn.dataset.side;
      document.querySelectorAll("#sideTabs button").forEach((b) => b.classList.toggle("active", b === btn));
      drawPlate();
      drawFold();
      renderTable();
    });
  });
  $("signatureSelect").addEventListener("change", (e) => {
    UI.sig = Number(e.target.value);
    UI.foldT = 0;
    stopPlay();
    renderSignatureStrip();
    renderCurrentView();
  });

  $("foldReset").addEventListener("click", () => {
    stopPlay();
    UI.foldT = 0;
    syncFoldControls();
    drawFold();
  });
  $("foldPrev").addEventListener("click", () => stepFold(-1));
  $("foldNext").addEventListener("click", () => stepFold(1));
  $("foldPlay").addEventListener("click", togglePlay);
  $("foldRange").addEventListener("input", (e) => {
    stopPlay();
    UI.foldT = Number(e.target.value);
    updateFoldStepText();
    drawFold();
  });
}

function num(id) {
  const el = $(id);
  const v = parseFloat(el.value);
  return Number.isFinite(v) ? v : null;
}

function syncPresetFields() {
  const fk = $("formatPreset").value;
  const f = PRESETS.formats[fk];
  if (f && f.width) {
    $("pageWidth").value = f.width;
    $("pageHeight").value = f.height;
  }
  const sk = $("sheetPreset").value;
  const s = PRESETS.sheets[sk];
  if (s && s.width) {
    $("sheetWidth").value = s.width;
    $("sheetHeight").value = s.height;
  }
  const pk = $("paperStock").value;
  const paper = PRESETS.papers[pk];
  if (paper) {
    $("paperGsm").value = paper.gsm;
    $("paperThickness").value = paper.thickness;
  }
}

function applyParamsToForm(p) {
  $("formatPreset").value = p.formatPreset || "custom";
  $("pageWidth").value = p.pageWidth;
  $("pageHeight").value = p.pageHeight;
  $("pageCount").value = p.pageCount;
  $("sheetPreset").value = p.sheetPreset || "custom";
  $("sheetWidth").value = p.sheetWidth;
  $("sheetHeight").value = p.sheetHeight;
  document.querySelector(`input[name="binding"][value="${p.binding}"]`).checked = true;
  document.querySelector(`input[name="fold"][value="${p.fold}"]`).checked = true;
  $("signaturePages").value = String(p.signaturePages ?? "auto");
  $("paperStock").value = p.paperStock || "80";
  $("paperGsm").value = p.paperGsm;
  $("paperThickness").value = p.paperThickness;
  $("creepEnabled").checked = !!p.creepEnabled;
  $("creepMethod").value = p.creepMethod || "caliper";
  $("creepMaxMm").value = p.creepMaxMm || "";
  $("bleed").value = p.bleed;
  $("gripper").value = p.gripper;
  $("tail").value = p.tail;
  $("sideGuide").value = p.sideGuide;
  $("millBack").value = p.millBack;
  $("padBlanks").checked = !!p.padBlanks;
}

function collectParams() {
  const maxCreep = $("creepMaxMm").value.trim();
  return {
    formatPreset: $("formatPreset").value,
    pageWidth: num("pageWidth"),
    pageHeight: num("pageHeight"),
    pageCount: Number($("pageCount").value || 1),
    sheetPreset: $("sheetPreset").value,
    sheetWidth: num("sheetWidth"),
    sheetHeight: num("sheetHeight"),
    binding: document.querySelector('input[name="binding"]:checked').value,
    fold: document.querySelector('input[name="fold"]:checked').value,
    signaturePages: $("signaturePages").value === "auto" ? "auto" : Number($("signaturePages").value),
    paperStock: $("paperStock").value,
    paperGsm: num("paperGsm"),
    paperThickness: num("paperThickness"),
    creepEnabled: $("creepEnabled").checked,
    creepMethod: $("creepMethod").value,
    creepMaxMm: maxCreep === "" ? null : Number(maxCreep),
    bleed: num("bleed"),
    gripper: num("gripper"),
    tail: num("tail"),
    sideGuide: num("sideGuide"),
    millBack: num("millBack"),
    padBlanks: $("padBlanks").checked,
  };
}

function showError(message) {
  const box = $("errorBox");
  box.textContent = message;
  box.classList.add("show");
}

function clearError() {
  const box = $("errorBox");
  box.textContent = "";
  box.classList.remove("show");
}

async function generatePlan() {
  clearError();
  const btn = $("generateBtn");
  btn.disabled = true;
  btn.textContent = "计算中…";
  try {
    const resp = await fetch("/api/plan", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(collectParams()),
    });
    const data = await resp.json();
    if (!resp.ok || !data.ok) {
      showError(data.error || `请求失败（HTTP ${resp.status}）`);
      return;
    }
    RESULT = data;
    PARAMS = data.params;
    PLAN = data.job;
    UI.sig = 0;
    UI.foldT = 0;
    stopPlay();
    renderAll();
  } catch (err) {
    showError(`无法连接本地服务：${err.message}。请确认已运行 python3 server.py。`);
  } finally {
    btn.disabled = false;
    btn.textContent = "生成拼版方案";
  }
}

function currentSignature() {
  return PLAN.signatures[UI.sig] || PLAN.signatures[0];
}

function renderAll() {
  renderSummary();
  renderChecks();
  renderSuggestions();
  renderSignatureStrip();
  renderSignatureSelect();
  renderCurrentView();
}

function renderSummary() {
  const creep = PLAN.creep;
  const allFit = PLAN.signatures.every((s) => s.geometry.fits);
  const fmt = PRESETS.formats[PARAMS.formatPreset];
  const bindingText = PARAMS.binding === "saddle" ? "骑马订 · 套帖" : "无线胶订 · 叠帖";
  const foldText = PARAMS.fold === "cross" ? "垂直交叉折" : "平行 / 风琴折";
  const cards = [
    { label: "成品开本", value: `${fmt ? "" : ""}${PARAMS.pageWidth}×${PARAMS.pageHeight}`, sub: fmt ? fmt.name : "自定义" },
    { label: "总页数", value: PLAN.totalPages, sub: `内容 ${PLAN.contentPages}P${PLAN.blankPages ? `，补白 ${PLAN.blankPages}P` : ""}` },
    { label: "帖数 / 印张", value: PLAN.signatureCount, sub: `拆帖：${PLAN.chunks.join(" + ")}P` },
    { label: "装订 / 折法", value: bindingText, sub: foldText },
    {
      label: "最大爬移补偿",
      value: creep.enabled ? `${creep.maxMm} mm` : "关闭",
      sub: creep.enabled ? creep.formula : "胶订不做骑马订套帖爬移",
    },
    {
      label: "纸幅校验",
      value: allFit ? "可上机" : "尺寸不足",
      sub: allFit ? `上机纸 ${PARAMS.sheetWidth}×${PARAMS.sheetHeight}mm` : "见校验与每帖警告",
    },
  ];
  $("summaryGrid").innerHTML = cards
    .map(
      (c) => `<div class="stat"><div class="label">${c.label}</div><div class="value">${c.value}</div><div class="sub">${c.sub}</div></div>`
    )
    .join("");

  const creepBox = $("creepBox");
  if (creep.enabled && creep.signatures.length) {
    creepBox.innerHTML = creep.signatures
      .map((s) => `<div class="creep-item"><div class="label">${s.role} · ${s.index + 1}/${creep.signatures.length}</div><b>${s.shiftMm.toFixed(2)} mm</b><div class="hint">${s.direction}</div></div>`)
      .join("");
  } else {
    creepBox.innerHTML = "";
  }
}

function renderChecks() {
  const list = $("checkList");
  list.innerHTML = PLAN.checks
    .map((c) => {
      const cls = c.ok ? "ok" : "bad";
      const icon = c.ok ? "✓" : "!";
      return `<li class="check-item"><span class="check-icon ${cls}">${icon}</span><div><strong>${c.label}</strong><div class="detail">${c.detail || ""}</div></div></li>`;
    })
    .join("");
  const warnings = [];
  PLAN.signatures.forEach((s) => s.warnings.forEach((w) => warnings.push(`[${s.id}] ${w}`)));
  PLAN.creep.warnings.forEach((w) => warnings.push(w));
  if (warnings.length) {
    const li = document.createElement("li");
    li.className = "check-item";
    li.innerHTML = `<span class="check-icon warn">!</span><div><strong>工艺提示 / 警告</strong><div class="detail">${warnings.map(escapeHtml).join("<br>")}</div></div>`;
    list.appendChild(li);
  }
}

function renderSuggestions() {
  const box = $("suggestionBox");
  box.innerHTML = (PLAN.suggestions || [])
    .map((s) => `<div class="note-box">${escapeHtml(s)}</div>`)
    .join("");
}

function renderSignatureStrip() {
  const strip = $("signatureStrip");
  strip.innerHTML = "";
  PLAN.signatures.forEach((s, i) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "sig-chip" + (i === UI.sig ? " active" : "");
    btn.innerHTML = `<div class="top"><span>${s.id} · ${s.size}P</span><span class="role">${s.role}</span></div>
      <div class="pages"><span class="dot ${s.geometry.fits ? "ok" : "bad"}"></span>${escapeHtml(s.pageLabel)}</div>
      <div class="pages">${escapeHtml(s.templateName)}</div>`;
    btn.addEventListener("click", () => {
      UI.sig = i;
      UI.foldT = 0;
      stopPlay();
      $("signatureSelect").value = String(i);
      renderSignatureStrip();
      renderCurrentView();
    });
    strip.appendChild(btn);
  });
}

function renderSignatureSelect() {
  const sel = $("signatureSelect");
  sel.innerHTML = "";
  PLAN.signatures.forEach((s, i) => {
    const opt = document.createElement("option");
    opt.value = String(i);
    opt.textContent = `${s.id} ${s.role} ${s.size}P｜${s.pageLabel}`;
    sel.appendChild(opt);
  });
  sel.value = String(UI.sig);
}

function renderCurrentView() {
  $("plateView").hidden = UI.view !== "plate";
  $("foldView").hidden = UI.view !== "fold";
  $("tableView").hidden = UI.view !== "table";
  drawPlate();
  drawFold();
  renderTable();
  const range = $("foldRange");
  if (PLAN) range.max = String(currentSignature().fold.length);
  syncFoldControls();
}

function svgEl(tag, attrs = {}, parent = null) {
  const node = document.createElementNS(SVG_NS, tag);
  Object.entries(attrs).forEach(([k, v]) => {
    if (v === null || v === undefined) return;
    if (k === "text") node.textContent = v;
    else node.setAttribute(k, String(v));
  });
  if (parent) parent.appendChild(node);
  return node;
}

function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, (ch) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[ch]));
}

function drawPlate() {
  const svg = $("plateSvg");
  if (!PLAN) return;
  svg.replaceChildren();
  const sig = currentSignature();
  const W = PARAMS.sheetWidth;
  const H = PARAMS.sheetHeight;
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  svg.setAttribute("preserveAspectRatio", "xMidYMid meet");

  const defs = svgEl("defs", {}, svg);
  const marker = svgEl("marker", {
    id: "creepArrow", markerWidth: 8, markerHeight: 8, refX: 6, refY: 3,
    orient: "auto", markerUnits: "strokeWidth",
  }, defs);
  svgEl("path", { d: "M0,0 L6,3 L0,6 Z", fill: "#0f766e" }, marker);

  svgEl("rect", { x: 0, y: 0, width: W, height: H, fill: "#fbf7ea", stroke: "#1f2933", "stroke-width": 0.8 }, svg);

  // 叼口区与拉规
  const g = PARAMS.gripper;
  svgEl("rect", { x: 0, y: H - g, width: W, height: g, fill: "rgba(31,41,51,0.07)" }, svg);
  svgEl("line", { x1: 0, y1: H - g, x2: W, y2: H - g, stroke: "#1f2933", "stroke-width": 0.5, "stroke-dasharray": "4 2" }, svg);
  svgEl("text", { x: W / 2, y: H - g / 2 + 2.5, "text-anchor": "middle", "font-size": 7, "font-weight": 700, fill: "#475467", text: `叼口（${g.toFixed(1)}mm）` }, svg);
  svgEl("text", { x: 5, y: 9, "font-size": 5.5, fill: "#667085", text: `拖梢/上边 ${PARAMS.tail}mm` }, svg);

  const guideX = UI.side === "A" ? W - 7 : 0;
  svgEl("rect", { x: guideX, y: H * 0.43, width: 7, height: 26, fill: "#111827" }, svg);
  const guideText = svgEl("text", {
    x: UI.side === "A" ? W - 3.5 : 3.5, y: H * 0.43 + 13,
    "text-anchor": "middle", "font-size": 6.5, "font-weight": 800, fill: "#ffffff",
    transform: `rotate(90 ${UI.side === "A" ? W - 3.5 : 3.5} ${H * 0.43 + 13})`,
  }, svg);
  guideText.textContent = "拉规";

  drawPlateFoldLines(svg, sig);

  const placements = sig.plates[UI.side];
  placements.forEach((pl) => drawPlatePlacement(svg, pl, sig));

  // 角线
  const cl = 12;
  [[0, 0, 1, 1], [W, 0, -1, 1], [0, H, 1, -1], [W, H, -1, -1]].forEach(([x, y, sx, sy]) => {
    svgEl("path", {
      d: `M${x + sx * cl},${y} L${x},${y} L${x},${y + sy * cl}`,
      fill: "none", stroke: "#1f2933", "stroke-width": 0.5,
    }, svg);
  });
}

function drawPlateFoldLines(svg, sig) {
  const labels = PLATE_FOLD_LABELS[sig.templateId] || { x: {}, y: {} };
  const cellMap = sig.cellMap;
  const rows = sig.geometry && sig.geometry ? sig.fold.length : 0;
  const cols = sig.templateId ? currentSignature().plates.A.length : 0;
  void rows; void cols;
  const first = cellMap["0,0"];
  const lastRow = currentSignature().size === 4 && sig.templateId === "cross-4" ? 0 : (sig.fold.length >= 2 ? Math.max(...Object.keys(cellMap).map((k) => Number(k.split(",")[1]))) : 0);
  const yTop = first.y;
  const yBottom = cellMap[`0,${lastRow}`].y + cellMap[`0,${lastRow}`].h;

  const gapX = sig.geometry.gapX || [];
  const gapY = sig.geometry.gapY || [];
  const colsN = Math.max(...Object.keys(cellMap).map((k) => Number(k.split(",")[0]))) + 1;
  for (let c = 0; c < colsN - 1; c++) {
    const cell = cellMap[`${c},0`];
    const gap = gapX[c] ?? 0;
    const x = cell.x + cell.w + gap / 2;
    svgEl("line", { x1: x, y1: yTop - 2, x2: x, y2: yBottom + 2, stroke: "#b91c1c", "stroke-width": 0.35, "stroke-dasharray": "3 2", opacity: 0.75 }, svg);
    const label = labels.x?.[c];
    if (label) {
      const t = svgEl("text", { x: x + 1.2, y: yTop - 3.5, "font-size": 4.6, fill: "#b91c1c", "font-weight": 700 }, svg);
      t.textContent = label;
    }
  }
  const rowsN = Math.max(...Object.keys(cellMap).map((k) => Number(k.split(",")[1]))) + 1;
  for (let r = 0; r < rowsN - 1; r++) {
    const cell = cellMap[`0,${r}`];
    const gap = gapY[r] ?? 0;
    const y = cell.y + cell.h + gap / 2;
    svgEl("line", { x1: first.x - 2, y1: y, x2: cellMap[`${colsN - 1},${r}`].x + cellMap[`${colsN - 1},${r}`].w + 2, y2: y, stroke: "#b91c1c", "stroke-width": 0.35, "stroke-dasharray": "3 2", opacity: 0.75 }, svg);
    const label = labels.y?.[r];
    if (label) {
      const t = svgEl("text", { x: first.x + 2, y: y - 1.2, "font-size": 4.6, fill: "#b91c1c", "font-weight": 700 }, svg);
      t.textContent = label;
    }
  }
}

function drawPlatePlacement(svg, pl) {
  const baseCx = pl.x + pl.width / 2;
  const baseCy = pl.y + pl.height / 2;
  const cx = baseCx + (pl.contentOffsetX || 0);
  const cy = baseCy + (pl.contentOffsetY || 0);
  const color = UI.side === "A" ? "#174a7c" : "#0f766e";

  if ((pl.contentOffsetX || pl.contentOffsetY)) {
    svgEl("line", {
      x1: baseCx, y1: baseCy, x2: cx, y2: cy,
      stroke: "#0f766e", "stroke-width": 0.7, "marker-end": "url(#creepArrow)",
    }, svg);
  }

  const g = svgEl("g", { transform: `translate(${cx} ${cy}) rotate(${pl.rotation})` }, svg);
  svgEl("rect", {
    x: -pl.width / 2, y: -pl.height / 2, width: pl.width, height: pl.height,
    rx: 2.2, fill: pl.blank ? "#fff7ed" : (UI.side === "A" ? "#e9f0f8" : "#e7f5f2"),
    stroke: color, "stroke-width": 0.55,
  }, g);

  // 天头标记：随页面旋转，指示成品头脚方向。
  svgEl("path", {
    d: `M0,${-pl.height / 2 + 1.5} L-5,${-pl.height / 2 + 9} L5,${-pl.height / 2 + 9} Z`,
    fill: "#b91c1c", opacity: 0.9,
  }, g);

  const digits = String(pl.page).length;
  const fs = Math.min(pl.width, pl.height) * (pl.blank ? 0.28 : digits >= 3 ? 0.27 : digits === 2 ? 0.34 : 0.43);
  const txt = svgEl("text", {
    x: 0, y: pl.blank ? -2 : 1,
    "text-anchor": "middle", "dominant-baseline": "central",
    "font-size": fs, "font-weight": 850, fill: pl.blank ? "#b45309" : "#102a43",
  }, g);
  txt.textContent = pl.blank ? "空" : String(pl.page);

  const qtxt = svgEl("text", {
    x: 0, y: pl.height / 2 - 7,
    "text-anchor": "middle", "dominant-baseline": "central",
    "font-size": Math.max(4.2, Math.min(pl.width, pl.height) * 0.075),
    fill: "#667085", "font-weight": 700,
  }, g);
  qtxt.textContent = `帖内 ${pl.q} · ${HEAD_LABEL[pl.headDirection] || ""}`;
}

function renderTable() {
  const tbody = $("placementTable").querySelector("tbody");
  if (!PLAN) return;
  const sig = currentSignature();
  const rows = [];
  ["A", "B"].forEach((side) => {
    sig.plates[side].forEach((p) => rows.push({ ...p, side }));
  });
  rows.sort((a, b) => a.page - b.page || a.q - b.q);
  tbody.innerHTML = rows
    .map((p) => `<tr>
      <td><strong>${p.page}</strong>${p.blank ? ' <span class="tag blank">空白</span>' : ""}</td>
      <td><span class="tag ${p.side.toLowerCase()}">${SIDE_LABEL[p.side]}</span></td>
      <td>${p.q}</td><td>${p.col}</td><td>${p.row}</td>
      <td>${p.x.toFixed(1)}</td><td>${p.y.toFixed(1)}</td>
      <td>${p.width.toFixed(1)}</td><td>${p.height.toFixed(1)}</td>
      <td>${p.rotation}°</td><td>${HEAD_LABEL[p.headDirection] || p.headDirection}</td>
      <td>${(p.contentOffsetX || 0).toFixed(2)} / ${(p.contentOffsetY || 0).toFixed(2)}</td>
    </tr>`)
    .join("");
}

/* ---------------- 折叠模拟 ---------------- */

function clamp(v, min, max) { return Math.max(min, Math.min(max, v)); }

function buildFoldCells(sig, side) {
  return sig.plates[side].map((pl) => ({
    pl,
    gc: pl.col,
    gr: pl.row,
    events: [],
  }));
}

function foldEventsFor(sig, cells) {
  sig.fold.forEach((op) => {
    cells.forEach((cell) => {
      let moves = false;
      if (op.axis === "x") {
        const center = cell.gc + 0.5;
        moves = (op.move === "high" && center > op.line) || (op.move === "low" && center < op.line);
        if (moves) cell.gc = 2 * op.line - 1 - cell.gc;
      } else {
        const center = cell.gr + 0.5;
        moves = (op.move === "high" && center > op.line) || (op.move === "low" && center < op.line);
        if (moves) cell.gr = 2 * op.line - 1 - cell.gr;
      }
      cell.events.push({ moves, op });
    });
  });
  return cells;
}

function drawFold() {
  const svg = $("foldSvg");
  if (!PLAN) return;
  svg.replaceChildren();
  const sig = currentSignature();
  const N = sig.fold.length;
  UI.foldT = clamp(UI.foldT, 0, N);
  $("foldRange").max = String(N);
  $("foldRange").value = String(UI.foldT);
  updateFoldStepText();

  const sample = sig.plates[UI.side][0];
  const cw = 150;
  const ch = cw * sample.height / sample.width;
  const padX = 90;
  const padY = 78;
  const W = padX * 2 + sig.cols * cw;
  const H = padY * 2 + sig.rows * ch + 40;
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  svgEl("rect", { x: 0, y: 0, width: W, height: H, fill: "#fbf7ea", rx: 10 }, svg);

  const cells = foldEventsFor(sig, buildFoldCells(sig, UI.side));
  const t = UI.foldT;
  const activeIndex = Math.min(N - 1, Math.floor(t));

  // 折痕线
  sig.fold.forEach((op, i) => {
    const active = i === activeIndex && t > i && t < i + 1;
    if (op.axis === "x") {
      const x = padX + op.line * cw;
      svgEl("line", {
        x1: x, y1: padY - 18, x2: x, y2: padY + sig.rows * ch + 18,
        stroke: active ? "#b91c1c" : "#94a3b8", "stroke-width": active ? 2.2 : 1.1,
        "stroke-dasharray": "8 6", opacity: active ? 1 : 0.65,
      }, svg);
      const tx = svgEl("text", { x: x + 5, y: padY - 24, "font-size": 15, "font-weight": 800, fill: active ? "#b91c1c" : "#64748b" }, svg);
      tx.textContent = op.name.split("：")[0];
    } else {
      const y = padY + op.line * ch;
      svgEl("line", {
        x1: padX - 18, y1: y, x2: padX + sig.cols * cw + 18, y2: y,
        stroke: active ? "#b91c1c" : "#94a3b8", "stroke-width": active ? 2.2 : 1.1,
        "stroke-dasharray": "8 6", opacity: active ? 1 : 0.65,
      }, svg);
      const tx = svgEl("text", { x: padX - 12, y: y - 8, "font-size": 15, "font-weight": 800, fill: active ? "#b91c1c" : "#64748b", "text-anchor": "end" }, svg);
      tx.textContent = op.name.split("：")[0];
    }
  });

  // 单元格运动；当前正在折叠的半张纸最后绘制，保证翻折层在视觉上层。
  const activeI = t > 0 && t < N ? Math.floor(t) : -1;
  const activeP = activeI >= 0 ? t - activeI : 0;
  const isActiveMoving = (cell) =>
    activeI >= 0 && activeP > 0 && activeP < 1 && !!cell.events[activeI]?.moves;
  const orderedCells = [...cells].sort((a, b) => Number(isActiveMoving(a)) - Number(isActiveMoving(b)));
  orderedCells.forEach((cell) => {
    const pl = cell.pl;
    let cx = padX + (pl.col + 0.5) * cw;
    let cy = padY + (pl.row + 0.5) * ch;
    let scale = 1;
    cell.events.forEach((ev, i) => {
      const p = clamp(t - i, 0, 1);
      if (!ev.moves) return;
      if (ev.op.axis === "x") {
        const lineX = padX + ev.op.line * cw;
        const startX = cx;
        cx = lineX + (startX - lineX) * Math.cos(Math.PI * p);
        if (p > 0 && p < 1) scale = Math.max(0.06, Math.abs(Math.cos(Math.PI * p)));
      } else {
        const lineY = padY + ev.op.line * ch;
        const startY = cy;
        cy = lineY + (startY - lineY) * Math.cos(Math.PI * p);
        if (p > 0 && p < 1) scale = Math.max(0.06, Math.abs(Math.cos(Math.PI * p)));
      }
    });

    const g = svgEl("g", { transform: `translate(${cx} ${cy}) scale(${scale}) rotate(${pl.rotation})` }, svg);
    svgEl("rect", {
      x: -cw / 2, y: -ch / 2, width: cw, height: ch, rx: 8,
      fill: UI.side === "A" ? "#dbeafe" : "#ccfbf1",
      stroke: UI.side === "A" ? "#174a7c" : "#0f766e", "stroke-width": 2, opacity: 0.96,
    }, g);
    const digits = String(pl.page).length;
    const fs = Math.min(cw, ch) * (digits >= 3 ? 0.30 : digits === 2 ? 0.38 : 0.5);
    const txt = svgEl("text", {
      x: 0, y: 2, "text-anchor": "middle", "dominant-baseline": "central",
      "font-size": fs, "font-weight": 850, fill: "#102a43",
    }, g);
    txt.textContent = pl.blank ? "空" : String(pl.page);
  });

  // 底部状态文字
  const status = svgEl("text", { x: W / 2, y: H - 12, "text-anchor": "middle", "font-size": 17, "font-weight": 800, fill: "#174a7c" }, svg);
  status.textContent = t >= N ? "折叠完成：所有页位叠成一个书帖，可对照下方阅读页序" : `折叠进度 ${Math.round((t / N) * 100)}%`;

  renderSequenceStrip(sig);
  $("foldNote").textContent = `${SIDE_LABEL[UI.side]}折手：${sig.fold.map((f) => f.name).join("；")}。折完后按帖内 q=1…${sig.size} 的阅读顺序核对全局页码；红色虚线为当前折痕。`;
}

function renderSequenceStrip(sig) {
  const qInfo = new Map();
  ["A", "B"].forEach((side) => sig.plates[side].forEach((p) => qInfo.set(p.q, { ...p, side })));
  const strip = $("sequenceStrip");
  strip.innerHTML = "";
  for (let q = 1; q <= sig.size; q++) {
    const info = qInfo.get(q);
    const chip = document.createElement("span");
    chip.className = "seq-chip";
    chip.title = `${SIDE_LABEL[info.side]} 第${info.col + 1}列第${info.row + 1}行，旋转 ${info.rotation}°，${HEAD_LABEL[info.headDirection]}`;
    chip.innerHTML = `q${q} → <b>P${info.page}</b> <span class="tag ${info.side.toLowerCase()}">${info.side}</span>`;
    strip.appendChild(chip);
  }
}

function updateFoldStepText() {
  const sig = currentSignature();
  const N = sig.fold.length;
  const t = UI.foldT;
  const el = $("foldStepText");
  if (t <= 0) {
    el.textContent = "平版状态：先观察页码在版面上的位置与头脚方向。";
  } else if (t >= N) {
    el.textContent = `已完成 ${N} 折：${sig.templateName}。请核对 q1→q${sig.size} 对应全局页码。`;
  } else {
    const i = Math.floor(t);
    const op = sig.fold[i];
    el.textContent = `正在执行第 ${i + 1}/${N} 折：${op.name}`;
  }
}

function syncFoldControls() {
  const N = currentSignature().fold.length;
  $("foldRange").max = String(N);
  $("foldRange").value = String(UI.foldT);
  $("foldPlay").textContent = UI.playing ? "暂停" : "播放折叠";
  updateFoldStepText();
}

function stepFold(delta) {
  stopPlay();
  const N = currentSignature().fold.length;
  const base = Math.round(UI.foldT);
  UI.foldT = clamp(base + delta, 0, N);
  syncFoldControls();
  drawFold();
}

function togglePlay() {
  if (UI.playing) {
    stopPlay();
    return;
  }
  const N = currentSignature().fold.length;
  if (UI.foldT >= N) UI.foldT = 0;
  UI.playing = true;
  $("foldPlay").textContent = "暂停";
  let last = performance.now();
  const secondsPerFold = 1.15;
  const frame = (now) => {
    if (!UI.playing) return;
    const dt = Math.min(0.05, (now - last) / 1000);
    last = now;
    UI.foldT = clamp(UI.foldT + dt / secondsPerFold, 0, N);
    drawFold();
    if (UI.foldT >= N) {
      stopPlay();
      return;
    }
    UI.raf = requestAnimationFrame(frame);
  };
  UI.raf = requestAnimationFrame(frame);
}

function stopPlay() {
  UI.playing = false;
  if (UI.raf) cancelAnimationFrame(UI.raf);
  UI.raf = 0;
  const btn = $("foldPlay");
  if (btn) btn.textContent = "播放折叠";
}
