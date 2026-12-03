// ---------- motion-graphics scenes (type "mg") ----------
const ICON = {
 ball: `<svg viewBox="0 0 100 100"><circle cx="50" cy="50" r="46" fill="#fff" stroke="#111" stroke-width="5"/><polygon points="50,32 67,44 61,64 39,64 33,44" fill="#111"/><path d="M50 32V6M67 44L92 36M61 64L76 86M39 64L24 86M33 44L8 36" stroke="#111" stroke-width="5"/></svg>`,
 bag: `<svg viewBox="0 0 100 100"><path d="M30 92C8 92 10 50 36 36L28 20H72L64 36C90 50 92 92 70 92Z" fill="#d9a63c" stroke="#111" stroke-width="4"/><path d="M34 34H66" stroke="#111" stroke-width="5"/><text x="50" y="80" text-anchor="middle" font-family="AN" font-size="40" fill="#111">€</text></svg>`,
 briefcase: `<svg viewBox="0 0 100 100"><rect x="8" y="30" width="84" height="58" rx="8" fill="#7b4f2c" stroke="#111" stroke-width="4"/><path d="M36 30V18h28v12" fill="none" stroke="#111" stroke-width="6"/><rect x="8" y="52" width="84" height="6" fill="#111"/><rect x="43" y="47" width="14" height="16" rx="2" fill="#e0b13a" stroke="#111" stroke-width="3"/></svg>`,
 trophy: `<svg viewBox="0 0 100 100"><path d="M28 8h44v24c0 18-10 28-22 28S28 50 28 32Z" fill="#f2c94c" stroke="#111" stroke-width="4"/><path d="M28 16H12c0 16 8 22 18 22M72 16h16c0 16-8 22-18 22" fill="none" stroke="#111" stroke-width="5"/><rect x="44" y="58" width="12" height="16" fill="#e0b13a" stroke="#111" stroke-width="3"/><rect x="28" y="74" width="44" height="18" rx="3" fill="#6d4f1a" stroke="#111" stroke-width="4"/><path d="M38 16v18" stroke="#fff8" stroke-width="5" stroke-linecap="round"/></svg>`,
 bill: `<svg viewBox="0 0 160 84"><rect x="2" y="2" width="156" height="80" rx="6" fill="#e9a66f" stroke="#7a4a22" stroke-width="3"/><circle cx="80" cy="42" r="22" fill="#f6c99d" stroke="#7a4a22" stroke-width="2"/><text x="80" y="53" text-anchor="middle" font-family="AN" font-size="30" fill="#7a4a22">€</text><text x="14" y="30" font-family="AN" font-size="24" fill="#7a4a22">50</text><text x="122" y="74" font-family="AN" font-size="24" fill="#7a4a22">50</text></svg>`,
 pin: `<svg viewBox="0 0 100 130"><path d="M50 126C50 126 10 76 10 48a40 40 0 0 1 80 0c0 28-40 78-40 78Z" fill="#e53935" stroke="#fff" stroke-width="6"/><circle cx="50" cy="48" r="15" fill="#fff"/></svg>`,
 question: `<svg viewBox="0 0 100 100"><circle cx="50" cy="50" r="45" fill="#e53935" stroke="#fff" stroke-width="5"/><text x="50" y="73" text-anchor="middle" font-family="AN" font-size="64" fill="#fff">?</text></svg>`,
 xmark: `<svg viewBox="0 0 100 100"><path d="M12 12L88 88M88 12L12 88" stroke="#e53935" stroke-width="16" stroke-linecap="round"/></svg>`
};
function mgLabel(txt, size, color) { return `<div style="font-family:RU;font-size:${size || 54}px;color:${color || '#fff'};-webkit-text-stroke:7px #000;paint-order:stroke fill;text-align:center;white-space:nowrap;margin-top:14px;text-shadow:0 8px 20px rgba(0,0,0,.6)">${txt}</div>`; }
function mgHTML(sh) {
  let h = `<div class="layer" style="background:radial-gradient(ellipse at 50% 42%,#262b33 0%,#090a0c 72%)"></div>
  <div class="layer" style="opacity:.10;background-image:radial-gradient(#fff 1.5px,transparent 1.6px);background-size:44px 44px"></div><div class="layer kb">`;
  (sh.els || []).forEach((e, i) => {
    const id = `mge${i}`;
    if (e.kind === 'avatar') {
      h += `<div class="mge" id="${id}" style="position:absolute;left:${e.x - e.r}px;top:${e.y - e.r}px;width:${2 * e.r}px;opacity:0"><div style="width:${2 * e.r}px;height:${2 * e.r}px;border-radius:50%;overflow:hidden;border:${e.ring || 12}px solid ${e.ringColor || '#fff'};box-shadow:0 20px 50px rgba(0,0,0,.7);background:#fff"><img src="${e.src}" style="width:100%;height:100%;object-fit:${e.fit || 'cover'};${e.pad ? 'padding:' + e.pad + 'px;' : ''}filter:${e.filter || 'none'}"></div>${e.label ? mgLabel(e.label, e.lsize, e.lcolor) : ''}</div>`;
    } else if (e.kind === 'icon') {
      h += `<div class="mge" id="${id}" style="position:absolute;left:${e.x - e.size / 2}px;top:${e.y - e.size / 2}px;width:${e.size}px;opacity:0"><div style="width:${e.size}px;height:${e.size * (e.name === 'pin' ? 1.3 : 1)}px;filter:drop-shadow(0 14px 22px rgba(0,0,0,.6))">${ICON[e.name]}</div>${e.label ? mgLabel(e.label, e.lsize, e.lcolor) : ''}</div>`;
    } else if (e.kind === 'bills') {
      const r = rnd(e.seed || 3); for (let k = 0; k < (e.count || 14); k++) {
        h += `<div class="bill" data-g="${i}" data-k="${k}" data-r1="${r()}" data-r2="${r()}" data-r3="${r()}" style="position:absolute;left:0;top:0;width:${e.w || 220}px;opacity:0">${ICON.bill}</div>`; }
    } else if (e.kind === 'arrow') {
      h += `<svg class="layer" width="1920" height="1080" style="overflow:visible"><path id="${id}p" d="${e.d}" fill="none" stroke="${e.color || '#fff'}" stroke-width="12" stroke-linecap="round" stroke-dasharray="${e.dash || 'none'}"/><polygon id="${id}h" points="0,-22 44,0 0,22" fill="${e.color || '#fff'}"/></svg>`;
    } else if (e.kind === 'map') {
      h += `<div class="mge" id="${id}" style="position:absolute;inset:0;transform-origin:${META.map.pin[0]}px ${META.map.pin[1]}px"><svg width="1920" height="1080" style="position:absolute;inset:0"><path d="${META.map.d}" fill="#2c333c" stroke="#fff" stroke-width="5" stroke-linejoin="round" style="filter:drop-shadow(0 20px 40px rgba(0,0,0,.8))"/></svg>
        <div id="${id}pin" style="position:absolute;left:${META.map.pin[0] - 45}px;top:${META.map.pin[1] - 117}px;width:90px;opacity:0;transform-origin:50% 100%">${ICON.pin}</div>
        <div id="${id}ring" style="position:absolute;left:${META.map.pin[0] - 60}px;top:${META.map.pin[1] - 22}px;width:120px;height:44px;border-radius:50%;border:5px solid #e53935;opacity:0"></div>
        <div id="${id}lab" style="position:absolute;left:${META.map.pin[0] + 60}px;top:${META.map.pin[1] - 110}px;opacity:0">${mgLabel(e.label || '', 62)}</div></div>`;
    } else if (e.kind === 'donut') {
      const C = 2 * Math.PI * e.r;
      h += `<div class="mge" id="${id}" style="position:absolute;left:${e.x - e.r - 40}px;top:${e.y - e.r - 40}px;width:${2 * e.r + 80}px;opacity:0"><svg width="${2 * e.r + 80}" height="${2 * e.r + 80}"><circle cx="${e.r + 40}" cy="${e.r + 40}" r="${e.r}" fill="none" stroke="#3a3f47" stroke-width="56"/><circle id="${id}c" cx="${e.r + 40}" cy="${e.r + 40}" r="${e.r}" fill="none" stroke="${e.color || '#ffd54a'}" stroke-width="56" stroke-dasharray="${C}" stroke-dashoffset="${C}" transform="rotate(-90 ${e.r + 40} ${e.r + 40})"/></svg>
        <div id="${id}v" style="position:absolute;left:0;right:0;top:${e.r + 40 - 95}px;text-align:center;font-family:AN;font-size:170px;line-height:1;color:#fff;-webkit-text-stroke:10px #000;paint-order:stroke fill">0%</div>${e.label ? mgLabel(e.label, 60) : ''}</div>`;
    } else if (e.kind === 'table') {
      h += `<div class="mge" id="${id}" style="position:absolute;left:${e.x}px;top:${e.y}px;width:${e.w || 1100}px;opacity:0">${e.title ? `<div style="font-family:MR;font-weight:800;font-size:40px;letter-spacing:.14em;color:#bbb;margin-bottom:18px">${e.title}</div>` : ''}`;
      e.rows.forEach((r, k) => { h += `<div class="trow" data-g="${i}" data-k="${k}" style="display:flex;align-items:center;height:120px;margin-bottom:16px;border-radius:12px;padding:0 34px;font-family:RU;font-size:62px;color:${r[2] ? '#111' : '#fff'};background:${r[2] ? 'linear-gradient(90deg,#f3f5f8,#aeb6c2)' : 'rgba(255,255,255,.08)'};box-shadow:${r[2] ? '0 16px 40px rgba(0,0,0,.6)' : 'none'};opacity:0"><span style="width:110px;font-family:AN;font-size:80px">${r[0]}</span><span>${r[1]}</span></div>`; });
      h += `</div>`;
    } else if (e.kind === 'chartdown') {
      h += `<svg class="layer" width="1920" height="1080"><g opacity=".25" stroke="#fff" stroke-width="2">${[0, 1, 2, 3, 4].map(k => `<line x1="${e.x}" y1="${e.y + k * e.h / 4}" x2="${e.x + e.w}" y2="${e.y + k * e.h / 4}"/>`).join('')}</g><path id="${id}p" d="${e.d}" fill="none" stroke="${e.color || '#ff3b30'}" stroke-width="16" stroke-linejoin="round" stroke-linecap="round" style="filter:drop-shadow(0 0 18px rgba(255,59,48,.6))"/><polygon id="${id}h" points="0,-28 52,0 0,28" fill="${e.color || '#ff3b30'}"/></svg>`;
    } else if (e.kind === 'bubble') {
      h += `<div class="mge" id="${id}" style="position:absolute;left:${e.x}px;top:${e.y}px;max-width:${e.w || 760}px;opacity:0;transform-origin:${e.tail === 'right' ? '100%' : '0%'} 100%"><div style="position:relative;background:#fff;border-radius:34px;padding:26px 40px 32px;font-family:RU;font-size:${e.size || 58}px;line-height:1.15;color:#111;box-shadow:0 20px 50px rgba(0,0,0,.6)">${e.text}<div style="position:absolute;${e.tail === 'right' ? 'right:60px' : 'left:60px'};bottom:-38px;width:0;height:0;border-left:30px solid transparent;border-right:30px solid transparent;border-top:44px solid #fff"></div></div>${e.src ? `<div style="font-family:MR;font-weight:800;font-size:26px;letter-spacing:.12em;color:#aaa;margin-top:50px;${e.tail === 'right' ? 'text-align:right' : ''}">${e.src}</div>` : ''}</div>`;
    } else if (e.kind === 'calendar') {
      // blanks = empty cells before day 1 in a Monday-first grid (e.g. November 2015 starts on Sunday -> 6)
      let cells = ''; const blanks = e.blanks ?? 0, days = e.days || 30;
      for (let k = 0; k < blanks; k++) cells += `<div></div>`;
      for (let dd = 1; dd <= days; dd++) cells += `<div style="position:relative;font-family:AN;font-size:46px;color:${dd === e.day ? '#e53935' : '#333'}">${dd}${dd === e.day ? `<svg id="${id}circ" width="110" height="90" style="position:absolute;left:50%;top:50%;transform:translate(-50%,-50%);overflow:visible"><ellipse cx="55" cy="45" rx="48" ry="38" fill="none" stroke="#e53935" stroke-width="7" stroke-dasharray="300" stroke-dashoffset="300"/></svg>` : ''}</div>`;
      const wd = e.weekdays || ['ПН', 'ВТ', 'СР', 'ЧТ', 'ПТ', 'СБ', 'НД'];
      h += `<div class="mge" id="${id}" style="position:absolute;left:${e.x}px;top:${e.y}px;width:760px;opacity:0;border-radius:22px;overflow:hidden;background:#fff;box-shadow:0 30px 70px rgba(0,0,0,.75)"><div style="background:#d32f2f;color:#fff;font-family:RU;font-size:66px;text-align:center;padding:22px 0">${e.title}</div>
        <div style="display:grid;grid-template-columns:repeat(7,1fr);gap:10px 0;padding:26px 24px 34px;text-align:center;font-family:MR;font-weight:800;font-size:26px;color:#999">${wd.map(x => `<div>${x}</div>`).join('')}${cells}</div></div>`;
    } else if (e.kind === 'photo') {
      h += `<div class="mge" id="${id}" style="position:absolute;left:${e.x}px;top:${e.y}px;width:${e.w}px;height:${e.h}px;opacity:0;background:#f3f1ea;padding:14px;box-shadow:0 24px 50px rgba(0,0,0,.7)"><img src="${e.src}" style="width:100%;height:100%;object-fit:cover;filter:${e.filter || 'none'}"></div>`;
    }
  });
  return h + `</div>`;
}
function mgUpdate(sh, t) {
  (sh.els || []).forEach((e, i) => {
    const id = `mge${i}`, el = document.getElementById(id), q = t - e.t, p = cl(q / (e.dur || 0.32));
    let op = t < e.t ? 0 : cl(q / 0.08), out = 1;
    if (e.t1 && t > e.t1) out = 1 - cl((t - e.t1) / 0.2);
    if (el && ['avatar', 'icon', 'donut', 'table', 'bubble', 'calendar', 'photo'].includes(e.kind)) {
      const s = t < e.t ? 0.3 : (e.anim === 'drop' ? 1 : 0.35 + 0.65 * eBack(p));
      const dy = e.anim === 'drop' ? -500 * (1 - eOut(p)) : 0;
      el.style.opacity = op * out; el.style.transform = `translateY(${dy}px) scale(${s}) rotate(${e.rot || 0}deg)`;
    }
    if (e.kind === 'donut') { const c = document.getElementById(id + 'c'), C = 2 * Math.PI * e.r, k = eOut(cl((t - e.t - 0.15) / 0.9));
      c.style.strokeDashoffset = C * (1 - k * e.value / 100); document.getElementById(id + 'v').textContent = Math.round(e.value * k) + '%'; }
    if (e.kind === 'table') document.querySelectorAll(`.trow[data-g="${i}"]`).forEach(r => { const k = +r.dataset.k, tk = e.t + 0.15 + k * (e.stagger || 0.35), pk = eOut(cl((t - tk) / 0.3));
      r.style.opacity = t < tk ? 0 : pk; r.style.transform = `translateX(${-140 * (1 - pk)}px) scale(${e.rows[k][2] && t > tk + 0.3 ? 1 + 0.04 * Math.sin(Math.min(1, (t - tk - 0.3) / 0.4) * Math.PI) : 1})`; });
    if (e.kind === 'calendar') { const c = document.querySelector(`#${id}circ ellipse`); if (c) c.style.strokeDashoffset = 300 * (1 - eOut(cl((t - e.t - 0.5) / 0.45))); }
    if (e.kind === 'arrow' || e.kind === 'chartdown') drawPath(id + 'p', id + 'h', t, e.t, e.dur || 0.6);
    if (e.kind === 'map') { const z = e.zoom || [1, 1.6], k = eInOut(cl((t - e.t) / (e.zdur || 1.4)));
      el.style.opacity = cl(q / 0.15); el.style.transform = `scale(${z[0] + (z[1] - z[0]) * k})`;
      const pt = e.t + (e.pinAt || 0.5), pp = cl((t - pt) / 0.3), pin = document.getElementById(id + 'pin');
      pin.style.opacity = t < pt ? 0 : 1; pin.style.transform = `translateY(${-160 * (1 - eOut(pp))}px) scale(${1 / (z[0] + (z[1] - z[0]) * k)})`;
      const ring = document.getElementById(id + 'ring'), rp = ((t - pt - 0.3) % 1 + 1) % 1; ring.style.opacity = t < pt + 0.3 ? 0 : 1 - rp; ring.style.transform = `scale(${0.6 + rp * 1.2})`;
      const lab = document.getElementById(id + 'lab'), lp = cl((t - pt - 0.25) / 0.25); lab.style.opacity = lp; lab.style.transform = `scale(${(0.6 + 0.4 * eBack(lp)) / (z[0] + (z[1] - z[0]) * k)})`; lab.style.transformOrigin = '0 50%'; }
    if (e.kind === 'bills') document.querySelectorAll(`.bill[data-g="${i}"]`).forEach(b => {
      const k = +b.dataset.k, r1 = +b.dataset.r1, r2 = +b.dataset.r2, r3 = +b.dataset.r3, st = e.t + k * (e.stagger || 0.09), d = e.fly || 1.2, pk = (t - st) / d;
      if (pk < 0 || pk > 1) { b.style.opacity = 0; return; }
      let x, y, rot;
      if (e.mode === 'flow') { const [x0, y0] = e.from, [x1, y1] = e.to, cx = (x0 + x1) / 2 + (r1 - .5) * 200, cy = Math.min(y0, y1) - 260 - r2 * 160, u = eInOut(pk);
        x = (1 - u) * (1 - u) * x0 + 2 * (1 - u) * u * cx + u * u * x1; y = (1 - u) * (1 - u) * y0 + 2 * (1 - u) * u * cy + u * u * y1; rot = (r3 - .5) * 120 * u; }
      else { x = 80 + r1 * 1760; y = -160 + pk * 1300; rot = (r2 - .5) * 70 + pk * (r3 - .5) * 300; }
      b.style.opacity = pk < .1 ? pk / .1 : pk > .9 ? (1 - pk) / .1 : 1; b.style.transform = `translate(${x - 110}px,${y - 58}px) rotate(${rot}deg) scale(${e.mode === 'flow' ? 0.5 + 0.5 * Math.sin(pk * Math.PI) : 1})`; });
  });
}
function drawPath(pid, hid, t, t0, d) {
  const p = document.getElementById(pid), h = document.getElementById(hid); if (!p) return;
  const L = p.getTotalLength(), k = eOut(cl((t - t0) / d));
  if (!p.getAttribute('stroke-dasharray') || p.getAttribute('stroke-dasharray') === 'none') { p.style.strokeDasharray = L; p.style.strokeDashoffset = L * (1 - k); }
  p.style.opacity = t < t0 ? 0 : 1;
  if (h) { if (k <= 0.02) { h.style.opacity = 0; return; }
    const a = p.getPointAtLength(L * k), b = p.getPointAtLength(Math.max(0, L * k - 6));
    h.setAttribute('transform', `translate(${a.x},${a.y}) rotate(${Math.atan2(a.y - b.y, a.x - b.x) * 180 / Math.PI})`); h.style.opacity = 1; }
}
