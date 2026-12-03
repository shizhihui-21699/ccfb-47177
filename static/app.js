/* 书刊拼版折手系统 前端逻辑（原生 JS，无依赖） */
"use strict";

const state = {
  presets: null,
  result: null,
  sigIndex: 0,
  view: "plate",
  foldStep: 0,          // 0=平纸，1..n=完成第几折
  foldPlaying: false,
  foldTimer: null,
  sheetSide: "front",
};

const $ = (id) => document.getElementById(id);

async function loadPresets() {
  const res = await fetch("/api/presets");
  state.presets = await res.json();
  fillSelect("trim", state.presets.trim, "16k");
  fillSelect("sheet", state.presets.sheet, "597x889");
  fillSelect("binding", state.presets.binding, "perfect");
  fillSelect("method", state.presets.method, "right_angle");
  updateThicknessHint();
}

function fillSelect(id, dict, selectedKey) {
  const sel = $(id);
  sel.innerHTML = "";
  Object.entries(dict).forEach(([key, val]) => {
    const opt = document.createElement("option");
    opt.value = key;
    opt.textContent = val.label || key;
    if (key === selectedKey) opt.selected = true;
    sel.appendChild(opt);
  });
}

function updateThicknessHint() {
  const gsm = parseFloat($("gsm").value) || 0;
  const map = state.presets.paper_thickness;
  // 后端已给常用克重表，这里就近提示
  const keys = Object.keys(map).map(Number).sort((a, b) => a - b);
  let t = null;
  if (map[gsm] !== undefined) t = map[gsm];
  else {
    for (let i = 0; i < keys.length - 1; i++) {
      if (gsm > keys[i] && gsm < keys[i + 1]) {
        t = map[keys[i]] + (map[keys[i + 1]] - map[keys[i]]) * (gsm - keys[i]) / (keys[i + 1] - keys[i]);
        break;
      }
    }
  }
  $("thicknessHint").textContent = t !== null ? `纸厚≈${t.toFixed(3)}mm` : "";
}

function collectRequest() {
  const trimKey = $("trim").value;
  const sheetKey = $("sheet").value;
  const req = {
    trim: trimKey,
    pages: parseInt($("pages").value, 10),
    sheet: sheetKey,
    binding: $("binding").value,
    signature_size: parseInt($("sigSize").value, 10),
    method: $("method").value,
    gsm: parseFloat($("gsm").value),
    gutter: parseFloat($("gutter").value) || 0,
    spine_side: $("spineSide").value,
  };
  if (trimKey === "custom") { req.trim_w = parseFloat($("trimW").value); req.trim_h = parseFloat($("trimH").value); }
  if (sheetKey === "custom") { req.sheet_w = parseFloat($("sheetW").value); req.sheet_h = parseFloat($("sheetH").value); }
  return req;
}

async function calculate() {
  const req = collectRequest();
  $("engineStatus").textContent = "计算中…";
  try {
    const res = await fetch("/api/calculate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(req),
    });
    const data = await res.json();
    if (!data.ok) throw new Error(data.error || "计算失败");
    state.result = data;
    state.sigIndex = 0;
    state.foldStep = 0;
    renderAll();
    $("engineStatus").textContent = "计算完成";
  } catch (err) {
    $("engineStatus").textContent = "引擎就绪";
    showWarnings([{ msg: err.message, error: true }]);
  }
}

function showWarnings(items) {
  const box = $("warnings");
  box.innerHTML = "";
  items.forEach((w) => {
    const div = document.createElement("div");
    div.className = "warn-item" + (w.error ? " error" : "");
    div.textContent = w.msg || w;
    box.appendChild(div);
  });
}

function renderAll() {
  const r = state.result;
  const inp = r.inputs, sum = r.summary;
  $("resultTitle").textContent =
    `${inp.binding_label} · ${inp.pages} 页 · ${inp.method_label}`;
  $("resultSummary").textContent =
    `成品 ${inp.trim_w}×${inp.trim_h}mm ｜ 上机纸 ${inp.sheet_w}×${inp.sheet_h}mm ｜ ` +
    `凑版 ${sum.padded_pages} 页 ｜ ${sum.signature_count} 帖 ｜ ` +
    (sum.creep_per_sig > 0 ? `每帖爬移 ${sum.creep_per_sig}mm` : "无爬移（叠帖）");
  showWarnings(sum.warnings.map((msg) => ({ msg })));
  renderSigTabs();
  renderPlate();
  renderFold();
  renderSheet();
}

function renderSigTabs() {
  const tabs = $("sigTabs");
  tabs.innerHTML = "";
  state.result.signatures.forEach((sig, i) => {
    const b = document.createElement("button");
    b.className = "sig-tab" + (i === state.sigIndex ? " active" : "") + (sig.is_partial ? " partial" : "");
    b.textContent = `第${i + 1}帖 ${sig.size}页`;
    b.onclick = () => {
      state.sigIndex = i; state.foldStep = 0;
      renderSigTabs(); renderPlate(); renderFold(); renderSheet();
    };
    tabs.appendChild(b);
  });
}

function currentSig() { return state.result.signatures[state.sigIndex]; }

/* ---------- 印版视图 ---------- */
function renderPlate() {
  const sig = currentSig();
  const imp = sig.imposition;
  drawPlateGrid($("frontPlate"), imp.front_view, imp.grid_w);
  drawPlateGrid($("backPlate"), imp.back_view, imp.grid_w);
}

function drawPlateGrid(container, view, cols) {
  container.style.gridTemplateColumns = `repeat(${cols}, 1fr)`;
  container.innerHTML = "";
  view.forEach((row) => {
    row.forEach((cell) => {
      const div = document.createElement("div");
      if (!cell) { div.className = "cell blank"; div.innerHTML = `<span class="page-no">—</span>`; container.appendChild(div); return; }
      div.className = "cell " + (cell.blank ? "blank" : cell.side === "front" ? "front" : "back");
      const headArrow = cell.rotation === 0 ? "▲ 头朝上" :
                        cell.rotation === 180 ? "▼ 头朝下" :
                        cell.rotation === 90 ? "▶ 头朝右" : "◀ 头朝左";
      div.innerHTML = `
        <span class="head-mark">${headArrow}</span>
        <span class="page-no">${cell.blank ? "空白" : cell.book_page}</span>
        <span class="rot">转${cell.rotation}°</span>
        <span class="local">局${cell.local_page}</span>
        ${cell.creep_dx ? `<span class="creep">爬${cell.creep_dx.toFixed(2)}</span>` : ""}`;
      container.appendChild(div);
    });
  });
}

/* ---------- 折叠模拟（CSS 3D，基于后端逐折快照几何） ---------- */
function renderFold() {
  const sig = currentSig();
  const imp = sig.imposition;
  const n = imp.folds;
  $("foldStepLabel").textContent = state.foldStep === 0 ? "平纸（未折）" : `完成第 ${state.foldStep}/${n} 折`;
  $("foldLog").textContent = imp.fold_log.slice(0, state.foldStep + 1).join("　→　");
  drawFold3D();
}

/*
 * 3D 折叠：每个平纸面板是一个绝对定位的 3D 卡片。
 * 用后端快照里的累计变换矩阵 M（2×2，含反射）无法直接表达 3D 翻面，
 * 因此前端按相同折轴序列独立复算每块面板经历的翻转：
 *   V 折（竖折线）→ rotateY，H 折（横折线）→ rotateX；
 * 只有落在运动侧的面板参与该折。用 transform 累计，折步推进时 CSS 过渡动画化。
 */
function drawFold3D() {
  const stage = $("fold3d");
  const sig = currentSig();
  const imp = sig.imposition;
  const { grid_w: W, grid_h: H, fold_axes } = imp;
  const step = state.foldStep;

  const stageW = stage.clientWidth || 860;
  const cell = Math.floor(Math.min((stageW - 80) / W, 360 / H));
  const paperW = cell * W, paperH = cell * H;

  const pageOf = {};
  imp.pages.forEach((p) => { pageOf[`${p.gx},${p.gy},${p.side === "front" ? 1 : -1}`] = p; });

  // 复算每块面板在每折是否运动，累计 3D 旋转，并跟踪反射后坐标用于收拢
  const transforms = [];
  for (let gy = 0; gy < H; gy++) {
    for (let gx = 0; gx < W; gx++) {
      let px = gx + 0.5, py = gy + 0.5;
      let ry = 0, rx = 0, flips = 0;
      for (let f = 0; f < step; f++) {
        const ax = fold_axes[f];
        if (ax.axis === "V" && px > ax.k) { px = 2 * ax.k - px; ry += 180; flips++; }
        if (ax.axis === "H" && py > ax.k) { py = 2 * ax.k - py; rx += 180; flips++; }
      }
      transforms.push({ gx, gy, rx, ry, px, py, flips });
    }
  }

  let html = `<div class="fold3d-badge">${W}×${H} 面板 ｜ 当前 ${step}/${fold_axes.length} 折</div>`;
  html += `<div class="fold3d-paper" style="width:${paperW}px;height:${paperH}px;">`;

  // 当前待折折线
  if (step < fold_axes.length) {
    const ax = fold_axes[step];
    if (ax.axis === "V") {
      html += `<div class="fold3d-crease" style="left:${ax.k * cell - 1}px;top:0;width:2px;height:${paperH}px"></div>`;
    } else {
      html += `<div class="fold3d-crease" style="top:${ax.k * cell - 1}px;left:0;height:2px;width:${paperW}px"></div>`;
    }
  }

  // 折后所有面板反射到同一叠堆坐标，用反射坐标 (px,py) 放置即自然收拢；
  // z 方向按翻转次数给轻微层差，体现一沓纸的厚度
  transforms.forEach((t) => {
    const fp = pageOf[`${t.gx},${t.gy},1`];
    const bp = pageOf[`${t.gx},${t.gy},-1`];
    const placedX = (t.px - 0.5) * cell;
    const placedY = (t.py - 0.5) * cell;
    const zOffset = t.flips * 4;
    const tf = `translate3d(${placedX}px,${placedY}px,${zOffset}px) rotateX(${t.rx}deg) rotateY(${t.ry}deg)`;
    const fTxt = fp ? (fp.blank ? "空" : fp.book_page) : "?";
    const bTxt = bp ? (bp.blank ? "空" : bp.book_page) : "?";
    html += `
      <div class="fold3d-cell" style="left:0;top:0;width:${cell}px;height:${cell}px;transform:${tf};">
        <div class="fold3d-face front ${fp && fp.blank ? "blank" : ""}">
          <span style="transform:rotate(${-fp.rotation}deg)">${fTxt}</span>
        </div>
        <div class="fold3d-face back ${bp && bp.blank ? "blank" : ""}">
          <span style="transform:rotate(${-bp.rotation}deg)">${bTxt}</span>
        </div>
      </div>`;
  });
  html += `</div>`;
  stage.innerHTML = html;
}

/* ---------- 上机布局（SVG，按毫米等比） ---------- */
function renderSheet() {
  const sig = currentSig();
  const layout = sig.layout;
  const plate = state.sheetSide === "front" ? layout.front : layout.back;
  const wrap = $("sheetCanvasWrap");
  const maxW = wrap.clientWidth || 800;
  const scale = Math.min(1.6, maxW / plate.sheet_w);
  const svgW = plate.sheet_w * scale, svgH = plate.sheet_h * scale;

  const cells = plate.cells.map((c) => {
    const x = c.x * scale, y = c.y * scale;
    const w = c.w * scale, h = c.h * scale;
    const fill = c.blank ? "rgba(58,70,86,.5)" : c.side === "front" ? "rgba(46,123,214,.25)" : "rgba(176,107,46,.25)";
    const cx = x + w / 2, cy = y + h / 2;
    const txt = c.blank ? "空白" : c.book_page;
    return `
      <g>
        <rect x="${x}" y="${y}" width="${w}" height="${h}" fill="${fill}" stroke="#2a3747"/>
        <text x="${cx}" y="${cy}" fill="#e6edf5" font-size="${Math.min(20, w * 0.22)}"
              font-weight="700" text-anchor="middle" dominant-baseline="middle"
              transform="rotate(${-c.rotation} ${cx} ${cy})">${txt}</text>
        <text x="${x + 4}" y="${y + 12}" fill="#8ba0b6" font-size="9">${c.rotation}°</text>
        ${c.creep_dx ? `<text x="${x + w - 4}" y="${y + 12}" fill="#2bd4a4" font-size="9" text-anchor="end">爬${c.creep_dx.toFixed(2)}</text>` : ""}
      </g>`;
  }).join("");

  wrap.innerHTML = `
    <svg class="sheet-svg" viewBox="0 0 ${svgW} ${svgH}" width="${svgW}" height="${svgH}">
      <rect x="0" y="0" width="${svgW}" height="${svgH}" fill="#1e2836" stroke="#3b9dff" stroke-width="2"/>
      <text x="6" y="16" fill="#8ba0b6" font-size="11">咬口边 →</text>
      ${cells}
    </svg>`;

  const fit = layout.fit_ok ? "✓ 版面可装入上机纸" : "✗ " + layout.fit_messages.join("；");
  $("sheetInfo").innerHTML =
    `${fit}　｜　纸向：${layout.rotated_sheet ? "旋转90°进纸" : "原向进纸"}　｜　` +
    `网格 ${layout.grid_w}×${layout.grid_h}　｜　每格成品 ${layout.trim_w}×${layout.trim_h}mm　｜　` +
    `当前显示：${state.sheetSide === "front" ? "正面印版" : "反面印版（镜像）"}`;
  $("sheetInfo").style.color = layout.fit_ok ? "#2bd4a4" : "#ff5d5d";
}

/* ---------- 事件绑定 ---------- */
function bindEvents() {
  $("paramForm").addEventListener("submit", (e) => { e.preventDefault(); calculate(); });
  $("gsm").addEventListener("input", updateThicknessHint);
  $("trim").addEventListener("change", (e) => $("trimCustom").hidden = e.target.value !== "custom");
  $("sheet").addEventListener("change", (e) => $("sheetCustom").hidden = e.target.value !== "custom");

  document.querySelectorAll(".view-toggle .seg").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.view = btn.dataset.view;
      document.querySelectorAll(".view-toggle .seg").forEach((b) => b.classList.toggle("active", b === btn));
      ["plateView", "foldView", "sheetView"].forEach((id) => $(id).hidden = true);
      $(state.view + "View").hidden = false;
      if (state.view === "fold") drawFold3D();
      if (state.view === "sheet") renderSheet();
    });
  });

  document.querySelectorAll(".sheet-toggle .seg").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.sheetSide = btn.dataset.side;
      document.querySelectorAll(".sheet-toggle .seg").forEach((b) => b.classList.toggle("active", b === btn));
      renderSheet();
    });
  });

  $("foldPrev").onclick = () => { state.foldStep = Math.max(0, state.foldStep - 1); stopPlay(); renderFold(); };
  $("foldNext").onclick = () => {
    const n = currentSig().imposition.folds;
    state.foldStep = Math.min(n, state.foldStep + 1); renderFold();
  };
  $("foldReset").onclick = () => { stopPlay(); state.foldStep = 0; renderFold(); };
  $("foldPlay").onclick = () => {
    if (state.foldPlaying) { stopPlay(); return; }
    state.foldPlaying = true;
    $("foldPlay").textContent = "⏸ 暂停";
    const n = currentSig().imposition.folds;
    state.foldTimer = setInterval(() => {
      if (state.foldStep >= n) { stopPlay(); return; }
      state.foldStep++; renderFold();
    }, 1100);
  };
  window.addEventListener("resize", () => { if (state.view === "sheet") renderSheet(); });
}

function stopPlay() {
  state.foldPlaying = false;
  clearInterval(state.foldTimer);
  $("foldPlay").textContent = "▶ 自动折叠";
}

(async function init() {
  bindEvents();
  await loadPresets();
  await calculate();
})();
