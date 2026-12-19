'use strict';
/* Jarvis orb: a sphere of golden filaments and sparks. State changes only the motion. */
const JarvisOrb = (() => {
  const canvas = document.getElementById('orb');
  if (!canvas || !canvas.getContext) return {setState() {}};
  const ctx = canvas.getContext('2d');
  const SIZE = 520, C = SIZE / 2, R = SIZE * 0.30;
  canvas.width = canvas.height = SIZE;
  const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  // How each state looks and moves.
  const PRESETS = {
    offline:   {spin: 0.03, turb: 0.000, pulse: 0.000, beat: 0.00, glow: 0.12, bright: 0.28, flow: 0.05, hue: 27},
    idle:      {spin: 0.22, turb: 0.018, pulse: 0.012, beat: 0.00, glow: 0.50, bright: 0.80, flow: 0.35, hue: 32},
    listening: {spin: 0.35, turb: 0.040, pulse: 0.032, beat: 0.00, glow: 0.80, bright: 1.05, flow: 0.80, hue: 37},
    thinking:  {spin: 1.40, turb: 0.055, pulse: 0.015, beat: 0.00, glow: 0.75, bright: 1.00, flow: 1.80, hue: 30},
    acting:    {spin: 0.90, turb: 0.100, pulse: 0.020, beat: 0.00, glow: 0.85, bright: 1.10, flow: 1.40, hue: 26},
    speaking:  {spin: 0.45, turb: 0.065, pulse: 0.000, beat: 0.085, glow: 1.00, bright: 1.15, flow: 1.00, hue: 38},
  };

  // Fixed seed: the sphere looks the same every time it loads.
  function rng(seed) {
    return () => {
      seed |= 0; seed = (seed + 0x6D2B79F5) | 0;
      let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }
  const rand = rng(20261211);
  const unit = () => { const z = rand() * 2 - 1, a = rand() * 6.2832, r = Math.sqrt(1 - z * z); return [r * Math.cos(a), r * Math.sin(a), z]; };
  const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
  const norm = (a) => { const l = Math.hypot(a[0], a[1], a[2]) || 1; return [a[0] / l, a[1] / l, a[2] / l]; };

  const FIL = Array.from({length: 150}, () => {
    const n = unit(), helper = Math.abs(n[0]) < 0.9 ? [1, 0, 0] : [0, 1, 0];
    const u = norm(cross(n, helper)), v = cross(n, u);
    return {n, u, v, theta: 0.3 + rand() * 1.15, a0: rand() * 6.2832, len: 0.9 + rand() * 2.2,
            speed: (0.35 + rand() * 0.9) * (rand() < 0.5 ? -1 : 1), wob: rand() * 6.2832,
            hue: -6 + rand() * 14, width: 0.8 + rand() * 1.5};
  });
  const SPARKS = Array.from({length: 1300}, () => ({d: unit(), j: 0.955 + rand() * 0.09, ph: rand() * 6.2832, sp: 0.5 + rand() * 1.5, hue: -4 + rand() * 14}));

  const cur = {...PRESETS.offline};
  let target = PRESETS.offline, listenGoal = 0, speakGoal = 0, listen = 0, speak = 0;
  let yaw = 0, flowT = 0, clock = 0, last = 0;

  function rotate(x, y, z) {
    const cy = Math.cos(yaw), sy = Math.sin(yaw), cp = Math.cos(0.38), sp = Math.sin(0.38);
    const x1 = x * cy + z * sy, z1 = -x * sy + z * cy;
    return [x1, y * cp - z1 * sp, y * sp + z1 * cp];
  }

  function drawGlow(P) {
    const g = ctx.createRadialGradient(C, C, 0, C, C, R * 1.45);
    g.addColorStop(0, `hsla(${P.hue},100%,52%,${0.42 * P.glow})`);
    g.addColorStop(0.55, `hsla(${P.hue - 4},100%,48%,${0.16 * P.glow})`);
    g.addColorStop(1, 'hsla(30,100%,40%,0)');
    ctx.fillStyle = g; ctx.fillRect(0, 0, SIZE, SIZE);
    const rim = ctx.createRadialGradient(C, C, R * 0.80, C, C, R * 1.12);
    rim.addColorStop(0, 'hsla(40,100%,60%,0)');
    rim.addColorStop(0.55, `hsla(${P.hue + 4},100%,60%,${0.24 * P.glow})`);
    rim.addColorStop(1, 'hsla(40,100%,60%,0)');
    ctx.fillStyle = rim; ctx.fillRect(0, 0, SIZE, SIZE);
  }

  function drawRipples(P, strength) {
    const rate = 0.7 + 0.5 * speak;
    for (let j = 0; j < 3; j++) {
      const p = (clock * rate + j / 3) % 1;
      const alpha = Math.pow(1 - p, 1.5) * 0.45 * strength;
      if (alpha < 0.01) continue;
      ctx.strokeStyle = `hsla(${P.hue + 6},100%,66%,${alpha})`;
      ctx.lineWidth = 0.6 + 2.4 * (1 - p);
      ctx.beginPath(); ctx.arc(C, C, R * P.radius * (1.03 + 0.40 * p), 0, 6.2832); ctx.stroke();
    }
  }

  const SEG = 28, CHUNK = 7;
  function drawFilaments(P) {
    ctx.lineCap = 'round';
    const ring = R * P.radius * 1.1;
    for (const f of FIL) {
      const start = f.a0 + flowT * f.speed, ct = Math.cos(f.theta), st = Math.sin(f.theta);
      const pts = [];
      for (let i = 0; i <= SEG; i++) {
        const a = start + (i / SEG) * f.len, ca = Math.cos(a), sa = Math.sin(a);
        const x = ct * f.n[0] + st * (ca * f.u[0] + sa * f.v[0]);
        const y = ct * f.n[1] + st * (ca * f.u[1] + sa * f.v[1]);
        const z = ct * f.n[2] + st * (ca * f.u[2] + sa * f.v[2]);
        const d = P.turb * (Math.sin(a * 3 + clock * 1.7 + f.wob) + 0.6 * Math.sin(a * 5 - clock * 1.1 + f.wob * 2));
        const r = R * P.radius * (1 + d);
        pts.push(rotate(x * r, y * r, z * r));
      }
      for (let c = 0; c < SEG; c += CHUNK) {
        const mid = pts[Math.min(SEG, c + (CHUNK >> 1))];
        const depth = Math.max(0, Math.min(1, (mid[2] / ring + 1) / 2));
        const alpha = Math.min(1, (0.20 + 0.80 * Math.pow(depth, 1.2)) * Math.sin(Math.PI * (c + CHUNK / 2) / SEG) * P.bright);
        if (alpha < 0.02) continue;
        const color = `${P.hue + f.hue},100%,${55 + 20 * depth}%`;
        const width = f.width * (0.7 + 0.6 * depth);
        ctx.beginPath();
        for (let i = c; i <= Math.min(SEG, c + CHUNK); i++) {
          const q = pts[i], s = 1 + q[2] / (R * 8);
          if (i === c) ctx.moveTo(C + q[0] * s, C + q[1] * s); else ctx.lineTo(C + q[0] * s, C + q[1] * s);
        }
        ctx.strokeStyle = `hsla(${color},${alpha * 0.16})`; ctx.lineWidth = width * 4; ctx.stroke();  // soft halo
        ctx.strokeStyle = `hsla(${color},${alpha})`; ctx.lineWidth = width; ctx.stroke();             // bright core
      }
    }
  }

  function drawSparks(P) {
    const ring = R * P.radius * 1.1;
    for (const s of SPARKS) {
      const r = R * P.radius * s.j * (1 + P.turb * 0.5 * Math.sin(clock * s.sp + s.ph));
      const q = rotate(s.d[0] * r, s.d[1] * r, s.d[2] * r);
      const depth = Math.max(0, Math.min(1, (q[2] / ring + 1) / 2));
      const alpha = (0.10 + 0.85 * depth) * P.bright;
      if (alpha < 0.03) continue;
      const k = 1 + q[2] / (R * 8), size = 1.0 + 1.8 * depth;
      ctx.fillStyle = `hsla(${P.hue + s.hue},100%,${62 + 22 * depth}%,${Math.min(1, alpha)})`;
      ctx.fillRect(C + q[0] * k - size / 2, C + q[1] * k - size / 2, size, size);
    }
  }

  function frame(now) {
    const dt = Math.min(0.05, (now - last) / 1000 || 0.016);
    last = now;
    const k = 1 - Math.exp(-dt * 3.2);  // smooth changes between states
    for (const key in target) cur[key] += (target[key] - cur[key]) * k;
    listen += (listenGoal - listen) * k;
    speak += (speakGoal - speak) * k;
    const slow = reduce ? 0.25 : 1;
    clock += dt * slow; yaw += dt * cur.spin * slow; flowT += dt * cur.flow * slow;

    // Speech-like loudness (not real audio): bursts and pauses.
    const env = (0.55 + 0.45 * Math.sin(clock * 1.9)) * Math.abs(0.6 * Math.sin(clock * 11.3) + 0.4 * Math.sin(clock * 6.1 + 1.2));
    const pulse = cur.pulse * Math.sin(clock * (listen > 0.5 ? 6.9 : 2.2));
    const P = {turb: cur.turb * (1 + speak * env), radius: 1 + pulse + cur.beat * env,
               bright: cur.bright, hue: cur.hue, glow: cur.glow};

    ctx.clearRect(0, 0, SIZE, SIZE);
    ctx.globalCompositeOperation = 'lighter';
    drawGlow(P);
    if (!reduce) drawRipples(P, Math.max(listen * 0.9, speak * 0.6));
    drawFilaments(P);
    drawSparks(P);
    requestAnimationFrame(frame);
  }

  function setState(state) {
    target = PRESETS[state] || PRESETS.idle;
    listenGoal = state === 'listening' ? 1 : 0;
    speakGoal = state === 'speaking' ? 1 : 0;
  }
  requestAnimationFrame(frame);
  return {setState};
})();