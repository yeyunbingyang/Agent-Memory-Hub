// 由用户提供的新版星图绘制逻辑适配，仅保留本地画布与配色。
export const STAR_FX_TYPES = [
  { id: 'neural', icon: '✦', name: '神经星核' },
  { id: 'galaxy', icon: '◌', name: '旋涡星系' },
  { id: 'quantum', icon: '⚛', name: '量子环轨' },
  { id: 'blackhole', icon: '◉', name: '黑洞视界' },
  { id: 'supernova', icon: '✺', name: '超新星脉' }
];

export const THEME_PRESETS = [
  { id: 'bluepurple', name: '蓝紫星云', c1: '#38bdf8', c2: '#6366f1', c3: '#c084fc', wire: '#818cf8' },
  { id: 'warmgold', name: '暖金突触', c1: '#fef08a', c2: '#f59e0b', c3: '#fb923c', wire: '#94a3b8' },
  { id: 'emerald', name: '极光翡翠', c1: '#6ee7b7', c2: '#10b981', c3: '#38bdf8', wire: '#34d399' },
  { id: 'cyber', name: '赛博洋红', c1: '#f472b6', c2: '#a855f7', c3: '#38bdf8', wire: '#e879f9' }
];
function hexToRgb(hex) {
  const clean = String(hex || '#6366f1').replace('#', '');
  const full = clean.length === 3 ? clean.split('').map(c => c + c).join('') : clean.padEnd(6, '0');
  const num = parseInt(full, 16);
  return [(num >> 16) & 255, (num >> 8) & 255, num & 255];
}
function project3D(x, y, z, rx, ry, cx, cy, fov) {
  const cosY = Math.cos(ry), sinY = Math.sin(ry);
  const x1 = x * cosY - z * sinY;
  const z1 = x * sinY + z * cosY;
  const cosX = Math.cos(rx), sinX = Math.sin(rx);
  const y2 = y * cosX - z1 * sinX;
  const z2 = y * sinX + z1 * cosX;
  const s = fov / Math.max(40, fov + z2);
  return { x: cx + x1 * s, y: cy + y2 * s, z: z2, s };
}

export function createGeometry(modules) {
  const starEngine = {mouse:{active:false},trail:[],beams:[],shockwaves:[],crossArcs:[]}
  // 固定初始分布，往返时不会重新随机排列星尘。
  let seed = 437
  function random() {
    seed = seed * 16807 % 2147483647
    return seed / 2147483647
  }
  starEngine.sparks = [];
  for (let i = 0; i < 165; i++) {
    const u = random(), v = random();
    const th = u * Math.PI * 2, ph = Math.acos(2 * v - 1);
    const r = 14 + Math.pow(random(), 0.72) * 74;
    starEngine.sparks.push({
      x: r * Math.sin(ph) * Math.cos(th),
      y: r * Math.cos(ph),
      z: r * Math.sin(ph) * Math.sin(th),
      tier: i % 3, size: 1.2 + random() * 2.3, phase: random() * Math.PI * 2
    });
  }

  starEngine.rays = [];
  for (let i = 0; i < 52; i++) {
    const th = random() * Math.PI * 2, ph = Math.acos(2 * random() - 1);
    const dx = Math.sin(ph) * Math.cos(th), dy = Math.cos(ph), dz = Math.sin(ph) * Math.sin(th);
    const r1 = 92, r2 = 128 + random() * 80;
    starEngine.rays.push({ x1: dx * r1, y1: dy * r1, z1: dz * r1, x2: dx * r2, y2: dy * r2, z2: dz * r2 });
  }

  starEngine.dust = [];
  for (let i = 0; i < 90; i++) {
    starEngine.dust.push({
      x: (random() - 0.5) * 950, y: (random() - 0.5) * 680, z: (random() - 0.5) * 520,
      s: 0.7 + random() * 1.4, a: 0.14 + random() * 0.34
    });
  }

  starEngine.satClouds = modules.map(cat => {
    const pts = [];
    for (let k = 0; k < 28; k++) {
      const a = random() * Math.PI * 2, rr = random() * 22;
      pts.push({ ox: Math.cos(a) * rr, oy: Math.sin(a) * rr * 0.72 + (k > 20 ? 12 + random() * 14 : 0), s: 0.9 + random() * 1.4 });
    }
    return {cat,pts,hoverScale:1}
  })
  // 三臂旋涡
  starEngine.galaxyPts = [];
  for (let i = 0; i < 360; i++) {
    const arm = i % 3;
    const dist = 16 + Math.pow(random(), 0.72) * 145;
    const baseAng = (arm / 3) * Math.PI * 2 + dist * 0.036;
    const a = baseAng + (random() - 0.5) * (0.45 + dist * 0.004);
    starEngine.galaxyPts.push({
      x: Math.cos(a) * dist,
      y: (random() - 0.5) * (14 * (1 - dist / 180) + 3),
      z: Math.sin(a) * dist,
      tier: i % 3, size: 1.0 + random() * 2.1, phase: random() * Math.PI * 2
    });
  }

  // 量子轨道
  starEngine.quantumOrbits = [
    { rx: 0.35, rz: 0.25, r: 96, speed: 0.0022, tier: 0 },
    { rx: -0.95, rz: 0.62, r: 108, speed: -0.0018, tier: 1 },
    { rx: 1.15, rz: -0.78, r: 120, speed: 0.0015, tier: 2 },
    { rx: -0.25, rz: -1.2, r: 82, speed: 0.0027, tier: 0 }
  ];

  // 黑洞吸积盘
  starEngine.bhDisk = [];
  for (let i = 0; i < 280; i++) {
    const r = 56 + Math.pow(random(), 0.65) * 112;
    starEngine.bhDisk.push({
      r, a: random() * Math.PI * 2,
      speed: 0.0005 + (60 / (r * r)) * 0.08,
      yOff: (random() - 0.5) * 8,
      tier: r < 78 ? 2 : (r < 115 ? 1 : 0),
      size: 1.0 + random() * 1.9
    });
  }

  // 超新星射流
  starEngine.burstStreaks = [];
  for (let i = 0; i < 90; i++) {
    const th = random() * Math.PI * 2, ph = Math.acos(2 * random() - 1);
    starEngine.burstStreaks.push({
      dx: Math.sin(ph) * Math.cos(th), dy: Math.cos(ph), dz: Math.sin(ph) * Math.sin(th),
      offset: random(), speed: 0.00035 + random() * 0.0005, tier: i % 3
    });
  }
  return starEngine
}

export function drawMiniCore(canvas,t,theme,sparks) {
  if (!canvas) return;
  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  const size = 150;
  if (canvas.width !== size * dpr || canvas.height !== size * dpr) {
    canvas.width = size * dpr;
    canvas.height = size * dpr;
  }
  const ctx = canvas.getContext('2d');
  if (!ctx) return
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, size, size);

  const cx = size * 0.5, cy = size * 0.5, fov = 260;
  const rx = 0.25, ry = t * 0.0012;
  const [r1, g1, b1] = hexToRgb(theme.c1);
  const [r2, g2, b2] = hexToRgb(theme.c2);
  const [r3, g3, b3] = hexToRgb(theme.c3);
  const [wr, wg, wb] = hexToRgb(theme.wire);
  const cols = [[r1, g1, b1], [r2, g2, b2], [r3, g3, b3]];

  const halo = ctx.createRadialGradient(cx, cy, 4, cx, cy, 58);
  halo.addColorStop(0, 'rgba(' + r3 + ',' + g3 + ',' + b3 + ',0.45)');
  halo.addColorStop(0.5, 'rgba(' + r2 + ',' + g2 + ',' + b2 + ',0.2)');
  halo.addColorStop(1, 'rgba(8,9,12,0)');
  ctx.fillStyle = halo;
  ctx.beginPath(); ctx.arc(cx, cy, 60, 0, Math.PI * 2); ctx.fill();

  ctx.strokeStyle = 'rgba(' + wr + ',' + wg + ',' + wb + ',0.32)';
  ctx.lineWidth = 0.8;
  const R = 36;
  for (let lat = -45; lat <= 45; lat += 45) {
    const phi = (lat * Math.PI) / 180, rr = Math.cos(phi) * R, yy = Math.sin(phi) * R;
    ctx.beginPath();
    for (let i = 0; i <= 20; i++) {
      const a = (i / 20) * Math.PI * 2;
      const p = project3D(Math.cos(a) * rr, yy, Math.sin(a) * rr, rx, ry, cx, cy, fov);
      if (i === 0) ctx.moveTo(p.x, p.y); else ctx.lineTo(p.x, p.y);
    }
    ctx.stroke();
  }
  for (let lon = 0; lon < 180; lon += 60) {
    const th = (lon * Math.PI) / 180;
    ctx.beginPath();
    for (let i = 0; i <= 20; i++) {
      const a = (i / 20) * Math.PI * 2;
      const p = project3D(Math.cos(a) * R * Math.cos(th), Math.sin(a) * R, Math.cos(a) * R * Math.sin(th), rx, ry, cx, cy, fov);
      if (i === 0) ctx.moveTo(p.x, p.y); else ctx.lineTo(p.x, p.y);
    }
    ctx.stroke();
  }

  const count = Math.min(48, sparks.length);
  for (let i = 0; i < count; i++) {
    const sp = sparks[i];
    const p = project3D(sp.x * 0.36, sp.y * 0.36, sp.z * 0.36, rx, ry * 1.4, cx, cy, fov);
    const c = cols[sp.tier];
    ctx.fillStyle = 'rgba(' + c[0] + ',' + c[1] + ',' + c[2] + ',0.9)';
    ctx.beginPath(); ctx.arc(p.x, p.y, sp.size * 0.72 * p.s, 0, Math.PI * 2); ctx.fill();
  }
}

export function drawScene(ctx,starEngine,view,satProj) {
  const {t,w,h,cx,cy,rx,ry,prog,coreScale,theme,fx,focus}=view
  const fov=560
  const pulse = (1 + Math.sin(t * 0.0024) * 0.04) * coreScale;

  const [r1, g1, b1] = hexToRgb(theme.c1);
  const [r2, g2, b2] = hexToRgb(theme.c2);
  const [r3, g3, b3] = hexToRgb(theme.c3);
  const [wr, wg, wb] = hexToRgb(theme.wire);
  const cols = [[r1, g1, b1], [r2, g2, b2], [r3, g3, b3]];

  // 鼠标排斥附近星尘
  const mx = starEngine.mouse.x, my = starEngine.mouse.y, mActive = starEngine.mouse.active;
  starEngine.dust.forEach(d => {
    const p = project3D(d.x, d.y, d.z, rx * 0.35, ry * 0.35, w * 0.5, h * 0.5, fov);
    let px = p.x, py = p.y;
    if (mActive) {
      const dx = px - mx, dy = py - my;
      const dist = Math.hypot(dx, dy);
      if (dist < 130 && dist > 1) {
        const push = (1 - dist / 130) * 26;
        px += (dx / dist) * push;
        py += (dy / dist) * push;
      }
    }
    ctx.fillStyle = 'rgba(203, 213, 225, ' + (d.a * (1 - prog * 0.6)) + ')';
    ctx.beginPath(); ctx.arc(px, py, d.s * p.s, 0, Math.PI * 2); ctx.fill();
  });

  // 指针拖尾
  for (let i = starEngine.trail.length - 1; i >= 0; i--) {
    const tr = starEngine.trail[i];
    tr.life -= 0.08;
    if (tr.life <= 0) { starEngine.trail.splice(i, 1); continue; }
    ctx.fillStyle = 'rgba(' + r1 + ',' + g1 + ',' + b1 + ',' + (tr.life * 0.38) + ')';
    ctx.beginPath(); ctx.arc(tr.x, tr.y, tr.r * tr.life, 0, Math.PI * 2); ctx.fill();
  }

  // 查询扫描波
  let scanRadius = -1;
  if (starEngine.scanWave) {
    const elapsed = t - starEngine.scanWave.start;
    const pScan = elapsed / starEngine.scanWave.dur;
    if (pScan >= 1) {
      starEngine.scanWave = null;
    } else {
      scanRadius = pScan * Math.max(w, h) * 0.58;
      const alpha = (1 - pScan) * 0.72;
      const grad = ctx.createRadialGradient(cx, cy, Math.max(1, scanRadius - 42), cx, cy, scanRadius + 4);
      grad.addColorStop(0, 'rgba(' + r1 + ',' + g1 + ',' + b1 + ',0)');
      grad.addColorStop(0.85, 'rgba(' + r1 + ',' + g1 + ',' + b1 + ',' + (alpha * 0.35) + ')');
      grad.addColorStop(1, 'rgba(' + r3 + ',' + g3 + ',' + b3 + ',' + alpha + ')');
      ctx.fillStyle = grad;
      ctx.beginPath(); ctx.arc(cx, cy, scanRadius + 4, 0, Math.PI * 2); ctx.fill();
      ctx.strokeStyle = 'rgba(' + r1 + ',' + g1 + ',' + b1 + ',' + alpha + ')';
      ctx.lineWidth = 2;
      ctx.beginPath(); ctx.arc(cx, cy, scanRadius, 0, Math.PI * 2); ctx.stroke();
    }
  }
  for(const sp of satProj){
    sp.hitByScan=scanRadius>0 && Math.abs(Math.hypot(sp.sx-cx,sp.sy-cy)-scanRadius)<48
  }
  // 真实关系的跨模块弧线
  if (prog < 0.85) {
    starEngine.crossArcs.forEach((arc, idx) => {
      const A = satProj[arc.aIdx], B = satProj[arc.bIdx];
      if (!A || !B) return;
      const isHot = starEngine.hoverCatId && (arc.aId === starEngine.hoverCatId || arc.bId === starEngine.hoverCatId);
      const dimmed = focus && focus !== arc.aId && focus !== arc.bId;
      const baseAlpha = dimmed ? 0.03 : (isHot ? 0.62 : 0.14);
      const mxArc = (A.sx + B.sx) * 0.5 + (cx - (A.sx + B.sx) * 0.5) * 0.28;
      const myArc = (A.sy + B.sy) * 0.5 + (cy - (A.sy + B.sy) * 0.5) * 0.28 - 22;

      ctx.strokeStyle = isHot
        ? 'rgba(' + r1 + ',' + g1 + ',' + b1 + ',' + (baseAlpha * (1 - prog)) + ')'
        : 'rgba(' + wr + ',' + wg + ',' + wb + ',' + (baseAlpha * (1 - prog)) + ')';
      ctx.lineWidth = (isHot ? 1.8 : 0.9) + Math.min(1.1, Math.log2(arc.weight)*0.16);
      ctx.beginPath(); ctx.moveTo(A.sx, A.sy); ctx.quadraticCurveTo(mxArc, myArc, B.sx, B.sy); ctx.stroke();

      // 沿弧线移动的光点
      const u = ((t * (isHot ? 0.00095 : 0.00032) + idx * 0.27) % 1);
      const inv = 1 - u;
      const px = inv * inv * A.sx + 2 * inv * u * mxArc + u * u * B.sx;
      const py = inv * inv * A.sy + 2 * inv * u * myArc + u * u * B.sy;
      ctx.fillStyle = 'rgba(' + r1 + ',' + g1 + ',' + b1 + ',' + ((isHot ? 0.95 : 0.42) * (1 - prog)) + ')';
      ctx.beginPath(); ctx.arc(px, py, isHot ? 3 : 1.7, 0, Math.PI * 2); ctx.fill();
    });
  }

  // 星核与外围模块的连接
  satProj.forEach((sp, idx) => {
    const [cr, cg, cb] = hexToRgb(sp.sat.cat.color);
    const isFocus = !focus || focus === sp.sat.cat.kind;
    const isHover = starEngine.hoverCatId === sp.sat.cat.kind;
    const alpha = (isFocus ? (isHover ? 0.85 : 0.36) : 0.08) * (1 - prog * 0.65);
    const ctrlX = (cx + sp.sx) * 0.5 + Math.sin(t * 0.001 + idx) * 18;
    const ctrlY = (cy + sp.sy) * 0.5 - 16;

    ctx.strokeStyle = 'rgba(' + cr + ',' + cg + ',' + cb + ',' + alpha + ')';
    ctx.lineWidth = isHover ? 2 : 1.15;
    ctx.beginPath();
    if (fx === 'supernova') {
      ctx.moveTo(cx, cy);
      const steps = 6;
      for (let k = 1; k < steps; k++) {
        const f = k / steps;
        const jx = (Math.sin(t * 0.014 + idx * 7 + k * 3) * 8) * coreScale;
        const jy = (Math.cos(t * 0.012 + idx * 5 + k * 4) * 8) * coreScale;
        ctx.lineTo(cx + (sp.sx - cx) * f + jx, cy + (sp.sy - cy) * f + jy);
      }
      ctx.lineTo(sp.sx, sp.sy);
    } else if (fx === 'quantum') {
      ctx.moveTo(cx, cy);
      const segs = 14;
      for (let k = 1; k <= segs; k++) {
        const f = k / segs;
        const wave = Math.sin(f * Math.PI * 4 - t * 0.006 + idx) * 7 * Math.sin(f * Math.PI);
        const nx = -(sp.sy - cy) / Math.max(1, Math.hypot(sp.sx - cx, sp.sy - cy));
        const ny = (sp.sx - cx) / Math.max(1, Math.hypot(sp.sx - cx, sp.sy - cy));
        ctx.lineTo(cx + (sp.sx - cx) * f + nx * wave, cy + (sp.sy - cy) * f + ny * wave);
      }
    } else {
      ctx.moveTo(cx, cy);
      ctx.quadraticCurveTo(ctrlX, ctrlY, sp.sx, sp.sy);
    }
    ctx.stroke();

    // 双重能量脉冲
    if (isFocus && prog < 0.7) {
      for (let pIdx = 0; pIdx < 2; pIdx++) {
        const u = ((t * 0.00042 + idx * 0.19 + pIdx * 0.5) % 1);
        const inv = 1 - u;
        const px = inv * inv * cx + 2 * inv * u * ctrlX + u * u * sp.sx;
        const py = inv * inv * cy + 2 * inv * u * ctrlY + u * u * sp.sy;
        ctx.fillStyle = 'rgba(' + cr + ',' + cg + ',' + cb + ',0.92)';
        ctx.beginPath(); ctx.arc(px, py, isHover ? 3.4 : 2.3, 0, Math.PI * 2); ctx.fill();
      }
    }
  });

  // 五种星核模式
  if (fx === 'neural') {
    const glow = ctx.createRadialGradient(cx, cy, 6 * coreScale, cx, cy, 128 * pulse);
    glow.addColorStop(0, 'rgba(' + r3 + ',' + g3 + ',' + b3 + ',0.52)');
    glow.addColorStop(0.38, 'rgba(' + r2 + ',' + g2 + ',' + b2 + ',0.24)');
    glow.addColorStop(0.72, 'rgba(' + r1 + ',' + g1 + ',' + b1 + ',0.08)');
    glow.addColorStop(1, 'rgba(8,9,12,0)');
    ctx.fillStyle = glow;
    ctx.beginPath(); ctx.arc(cx, cy, 132 * pulse, 0, Math.PI * 2); ctx.fill();

    // 径向射线
    starEngine.rays.forEach(ray => {
      const p1 = project3D(ray.x1 * coreScale, ray.y1 * coreScale, ray.z1 * coreScale, rx, ry, cx, cy, fov);
      const p2 = project3D(ray.x2 * coreScale, ray.y2 * coreScale, ray.z2 * coreScale, rx, ry, cx, cy, fov);
      ctx.strokeStyle = 'rgba(203, 213, 225, 0.16)';
      ctx.lineWidth = 0.7;
      ctx.beginPath(); ctx.moveTo(p1.x, p1.y); ctx.lineTo(p2.x, p2.y); ctx.stroke();
      ctx.fillStyle = 'rgba(226, 232, 240, 0.55)';
      ctx.beginPath(); ctx.arc(p2.x, p2.y, 1.3 * coreScale, 0, Math.PI * 2); ctx.fill();
    });

    // 球形经纬网格
    ctx.strokeStyle = 'rgba(' + wr + ',' + wg + ',' + wb + ',0.24)';
    ctx.lineWidth = 0.8;
    const R = 92 * coreScale;
    for (let lat = -60; lat <= 60; lat += 30) {
      const phi = (lat * Math.PI) / 180, rr = Math.cos(phi) * R, yy = Math.sin(phi) * R;
      ctx.beginPath();
      for (let i = 0; i <= 28; i++) {
        const a = (i / 28) * Math.PI * 2;
        const p = project3D(Math.cos(a) * rr, yy, Math.sin(a) * rr, rx, ry, cx, cy, fov);
        if (i === 0) ctx.moveTo(p.x, p.y); else ctx.lineTo(p.x, p.y);
      }
      ctx.stroke();
    }
    for (let lon = 0; lon < 180; lon += 30) {
      const th = (lon * Math.PI) / 180;
      ctx.beginPath();
      for (let i = 0; i <= 28; i++) {
        const a = (i / 28) * Math.PI * 2;
        const p = project3D(Math.cos(a) * R * Math.cos(th), Math.sin(a) * R, Math.cos(a) * R * Math.sin(th), rx, ry, cx, cy, fov);
        if (i === 0) ctx.moveTo(p.x, p.y); else ctx.lineTo(p.x, p.y);
      }
      ctx.stroke();
    }

    // 闪烁的粒子
    starEngine.sparks.forEach(sp => {
      const p = project3D(sp.x * coreScale, sp.y * coreScale, sp.z * coreScale, rx, ry * 1.25, cx, cy, fov);
      const c = cols[sp.tier];
      const tw = 0.65 + 0.35 * Math.sin(t * 0.005 + sp.phase);
      ctx.fillStyle = 'rgba(' + c[0] + ',' + c[1] + ',' + c[2] + ',' + tw + ')';
      ctx.beginPath(); ctx.arc(p.x, p.y, sp.size * p.s * coreScale, 0, Math.PI * 2); ctx.fill();
    });
  } else if (fx === 'galaxy') {
    const tiltX = rx + 0.72;
    const glow = ctx.createRadialGradient(cx, cy, 4, cx, cy, 136 * pulse);
    glow.addColorStop(0, 'rgba(255,255,255,0.85)');
    glow.addColorStop(0.22, 'rgba(' + r3 + ',' + g3 + ',' + b3 + ',0.48)');
    glow.addColorStop(0.55, 'rgba(' + r2 + ',' + g2 + ',' + b2 + ',0.2)');
    glow.addColorStop(1, 'rgba(8,9,12,0)');
    ctx.fillStyle = glow;
    ctx.beginPath(); ctx.arc(cx, cy, 138 * pulse, 0, Math.PI * 2); ctx.fill();

    starEngine.galaxyPts.forEach(gp => {
      const p = project3D(gp.x * coreScale, gp.y * coreScale, gp.z * coreScale, tiltX, ry * 1.6, cx, cy, fov);
      const c = cols[gp.tier];
      const tw = 0.55 + 0.45 * Math.sin(t * 0.004 + gp.phase);
      ctx.fillStyle = 'rgba(' + c[0] + ',' + c[1] + ',' + c[2] + ',' + tw + ')';
      ctx.beginPath(); ctx.arc(p.x, p.y, gp.size * p.s * coreScale, 0, Math.PI * 2); ctx.fill();
    });
  } else if (fx === 'quantum') {
    const glow = ctx.createRadialGradient(cx, cy, 4, cx, cy, 92 * pulse);
    glow.addColorStop(0, 'rgba(255,255,255,0.9)');
    glow.addColorStop(0.35, 'rgba(' + r1 + ',' + g1 + ',' + b1 + ',0.55)');
    glow.addColorStop(1, 'rgba(8,9,12,0)');
    ctx.fillStyle = glow;
    ctx.beginPath(); ctx.arc(cx, cy, 94 * pulse, 0, Math.PI * 2); ctx.fill();

    starEngine.quantumOrbits.forEach((orb, idx) => {
      const c = cols[orb.tier];
      ctx.strokeStyle = 'rgba(' + c[0] + ',' + c[1] + ',' + c[2] + ',0.38)';
      ctx.lineWidth = 1.25;
      ctx.beginPath();
      for (let i = 0; i <= 48; i++) {
        const a = (i / 48) * Math.PI * 2;
        const ox = Math.cos(a) * orb.r * coreScale;
        const oz = Math.sin(a) * orb.r * coreScale;
        const p = project3D(ox, 0, oz, rx + orb.rx, ry + orb.rz, cx, cy, fov);
        if (i === 0) ctx.moveTo(p.x, p.y); else ctx.lineTo(p.x, p.y);
      }
      ctx.stroke();

      // 电子与拖尾
      for (let k = 0; k < 10; k++) {
        const a = t * orb.speed + idx * 1.4 - k * 0.09;
        const ep = project3D(Math.cos(a) * orb.r * coreScale, 0, Math.sin(a) * orb.r * coreScale, rx + orb.rx, ry + orb.rz, cx, cy, fov);
        const alpha = (1 - k / 10) * 0.95;
        ctx.fillStyle = 'rgba(' + c[0] + ',' + c[1] + ',' + c[2] + ',' + alpha + ')';
        ctx.beginPath(); ctx.arc(ep.x, ep.y, (k === 0 ? 4.2 : 2.6 * (1 - k / 10)) * coreScale, 0, Math.PI * 2); ctx.fill();
      }
    });
  } else if (fx === 'blackhole') {
    const tiltX = rx + 0.62;
    const lens = ctx.createRadialGradient(cx, cy, 38 * coreScale, cx, cy, 138 * pulse);
    lens.addColorStop(0, 'rgba(0,0,0,0)');
    lens.addColorStop(0.28, 'rgba(' + r3 + ',' + g3 + ',' + b3 + ',0.55)');
    lens.addColorStop(0.55, 'rgba(' + r2 + ',' + g2 + ',' + b2 + ',0.24)');
    lens.addColorStop(1, 'rgba(8,9,12,0)');
    ctx.fillStyle = lens;
    ctx.beginPath(); ctx.arc(cx, cy, 142 * pulse, 0, Math.PI * 2); ctx.fill();

    const diskProjected = starEngine.bhDisk.map(dp => {
      const a = dp.a + t * dp.speed;
      const x = Math.cos(a) * dp.r * coreScale;
      const z = Math.sin(a) * dp.r * coreScale;
      const p = project3D(x, dp.yOff * coreScale, z, tiltX, ry * 0.5, cx, cy, fov);
      return { p, tier: dp.tier, size: dp.size };
    });

    diskProjected.forEach(item => {
      if (item.p.z <= 0) return;
      const c = cols[item.tier];
      ctx.fillStyle = 'rgba(' + c[0] + ',' + c[1] + ',' + c[2] + ',0.78)';
      ctx.beginPath(); ctx.arc(item.p.x, item.p.y, item.size * item.p.s * coreScale, 0, Math.PI * 2); ctx.fill();
    });

    const ehR = 46 * coreScale;
    ctx.fillStyle = '#030407';
    ctx.beginPath(); ctx.arc(cx, cy, ehR, 0, Math.PI * 2); ctx.fill();
    ctx.strokeStyle = 'rgba(' + r3 + ',' + g3 + ',' + b3 + ',0.92)';
    ctx.lineWidth = 2.4 * coreScale;
    ctx.beginPath(); ctx.arc(cx, cy, ehR + 1.5, 0, Math.PI * 2); ctx.stroke();
    ctx.strokeStyle = 'rgba(' + r1 + ',' + g1 + ',' + b1 + ',0.55)';
    ctx.lineWidth = 1.2 * coreScale;
    ctx.beginPath(); ctx.arc(cx, cy, ehR + 5.5, 0, Math.PI * 2); ctx.stroke();

    diskProjected.forEach(item => {
      if (item.p.z > 0) return;
      const c = cols[item.tier];
      ctx.fillStyle = 'rgba(' + c[0] + ',' + c[1] + ',' + c[2] + ',0.95)';
      ctx.beginPath(); ctx.arc(item.p.x, item.p.y, item.size * 1.12 * item.p.s * coreScale, 0, Math.PI * 2); ctx.fill();
    });
  } else if (fx === 'supernova') {
    const glow = ctx.createRadialGradient(cx, cy, 4, cx, cy, 145 * pulse);
    glow.addColorStop(0, 'rgba(255,255,255,0.95)');
    glow.addColorStop(0.25, 'rgba(' + r1 + ',' + g1 + ',' + b1 + ',0.6)');
    glow.addColorStop(0.6, 'rgba(' + r3 + ',' + g3 + ',' + b3 + ',0.22)');
    glow.addColorStop(1, 'rgba(8,9,12,0)');
    ctx.fillStyle = glow;
    ctx.beginPath(); ctx.arc(cx, cy, 148 * pulse, 0, Math.PI * 2); ctx.fill();

    for (let k = 0; k < 3; k++) {
      const wave = ((t * 0.00045 + k / 3) % 1);
      const rad = (24 + wave * 135) * coreScale;
      ctx.strokeStyle = 'rgba(' + r1 + ',' + g1 + ',' + b1 + ',' + ((1 - wave) * 0.65) + ')';
      ctx.lineWidth = 2 * (1 - wave) + 0.5;
      ctx.beginPath(); ctx.arc(cx, cy, rad, 0, Math.PI * 2); ctx.stroke();
    }

    starEngine.burstStreaks.forEach(st => {
      const progSt = ((t * st.speed + st.offset) % 1);
      const d1 = (18 + progSt * 120) * coreScale;
      const d2 = d1 + 26 * coreScale;
      const p1 = project3D(st.dx * d1, st.dy * d1, st.dz * d1, rx, ry, cx, cy, fov);
      const p2 = project3D(st.dx * d2, st.dy * d2, st.dz * d2, rx, ry, cx, cy, fov);
      const c = cols[st.tier];
      ctx.strokeStyle = 'rgba(' + c[0] + ',' + c[1] + ',' + c[2] + ',' + ((1 - progSt) * 0.85) + ')';
      ctx.lineWidth = 1.5 * coreScale;
      ctx.beginPath(); ctx.moveTo(p1.x, p1.y); ctx.lineTo(p2.x, p2.y); ctx.stroke();
    });
  }

  // 模块粒子云和聚焦光环
  satProj.forEach((sp, idx) => {
    const [cr, cg, cb] = hexToRgb(sp.sat.cat.color);
    const isFocus = !focus || focus === sp.sat.cat.kind;
    const isHover = starEngine.hoverCatId === sp.sat.cat.kind || sp.hitByScan;
    const targetS = isHover ? 1.42 : 1.0;
    sp.sat.hoverScale += (targetS - sp.sat.hoverScale) * 0.14;
    const breath = (1 + Math.sin(t * 0.003 + idx * 1.3) * 0.08) * sp.sat.hoverScale;

    const halo = ctx.createRadialGradient(sp.sx, sp.sy, 2, sp.sx, sp.sy, 32 * breath);
    halo.addColorStop(0, 'rgba(' + cr + ',' + cg + ',' + cb + ',' + (isFocus ? (isHover ? 0.55 : 0.28) : 0.08) + ')');
    halo.addColorStop(1, 'rgba(8,9,12,0)');
    ctx.fillStyle = halo;
    ctx.beginPath(); ctx.arc(sp.sx, sp.sy, 34 * breath, 0, Math.PI * 2); ctx.fill();

    sp.sat.pts.forEach(pt => {
      ctx.fillStyle = 'rgba(' + cr + ',' + cg + ',' + cb + ',' + (isFocus ? 0.85 : 0.22) + ')';
      ctx.beginPath();
      ctx.arc(sp.sx + pt.ox * breath, sp.sy + pt.oy * breath, pt.s, 0, Math.PI * 2);
      ctx.fill();
    });

    // 悬停或扫描命中时的旋转光环
    if (isHover && prog < 0.5) {
      ctx.save();
      ctx.translate(sp.sx, sp.sy);
      ctx.rotate(t * 0.0022);
      ctx.strokeStyle = 'rgba(' + cr + ',' + cg + ',' + cb + ',0.82)';
      ctx.lineWidth = 1.4;
      ctx.setLineDash([6, 5]);
      ctx.beginPath(); ctx.arc(0, 0, 32 * sp.sat.hoverScale * 0.85, 0, Math.PI * 2); ctx.stroke();
      ctx.setLineDash([]);
      ctx.restore();
    }
  });

  // 新资产加入时的能量束与冲击波
  const now = t;
  for (let i = starEngine.beams.length - 1; i >= 0; i--) {
    const bm = starEngine.beams[i];
    const pBm = (now - bm.start) / bm.dur;
    const target = satProj.find(sp => sp.sat.cat.kind === bm.catId);
    if (pBm >= 1 || !target) {
      if (target) starEngine.shockwaves.push({ x: target.sx, y: target.sy, color: target.sat.cat.color, start: now, dur: 760 });
      starEngine.beams.splice(i, 1);
      continue;
    }
    const bx = cx + (target.sx - cx) * pBm;
    const by = cy + (target.sy - cy) * pBm;
    const tx = cx + (target.sx - cx) * Math.max(0, pBm - 0.18);
    const ty = cy + (target.sy - cy) * Math.max(0, pBm - 0.18);
    ctx.strokeStyle = 'rgba(255,255,255,0.95)';
    ctx.lineWidth = 3;
    ctx.beginPath(); ctx.moveTo(tx, ty); ctx.lineTo(bx, by); ctx.stroke();
    ctx.fillStyle = '#fff';
    ctx.beginPath(); ctx.arc(bx, by, 4.5, 0, Math.PI * 2); ctx.fill();
  }

  for (let i = starEngine.shockwaves.length - 1; i >= 0; i--) {
    const sw = starEngine.shockwaves[i];
    const pSw = (now - sw.start) / sw.dur;
    if (pSw >= 1) { starEngine.shockwaves.splice(i, 1); continue; }
    const [cr, cg, cb] = hexToRgb(sw.color);
    ctx.strokeStyle = 'rgba(' + cr + ',' + cg + ',' + cb + ',' + ((1 - pSw) * 0.9) + ')';
    ctx.lineWidth = 2.4 * (1 - pSw) + 0.6;
    ctx.beginPath(); ctx.arc(sw.x, sw.y, 14 + pSw * 68, 0, Math.PI * 2); ctx.stroke();
    ctx.strokeStyle = 'rgba(255,255,255,' + ((1 - pSw) * 0.65) + ')';
    ctx.lineWidth = 1.2;
    ctx.beginPath(); ctx.arc(sw.x, sw.y, 8 + pSw * 44, 0, Math.PI * 2); ctx.stroke();
  }
}
