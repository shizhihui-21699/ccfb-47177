/* 书刊拼版折手系统 - 原生 JS 前端, 无任何依赖/构建步骤 */
"use strict";

const state = {
  options: null,
  result: null,
  currentSig: 0,
  fold: { step: 0, playing: false, timer: null },
};

const $ = (id) => document.getElementById(id);

// ---------------------------------------------------------------------------
// 初始化: 拉取可选项
// ---------------------------------------------------------------------------
async function init() {
  const res = await fetch("/api/options");
  state.options = await res.json();
  fillSelect("trim_size", state.options.trim_sizes, "大16开");
  fillSelect("press_sheet", state.options.press_sheets, "大度对开");
  fillSelect("signature_pages", state.options.right_angle_sizes, 16);

  $("fold_type").addEventListener("change", refreshSignatureSizes);
  $("impose-form").addEventListener("submit", onSubmit);
  $("sig-tabs").addEventListener("click", onTabClick);
  bindFoldControls();
  refreshSignatureSizes();
}

function fillSelect(id, values, preferred) {
  const sel = $(id);
  sel.innerHTML = "";
  values.forEach((v) => {
    const opt = document.createElement("option");
    opt.value = v;
    opt.textContent = v;
    if (String(v) === String(preferred)) opt.selected = true;
    sel.appendChild(opt);
  });
}

function refreshSignatureSizes() {
  const foldType = $("fold_type").value;
  const sizes = foldType === "parallel"
    ? state.options.parallel_sizes
    : state.options.right_angle_sizes;
  fillSelect("signature_pages", sizes, sizes.includes(16) ? 16 : sizes[0]);
}

// ---------------------------------------------------------------------------
// 提交拼版请求
// ---------------------------------------------------------------------------
async function onSubmit(e) {
  e.preventDefault();
  $("error").classList.remove("show");
  $("warnings").innerHTML = "";

  const numOrUndef = (v) => (v === "" || v === null || v === undefined ? undefined : Number(v));
  const payload = {
    trim_size: $("trim_size").value,
    content_pages: Number($("content_pages").value),
    press_sheet: $("press_sheet").value,
    binding: $("binding").value,
    fold_type: $("fold_type").value,
    signature_pages: Number($("signature_pages").value),
    params: {
      gsm: numOrUndef($("gsm").value),
      thickness_mm: numOrUndef($("thickness_mm").value),
      bleed_mm: numOrUndef($("bleed_mm").value),
      gripper_mm: numOrUndef($("gripper_mm").value),
      side_lay_mm: numOrUndef($("side_lay_mm").value),
      creep_per_sheet_mm: numOrUndef($("creep_per_sheet_mm").value),
    },
  };
  try {
    const res = await fetch("/api/impose", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "计算失败");
    state.result = data;
    state.currentSig = 0;
    renderResult();
  } catch (err) {
    const box = $("error");
    box.textContent = "错误: " + err.message;
    box.classList.add("show");
  }
}

// ---------------------------------------------------------------------------
// 结果渲染
// ---------------------------------------------------------------------------
function renderResult() {
  const r = state.result;
  const s = r.summary;
  $("summary").innerHTML =
    `装订 <b>${s.binding === "saddle" ? "骑马订（套帖）" : "胶订（叠帖）"}</b> · ` +
    `内容 <b>${s.content_pages}</b> 页 · 补白后 <b>${s.padded_pages}</b> 页 · ` +
    `共 <b>${s.signature_count}</b> 帖 [${s.signature_sizes.join(", ")}] · ` +
    `爬移合计 <b>${s.total_creep_mm}</b> mm`;

  $("warnings").innerHTML = (r.warnings || [])
    .map((w) => `<div class="warn-item">⚠ ${w}</div>`).join("");

  const tabs = $("sig-tabs");
  tabs.innerHTML = "";
  r.signatures.forEach((sig, i) => {
    const t = document.createElement("button");
    t.type = "button";
    t.className = "sig-tab" + (i === state.currentSig ? " active" : "");
    t.dataset.index = i;
    t.innerHTML = `第 ${i + 1} 帖 · ${sig.pages}页` +
      (sig.is_remnant ? `<span class="remnant">(小帖)</span>` : "") +
      (sig.creep_shift_mm ? `<span class="remnant">爬移${sig.creep_shift_mm}mm</span>` : "");
    tabs.appendChild(t);
  });
  renderCurrentSignature();
}

function onTabClick(e) {
  const tab = e.target.closest(".sig-tab");
  if (!tab) return;
  state.currentSig = Number(tab.dataset.index);
  document.querySelectorAll(".sig-tab").forEach((t) =>
    t.classList.toggle("active", Number(t.dataset.index) === state.currentSig));
  renderCurrentSignature();
}

function currentSignature() {
  return state.result.signatures[state.currentSig];
}

// ---------------------------------------------------------------------------
// SVG 平面版面 (正反面), 含头脚箭头 / 爬移 / 空白
// ---------------------------------------------------------------------------
function renderCurrentSignature() {
  const sig = currentSignature();
  const fit = sig.press_fit;
  $("front-meta").textContent = `${fit.sheet} ${fit.sheet_mm[0]}×${fit.sheet_mm[1]}mm`;
  $("back-meta").textContent = `单格 ${fit.cell_mm[0]}×${fit.cell_mm[1]}mm · 出血${fit.bleed_mm}mm`;
  $("front-sheet").innerHTML = renderSheetSvg(sig, "front_grid", "front");
  $("back-sheet").innerHTML = renderSheetSvg(sig, "back_grid", "back");
  renderFoldAnimation(sig);
}

function renderSheetSvg(sig, gridKey, sideClass) {
  const grid = sig[gridKey];
  const rows = grid.length, cols = grid[0].length;
  // 用 placements 取每个 local page 的头方向; 建 (row,col)->placement 索引
  const byPos = {};
  sig.placements.forEach((p) => {
    if (p.side === sideClass) byPos[`${p.row},${p.col}`] = p;
  });

  const cw = 150, ch = 130, pad = 26;
  const w = cols * cw + pad * 2, h = rows * ch + pad * 2;
  let svg = `<svg class="grid-svg" viewBox="0 0 ${w} ${h}" xmlns="http://www.w3.org/2000/svg">`;
  svg += `<text class="sheet-label" x="${pad}" y="16">${sideClass === "front" ? "A 面 / 正面印刷" : "B 面 / 反面印刷"} · ${rows}行×${cols}列</text>`;

  grid.forEach((rowArr, r) => {
    rowArr.forEach((globalPage, c) => {
      const x = pad + c * cw, y = pad + r * ch;
      const p = byPos[`${r},${c}`];
      const isBlank = globalPage === null || globalPage === undefined;
      const cls = `page-cell ${sideClass}${isBlank ? " blank" : ""}`;
      svg += `<rect class="${cls}" x="${x}" y="${y}" width="${cw - 4}" height="${ch - 4}" rx="6"/>`;

      // 页码 (空白页显示 "空白")
      const label = isBlank ? "空白" : globalPage;
      svg += `<text class="page-num${isBlank ? " blank" : ""}" x="${x + cw / 2 - 2}" y="${y + ch / 2 + 6}">${label}</text>`;

      // 头脚箭头: 依据 head_angle_cw 旋转
      if (p) {
        const cx = x + cw / 2 - 2, cy = y + ch / 2;
        const ax = x + cw - 22, ay = y + 18;
        svg += `<g transform="rotate(${p.head_angle_cw} ${ax} ${ay})">
                  <path class="head-arrow" d="M${ax} ${ay + 9} L${ax} ${ay - 7} M${ax - 4} ${ay - 2} L${ax} ${ay - 8} L${ax + 4} ${ay - 2}"/>
                </g>`;
        svg += `<text class="head-label" x="${cx}" y="${y + ch - 8}">头→${p.head_direction}</text>`;
        if (p.creep_shift_mm) {
          svg += `<text class="creep-flag" x="${x + 30}" y="${y + 16}">爬移${p.creep_shift_mm}</text>`;
        }
      }
    });
  });
  svg += `</svg>`;
  return svg;
}

// ---------------------------------------------------------------------------
// 3D 折叠动画
// 每个网格一个绝对定位 div, 按折手步骤累计 3D transform.
// 折痕方向决定旋转轴; moving 半幅绕轴转 ±180°, direction 决定符号.
// ---------------------------------------------------------------------------
function bindFoldControls() {
  $("fold-play").addEventListener("click", playFold);
  $("fold-prev").addEventListener("click", () => stepFold(-1));
  $("fold-next").addEventListener("click", () => stepFold(1));
  $("fold-reset").addEventListener("click", resetFold);
}

function renderFoldAnimation(sig) {
  resetFold();
  const stage = $("fold-stage");
  const anim = sig.fold.animation;
  const [nx, ny] = anim.grid;
  // 动画单元格尺寸 (像素); 长条平行折用小格
  const cellW = nx >= 4 ? 92 : 132;
  const cellH = ny >= 4 ? 92 : 124;
  const sceneW = nx * cellW, sceneH = ny * cellH;

  const scene = document.createElement("div");
  scene.className = "fold-scene";
  scene.style.width = sceneW + "px";
  scene.style.height = sceneH + "px";
  scene.style.perspective = "1400px";
  scene.dataset.animation = JSON.stringify(anim);
  scene.dataset.cellW = cellW;
  scene.dataset.cellH = cellH;

  for (let r = 0; r < ny; r++) {
    for (let c = 0; c < nx; c++) {
      const fp = sig.front_grid[r][c];
      const bp = sig.back_grid[r][c];
      const cell = document.createElement("div");
      cell.className = "fold-cell";
      cell.dataset.col = c;
      cell.dataset.row = r;
      cell.style.width = cellW + "px";
      cell.style.height = cellH + "px";
      cell.style.transformStyle = "preserve-3d";

      const front = document.createElement("div");
      front.className = "fold-cell front-face";
      front.style.cssText = "position:absolute;inset:0;display:flex;align-items:center;justify-content:center;" +
        (fp === null ? "color:var(--muted);" : "");
      front.textContent = fp === null ? "空白" : fp;

      const back = document.createElement("div");
      back.className = "fold-cell back-face";
      back.style.cssText = "position:absolute;inset:0;display:flex;align-items:center;justify-content:center;transform:rotateY(180deg);" +
        (bp === null ? "color:var(--muted);" : "");
      back.textContent = bp === null ? "空白" : bp;

      cell.appendChild(front);
      cell.appendChild(back);
      scene.appendChild(cell);
    }
  }
  stage.innerHTML = "";
  // perspective 放在外层容器, scene 本身 preserve-3d
  const wrap = document.createElement("div");
  wrap.style.perspective = "1500px";
  wrap.style.perspectiveOrigin = "50% 50%";
  wrap.appendChild(scene);
  stage.appendChild(wrap);

  $("fold-legend").innerHTML =
    `<span><span class="swatch" style="background:rgba(120,170,255,.55)"></span>正面 A</span>` +
    `<span><span class="swatch" style="background:rgba(150,210,160,.55)"></span>反面 B</span>` +
    `<span>按折手逐折动画，核对页码嵌套与头脚朝向</span>`;
  applyFoldTransforms(0);
}

// 依据后端关键帧: 对已发生的每一道折, 若该格 moved, 叠加一次绕折痕的旋转.
// transform 顺序 = 先把折痕平移到原点 -> 绕轴 rotate -> 平移回去,
// 多道折按时间顺序左乘 (CSS 列表右侧先作用, 故用 unshift 保证时序).
function applyFoldTransforms(step) {
  const scene = document.querySelector(".fold-scene");
  if (!scene) return;
  const anim = JSON.parse(scene.dataset.animation);
  const cellW = Number(scene.dataset.cellW), cellH = Number(scene.dataset.cellH);
  const [nx, ny] = anim.grid;
  const cells = [...scene.querySelectorAll(".fold-cell")];

  cells.forEach((cell) => {
    const c0 = Number(cell.dataset.col), r0 = Number(cell.dataset.row);
    const idx = r0 * nx + c0;
    // 基础平面定位
    let parts = [`translate3d(${c0 * cellW}px, ${r0 * cellH}px, 0)`];

    for (let i = 0; i < step; i++) {
      const kf = anim.keyframes[i + 1][idx];
      if (!kf.moved) continue;
      if (kf.axis === "vertical") {
        const creaseX = kf.crease * cellW;
        const rot = [`translateX(${creaseX}px)`, `rotateY(${kf.angle}deg)`, `translateX(${-creaseX}px)`];
        parts = rot.concat(parts);
      } else {
        const creaseY = kf.crease * cellH;
        const rot = [`translateY(${creaseY}px)`, `rotateX(${kf.angle}deg)`, `translateY(${-creaseY}px)`];
        parts = rot.concat(parts);
      }
    }
    cell.style.transform = parts.join(" ");
    cell.style.zIndex = 1000 - idx;
  });

  const total = anim.steps.length;
  $("fold-status").textContent =
    step === 0 ? "全展开（平面拼版）" :
    step >= total ? `已折完 ${total} 道（成书帖）` :
    `第 ${step}/${total} 折：${describeStep(anim.steps[step - 1])}`;
}

function describeStep(st) {
  const axisName = st.axis === "vertical" ? "竖直折痕（左右折）" : "水平折痕（上下折）";
  return `${axisName}，活动半幅「${st.moving}」向${st.direction === "under" ? "下塞" : "上压"}`;
}

function stepFold(delta) {
  const scene = document.querySelector(".fold-scene");
  if (!scene) return;
  const total = JSON.parse(scene.dataset.animation).steps.length;
  const next = Math.max(0, Math.min(total, state.fold.step + delta));
  state.fold.step = next;
  applyFoldTransforms(next);
}

function resetFold() {
  if (state.fold.timer) { clearInterval(state.fold.timer); state.fold.timer = null; }
  state.fold.playing = false;
  state.fold.step = 0;
  const scene = document.querySelector(".fold-scene");
  if (scene) applyFoldTransforms(0);
  const btn = $("fold-play");
  if (btn) btn.textContent = "▶ 自动折";
}

function playFold() {
  const scene = document.querySelector(".fold-scene");
  if (!scene) return;
  const total = JSON.parse(scene.dataset.animation).steps.length;
  if (state.fold.playing) { resetFold(); return; }
  state.fold.playing = true;
  state.fold.step = 0;
  $("fold-play").textContent = "⏸ 停止";
  applyFoldTransforms(0);
  state.fold.timer = setInterval(() => {
    state.fold.step += 1;
    applyFoldTransforms(state.fold.step);
    if (state.fold.step >= total) {
      clearInterval(state.fold.timer);
      state.fold.timer = null;
      state.fold.playing = false;
      $("fold-play").textContent = "▶ 自动折";
    }
  }, 1100);
}

document.addEventListener("DOMContentLoaded", init);
