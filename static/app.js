/* 书刊拼版折手系统 前端(原生JS) */
'use strict';

const $ = id => document.getElementById(id);
let plan = null;          // 后端返回的整套方案
let curSig = 0;           // 当前查看的帖
let foldState = null;     // 折页模拟状态

/* ---------- 参数表单 ---------- */
function bindPreset(selId, boxId, wId, hId) {
  $(selId).addEventListener('change', () => {
    const v = $(selId).value;
    $(boxId).hidden = v !== 'custom';
    if (v !== 'custom') {
      const [w, h] = v.split('x');
      $(wId).value = w; $(hId).value = h;
    }
  });
}
bindPreset('presetPage', 'customPage', 'pageW', 'pageH');
bindPreset('presetSheet', 'customSheet', 'sheetW', 'sheetH');

$('calc').addEventListener('click', compute);

async function compute() {
  const cfg = {
    pageW: +$('pageW').value, pageH: +$('pageH').value,
    sheetW: +$('sheetW').value, sheetH: +$('sheetH').value,
    pages: +$('pages').value,
    binding: $('binding').value,
    fold: $('fold').value,
    paperThickness: +$('paper').value,
    orient: $('orient').value,
  };
  const r = await fetch('/api/plan', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(cfg),
  });
  const data = await r.json();
  if (!r.ok) { alert('计算失败:' + data.error); return; }
  plan = data;
  curSig = 0;
  renderAll();
}

/* ---------- 方案渲染 ---------- */
function renderAll() {
  $('warnings').innerHTML = plan.warnings.map(w => '<div>⚠ ' + w + '</div>').join('');
  $('result').hidden = false;
  $('foldPanel').hidden = false;
  $('summary').textContent =
    `每面 ${plan.rows}×${plan.cols} = ${plan.pagesPerSheet} 页/张,共 ${plan.sheetCount} 帖,` +
    `全书 ${plan.totalPages} 页` + (plan.rotated ? '(页面横转摆放)' : '');
  $('creepNote').textContent = plan.creepNote;

  const tabs = $('sigTabs');
  tabs.innerHTML = '';
  plan.signatures.forEach((s, i) => {
    const b = document.createElement('button');
    b.textContent = `第${s.index}帖 ${s.pages}页` +
      (plan.binding === 'saddle' ? ` 爬移${s.creep}mm` : '');
    b.className = i === curSig ? 'on' : '';
    b.onclick = () => { curSig = i; renderAll(); };
    tabs.appendChild(b);
  });

  const sig = plan.signatures[curSig];
  drawLayout($('cvFront'), sig, 'front');
  drawLayout($('cvBack'), sig, 'back');
  resetFold();
}

/* 画一面的版式:页码 + 头脚朝向 */
function drawLayout(cv, sig, side) {
  const ctx = cv.getContext('2d');
  const R = sig.rows, C = sig.cols;
  const pad = 30;
  const cw = Math.min((cv.width - pad * 2) / C, (cv.height - pad * 2) / R * (plan.cellW / plan.cellH) * (plan.cellH / plan.cellW));
  const cellW = (cv.width - pad * 2) / C;
  const cellH = (cv.height - pad * 2) / R;
  ctx.clearRect(0, 0, cv.width, cv.height);
  ctx.font = 'bold 22px sans-serif';
  ctx.textAlign = 'center'; ctx.textBaseline = 'middle';

  for (let r = 0; r < R; r++) {
    for (let c = 0; c < C; c++) {
      // 背面从纸背看,左右镜像
      const cc = side === 'back' ? C - 1 - c : c;
      const cell = sig[side][r][cc];
      const x = pad + c * cellW, y = pad + r * cellH;
      ctx.strokeStyle = '#94a3b8';
      ctx.strokeRect(x, y, cellW, cellH);
      if (!cell) continue;
      const cx = x + cellW / 2, cy = y + cellH / 2;
      // 头脚朝向:rot=180 时整格内容倒转
      ctx.save();
      ctx.translate(cx, cy);
      if (cell.rot === 180) ctx.rotate(Math.PI);
      ctx.fillStyle = cell.page ? '#1e3a5f' : '#cbd5e1';
      ctx.fillText(cell.page ? String(cell.page) : '白', 0, -4);
      // 页头标记:格子上沿的小三角
      ctx.fillStyle = '#b45309';
      ctx.beginPath();
      ctx.moveTo(0, -cellH / 2 + 6);
      ctx.lineTo(-6, -cellH / 2 + 16);
      ctx.lineTo(6, -cellH / 2 + 16);
      ctx.closePath(); ctx.fill();
      ctx.restore();
    }
  }
  // 纸边标注
  ctx.fillStyle = '#9ca3af'; ctx.font = '11px sans-serif';
  ctx.fillText(`${(plan.cellW * C).toFixed(0)}×${(plan.cellH * R).toFixed(0)} mm 版面`,
    cv.width / 2, cv.height - 10);
}

/* ---------- 折页模拟(与后端同一套规则,前端复核) ---------- */
function flipPanel(p, axis) {
  return { page: p.page, side: p.side ^ 1, rot: axis === 'H' ? (p.rot + 180) % 360 : p.rot };
}

function resetFold() {
  const sig = plan.signatures[curSig];
  const stacks = [];
  for (let r = 0; r < sig.rows; r++) {
    stacks.push([]);
    for (let c = 0; c < sig.cols; c++) {
      stacks[r].push([
        { ...sig.front[r][c], side: 0 },
        { ...sig.back[r][c], side: 1 },
      ]);
    }
  }
  foldState = { sig, stacks, R: sig.rows, C: sig.cols, step: 0, anim: null };
  $('btnVerify').disabled = true;
  $('verifyOut').innerHTML = '';
  $('foldStatus').textContent =
    `第${sig.index}帖,共 ${sig.folds.length} 折:` +
    sig.folds.map((f, i) => `${i + 1}.${f[0] === 'V' ? '竖折' : '横折'}`).join(' → ');
  drawPacket();
}

function commitFold(axis, move) {
  const st = foldState;
  if (axis === 'V') {
    const h = st.C / 2, ng = [];
    for (let r = 0; r < st.R; r++) {
      ng.push([]);
      for (let c2 = 0; c2 < h; c2++) {
        const stay = move === 'L' ? st.stacks[r][c2] : st.stacks[r][h + c2];
        const mov = move === 'L' ? st.stacks[r][st.C - 1 - c2] : st.stacks[r][h - 1 - c2];
        ng[r].push(mov.slice().reverse().map(p => flipPanel(p, axis)).concat(stay));
      }
    }
    st.stacks = ng; st.C = h;
  } else {
    const h = st.R / 2, ng = [];
    for (let r2 = 0; r2 < h; r2++) {
      ng.push([]);
      for (let c = 0; c < st.C; c++) {
        const stay = move === 'U' ? st.stacks[r2][c] : st.stacks[h + r2][c];
        const mov = move === 'U' ? st.stacks[st.R - 1 - r2][c] : st.stacks[h - 1 - r2][c];
        ng[r2].push(mov.slice().reverse().map(p => flipPanel(p, axis)).concat(stay));
      }
    }
    st.stacks = ng; st.R = h;
  }
}

/* 画当前纸叠:每格显示最上层页码与层数 */
function drawPacket() {
  const cv = $('cvFold'), ctx = cv.getContext('2d');
  const st = foldState;
  ctx.clearRect(0, 0, cv.width, cv.height);
  const pad = 40;
  const cellW = Math.min(160, (cv.width - pad * 2) / st.C);
  const cellH = Math.min(120, (cv.height - pad * 2) / st.R);
  const x0 = (cv.width - cellW * st.C) / 2, y0 = (cv.height - cellH * st.R) / 2;
  ctx.textAlign = 'center'; ctx.textBaseline = 'middle';

  for (let r = 0; r < st.R; r++) {
    for (let c = 0; c < st.C; c++) {
      const x = x0 + c * cellW, y = y0 + r * cellH;
      const stack = st.stacks[r][c];
      const top = stack[0];
      ctx.fillStyle = '#eef2f7';
      ctx.fillRect(x, y, cellW, cellH);
      ctx.strokeStyle = '#64748b';
      ctx.strokeRect(x, y, cellW, cellH);
      ctx.save();
      ctx.translate(x + cellW / 2, y + cellH / 2);
      if (top.rot === 180) ctx.rotate(Math.PI);
      ctx.fillStyle = top.page ? '#1e3a5f' : '#cbd5e1';
      ctx.font = 'bold 26px sans-serif';
      ctx.fillText(top.page ? String(top.page) : '白', 0, 0);
      ctx.restore();
      ctx.fillStyle = '#94a3b8'; ctx.font = '10px sans-serif';
      ctx.fillText(stack.length + ' 层', x + cellW / 2, y + cellH - 10);
    }
  }
}

/* 折一步(带翻转动画) */
function foldStep(done) {
  const st = foldState;
  if (st.step >= st.sig.folds.length || st.anim) return;
  const [axis, move] = st.sig.folds[st.step];
  const cv = $('cvFold'), ctx = cv.getContext('2d');
  const t0 = performance.now(), dur = 550;
  const R0 = st.R, C0 = st.C;

  st.anim = { axis };
  function frame(t) {
    const k = Math.min(1, (t - t0) / dur);
    drawPacket();
    // 被折动的一半:沿折线翻转的投影(缩放到0再展开到镜像位)
    const pad = 40;
    const cellW = Math.min(160, (cv.width - pad * 2) / C0);
    const cellH = Math.min(120, (cv.height - pad * 2) / R0);
    const x0 = (cv.width - cellW * C0) / 2, y0 = (cv.height - cellH * R0) / 2;
    const s = Math.cos(Math.PI * k);           // 1 -> -1
    ctx.save();
    ctx.globalAlpha = 0.85;
    if (axis === 'V') {
      const foldX = x0 + (C0 / 2) * cellW;
      for (let r = 0; r < R0; r++) {
        for (let c = 0; c < C0; c++) {
          const moving = move === 'L' ? c >= C0 / 2 : c < C0 / 2;
          if (!moving) continue;
          const ox = x0 + c * cellW + cellW / 2;
          const mx = foldX + (foldX - ox);      // 镜像位
          const px = ox + (mx - ox) * k;
          drawMovingCell(ctx, st.stacks[r][c][0], px, y0 + r * cellH + cellH / 2,
            cellW * s, cellH);
        }
      }
    } else {
      const foldY = y0 + (R0 / 2) * cellH;
      for (let r = 0; r < R0; r++) {
        for (let c = 0; c < C0; c++) {
          const moving = move === 'U' ? r >= R0 / 2 : r < R0 / 2;
          if (!moving) continue;
          const oy = y0 + r * cellH + cellH / 2;
          const my = foldY + (foldY - oy);
          const py = oy + (my - oy) * k;
          drawMovingCell(ctx, st.stacks[r][c][0], x0 + c * cellW + cellW / 2, py,
            cellW, cellH * s);
        }
      }
    }
    ctx.restore();
    if (k < 1) requestAnimationFrame(frame);
    else {
      st.anim = null;
      commitFold(axis, move);
      st.step++;
      drawPacket();
      if (st.step >= st.sig.folds.length) onFolded();
      if (done) done();
    }
  }
  requestAnimationFrame(frame);
}

function drawMovingCell(ctx, panel, cx, cy, w, h) {
  ctx.save();
  ctx.translate(cx, cy);
  ctx.fillStyle = '#dbeafe';
  ctx.fillRect(-w / 2, -h / 2, w, h);
  ctx.strokeStyle = '#3b82f6';
  ctx.strokeRect(-w / 2, -h / 2, w, h);
  if (Math.abs(w) > 24 && Math.abs(h) > 18) {
    ctx.scale(Math.sign(w) || 1, Math.sign(h) || 1);
    ctx.fillStyle = '#1e3a5f';
    ctx.font = 'bold 20px sans-serif';
    ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
    ctx.fillText(panel.page ? String(panel.page) : '白', 0, 0);
  }
  ctx.restore();
}

function onFolded() {
  $('btnVerify').disabled = false;
  $('foldStatus').textContent += ' —— 已折成帖,请逐页核对';
}

/* 逐页核对:纸叠自上而下应为本帖页序 */
function verify() {
  const st = foldState;
  const stack = st.stacks[0][0];
  const out = [];
  let ok = true;
  // 本帖页码集合,核对是否按 (首叶正,首叶背,次叶正,...) 的顺序连续出现
  const pages = stack.map(p => p.page);
  const sorted = pages.filter(p => p).sort((a, b) => a - b);
  for (let i = 0; i < sorted.length - 1; i++) {
    if (sorted[i + 1] !== sorted[i] + 1) { ok = false; break; }
  }
  // 每一叶的正背必须相邻且奇前偶后
  for (let i = 0; i + 1 < pages.length; i += 2) {
    const a = pages[i], b = pages[i + 1];
    if (a && b && !(a % 2 === 1 && b === a + 1)) ok = false;
  }
  out.push(`<div class="${ok ? 'ok' : 'bad'}">` +
    (ok ? '✓ 折成后自上而下页序正确:' : '✗ 页序异常:') + '</div>');
  out.push('<div>' + pages.map((p, i) =>
    `<span>${i + 1}层→${p ? '第' + p + '页' : '白页'}</span>`).join('') + '</div>');
  $('verifyOut').innerHTML = out.join('');
}

$('btnStep').addEventListener('click', () => foldStep());
$('btnPlay').addEventListener('click', function play() {
  if (foldState.step < foldState.sig.folds.length) foldStep(play);
});
$('btnReset').addEventListener('click', resetFold);
$('btnVerify').addEventListener('click', verify);
