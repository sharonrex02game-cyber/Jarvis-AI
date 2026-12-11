'use strict';
const $ = (id) => document.getElementById(id);
const LABELS = {offline: 'OFFLINE', idle: 'STANDING BY', listening: 'LISTENING',
                thinking: 'THINKING', acting: 'WORKING', speaking: 'SPEAKING'};

function row(text, cls, detail) {
  const li = document.createElement('li');
  if (cls) li.className = cls;
  const a = document.createElement('span');
  a.textContent = text;
  li.append(a);
  if (detail) { const b = document.createElement('small'); b.textContent = detail; li.append(b); }
  return li;
}
function fill(id, rows) { $(id).replaceChildren(...rows); }
function bar(id, pct, text) {
  const el = $(id);
  el.querySelector('.label').textContent = text;
  el.querySelector('i').style.width = Math.max(0, Math.min(100, pct || 0)) + '%';
  el.classList.toggle('hot', pct > 85);
}
function setOrb(state, label) {
  $('orb').dataset.state = state;
  $('state-label').textContent = label;
}
function minutes(seconds) {
  if (seconds >= 3600) return Math.floor(seconds / 3600) + ' h ' + Math.floor(seconds % 3600 / 60) + ' min';
  return Math.max(1, Math.round(seconds / 60)) + ' min';
}

function render(d) {
  if (!d) { setOrb('offline', 'DASHBOARD DISCONNECTED'); return; }
  const a = d.agent, s = d.system;
  const state = a.online ? (a.state || 'idle') : 'offline';
  setOrb(state, LABELS[state] || state.toUpperCase());
  $('task').textContent = !a.online ? 'Jarvis is not running. Start it with: python main.py'
    : a.tool ? 'Running: ' + a.tool : (a.task || '');
  const permission = $('permission');
  permission.hidden = !(a.online && a.pending);
  permission.textContent = a.pending ? 'Waiting for your approval: ' + a.pending : '';

  bar('bar-cpu', s.cpu, 'CPU ' + Math.round(s.cpu) + '%');
  bar('bar-ram', s.ram, 'RAM ' + s.ram_used_gb + ' / ' + s.ram_total_gb + ' GB');
  bar('bar-disk', s.disk, 'Disk ' + Math.round(s.disk) + '%');
  s.battery ? bar('bar-battery', s.battery.percent, 'Battery ' + s.battery.percent + '%' + (s.battery.plugged ? ' (charging)' : ''))
            : bar('bar-battery', 0, 'Battery: not available');
  $('gpu').textContent = s.gpu ? 'GPU: ' + s.gpu : '';

  fill('modules', d.modules.map((m) => row(m.name, m.ok ? 'ok' : 'bad', m.detail)));

  const cooling = d.ai.cooldowns.map((c) => row(c.name, 'bad', 'cooling down ' + minutes(c.seconds)));
  fill('ai', [row('Model', '', a.model || '(none yet)'), row('Vision model', '', d.ai.vision_model),
              row('API key', d.ai.api_key ? 'ok' : 'bad', d.ai.api_key ? 'set' : 'missing'), ...cooling]);

  const left = (a.session_expires || 0) - Date.now() / 1000;
  const session = a.online && a.session ? (left > 0 ? 'verified by ' + a.session + ', ' + minutes(left) + ' left' : 'expired') : 'locked';
  fill('flags', [row('Voice mode', '', a.voice ? 'on' : 'off'), row('Camera', a.camera ? 'bad' : '', a.camera ? 'IN USE' : 'off'),
                 row('Identity session', '', session), row('Uptime', '', a.online ? minutes(a.uptime_s || 0) : '-')]);

  fill('history', d.history.length ? d.history.map((h) => row(h.tool, h.ok ? 'ok' : 'bad', h.time + (h.ok ? '' : ' ' + (h.error || h.decision))))
                                   : [row('No actions yet', '')]);
  $('updated').textContent = 'updated ' + new Date().toLocaleTimeString();
}

async function poll() {
  try {
    const response = await fetch('/api/state', {cache: 'no-store'});
    render(await response.json());
  } catch (error) { render(null); }
}
let timer = null;
function start() { poll(); timer = setInterval(poll, 1500); }
document.addEventListener('visibilitychange', () => {
  if (document.hidden) { clearInterval(timer); } else { start(); }
});
start();