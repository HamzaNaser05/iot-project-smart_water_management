// Unit tests for the Node-RED function nodes, run against the REAL code in node-red/flows.json.
// Usage:  node tests/nodered_functions.test.js        (no dependencies)
const assert = require('node:assert/strict');
const path = require('node:path');
const flows = require(path.join(__dirname, '..', 'node-red', 'flows.json'));

// ---- minimal Node-RED runtime stand-ins
function makeStore() {
  const data = {};
  return { get: (k) => data[k], set: (k, v) => { if (v === undefined) delete data[k]; else data[k] = v; },
           keys: () => Object.keys(data) };
}
function loadFunction(name) {
  const def = flows.find((n) => n.type === 'function' && n.name === name);
  assert.ok(def, `function node "${name}" not found`);
  const fn = new Function('msg', 'node', 'context', 'flow', 'global', 'env', 'RED', def.func);
  const context = makeStore(), flow = makeStore(), global = makeStore();
  const node = { status() {}, warn() {}, error() {} };
  return { run: (msg) => fn(msg, node, context, flow, global, {}, {}), context, global };
}
const tel = (o) => ({ topic: 'swm/dev01/telemetry',
  payload: Object.assign({ boot: 111, seq: 1, ts: 0, up: 1, flow: 0, total: 0, event_l: 0, state: 'IDLE',
                           valve: 'open', rssi: -60, buffered: false }, o) });
const delta = (out) => out && out[0] ? out[0].params.$delta_l : null;

let passed = 0;
function test(name, body) { body(); passed++; console.log('  ✔', name); }

console.log('Validate + enrich');
test('valid sample is stored and pushed live', () => {
  const f = loadFunction('Validate + enrich + night-flow analytic');
  const out = f.run(tel({ flow: 6, total: 1 }));
  assert.ok(out[0].params.$flow === 6 && out[1].payload.flow === 6);
});
test('impossible flow is rejected as INVALID_DATA', () => {
  const f = loadFunction('Validate + enrich + night-flow analytic');
  const out = f.run(tel({ flow: 999 }));
  assert.equal(out[0], null);
  assert.equal(out[2].payload.type, 'INVALID_DATA');
});
test('consumption = growth of the meter reading', () => {
  const f = loadFunction('Validate + enrich + night-flow analytic');
  assert.equal(delta(f.run(tel({ seq: 1, total: 10 }))), 0);   // first sample after backend start
  assert.equal(delta(f.run(tel({ seq: 2, total: 10.5 }))), 0.5);
  assert.equal(delta(f.run(tel({ seq: 3, total: 11 }))), 0.5);
});
test('QoS1 re-delivery (same boot+seq) is dropped', () => {
  const f = loadFunction('Validate + enrich + night-flow analytic');
  f.run(tel({ seq: 7, total: 1 }));
  assert.equal(f.run(tel({ seq: 7, total: 1 })), null);
});
test('same seq after a reboot (new boot id) is NOT dropped', () => {
  const f = loadFunction('Validate + enrich + night-flow analytic');
  f.run(tel({ boot: 1, seq: 1, total: 0.1 }));
  assert.notEqual(f.run(tel({ boot: 2, seq: 1, total: 0.1 })), null);
});
test('out-of-order samples do not double count', () => {
  const f = loadFunction('Validate + enrich + night-flow analytic');
  let sum = 0;
  for (const [seq, total] of [[1, 1], [2, 2], [5, 5], [3, 3], [4, 4], [6, 6]]) {
    sum += delta(f.run(tel({ seq, total, buffered: seq > 1 })));
  }
  assert.equal(Math.round(sum * 1000) / 1000, 5);  // 1 -> 6 litres
});
test('reboot with meter restored from flash continues counting', () => {
  const f = loadFunction('Validate + enrich + night-flow analytic');
  f.run(tel({ boot: 1, seq: 1, total: 100 }));
  f.run(tel({ boot: 1, seq: 2, total: 101 }));
  assert.equal(delta(f.run(tel({ boot: 2, seq: 1, total: 101.5 }))), 0.5);
});
test('reboot with meter reset to 0 (Wokwi) counts from 0', () => {
  const f = loadFunction('Validate + enrich + night-flow analytic');
  f.run(tel({ boot: 1, seq: 1, total: 50 }));
  assert.equal(delta(f.run(tel({ boot: 2, seq: 1, total: 0.3 }))), 0.3);
});
test('buffered sample does not overwrite the live snapshot', () => {
  const f = loadFunction('Validate + enrich + night-flow analytic');
  f.run(tel({ seq: 10, flow: 3, total: 5 }));
  const out = f.run(tel({ seq: 4, flow: 9, total: 2, buffered: true }));
  assert.equal(out[1], null);
  assert.equal(f.global.get('device_dev01').flow, 3);
});

console.log('Stuck valve');
test('valve fault reaches the live snapshot but not the SQL parameters', () => {
  const f = loadFunction('Validate + enrich + night-flow analytic');
  const out = f.run(tel({ state: 'ALARM', valve: 'closed', valve_fault: 'stuck' }));
  assert.equal(out[1].payload.valve_fault, 'stuck');
  assert.ok(!('$valve_fault' in out[0].params));
});
test('telemetry without valve_fault (older firmware) means no fault', () => {
  const f = loadFunction('Validate + enrich + night-flow analytic');
  assert.equal(f.run(tel({})).at(1).payload.valve_fault, 'none');
});
test('VALVE_STUCK is critical and tells the user to close the main valve', () => {
  const edge = loadFunction('Edge alert → record');
  const a = edge.run({ topic: 'swm/dev01/alert', payload: { type: 'VALVE_STUCK', action: 'CLOSE_MAIN_VALVE' } });
  assert.match(a.payload.details, /MAIN VALVE BY HAND/);
  assert.equal(loadFunction('Alert sink').run(a)[1].payload.severity, 'critical');
});

console.log('Online / offline (LWT)');
test('offline after online raises DEVICE_OFFLINE once', () => {
  const f = loadFunction('Online / offline (LWT)');
  f.run({ topic: 'swm/dev01/status', payload: 'online' });
  const a = f.run({ topic: 'swm/dev01/status', payload: 'offline' });
  const b = f.run({ topic: 'swm/dev01/status', payload: 'offline' });
  assert.equal(a[0].payload.type, 'DEVICE_OFFLINE');
  assert.equal(b[0], null);
});
test("Node-RED's own swm/backend/status is ignored", () => {
  const f = loadFunction('Online / offline (LWT)');
  assert.equal(f.run({ topic: 'swm/backend/status', payload: 'offline' }), null);
});

console.log('Command tracker (device off, lost answers, late answers)');
// Small bench: a fake clock, a device that is on or off, and a command log kept like the SQL table
function bench(online = true) {
  const f = loadFunction('Command tracker');
  const b = { t: 1800000000000, log: {}, sent: [], alerts: [], toasts: [], f };
  const dev = { device: 'dev01', online, lastSeen: b.t - 1000, statusChangedAt: b.t - 1000 };
  f.global.set('device_dev01', dev);
  b.dev = dev;
  b.run = (msg) => {
    const real = Date.now; Date.now = () => b.t;
    let out; try { out = f.run(msg); } finally { Date.now = real; }
    if (!out) return b;
    b.sent.push(...out[0]); b.alerts.push(...out[3].map((m) => m.payload)); b.toasts.push(...out[4].map((m) => m.payload));
    for (const { params: r } of out[1]) b.log[r.$ts] = { dir: r.$direction, cmd: r.$command, result: r.$result };
    for (const { params: r } of out[2]) if (b.log[r.$ts]) b.log[r.$ts].result = r.$result;
    return b;
  };
  const body = { close: { valve: 'close' }, open: { valve: 'open' }, reset: { reset: true }, ping: { ping: true },
                 config: { maxFlow: 20 } };
  b.press = (command) => { b.t += 10; return b.run({ topic: 'send', device: 'dev01', command, payload: body[command] }); };
  b.wait = (s, telemetry = false) => {
    for (let i = 0; i < s; i++) { b.t += 1000; if (telemetry) dev.lastSeen = b.t; b.run({ topic: 'tick' }); }
    return b;
  };
  b.link = (up) => { b.t += 10; dev.online = up; dev.statusChangedAt = b.t; return b; };
  b.ack = (cmd, result, id) => { b.t += 10; return b.run({ topic: 'swm/dev01/ack',
    payload: { cmd, result, state: 'IDLE', valve: 'open', ...(id ? { id } : {}) } }); };
  b.results = () => Object.values(b.log).map((r) => `${r.cmd}: ${r.result}`);
  return b;
}
test('answered command: same log row becomes confirmed, no alert', () => {
  const b = bench().press('close');
  assert.equal(b.sent[0].payload.valve, 'close');
  b.ack('valve', 'closed', b.sent[0].payload.id).wait(10);
  assert.deepEqual(b.results(), ['close: confirmed: closed']);
  assert.equal(b.alerts.length + b.sent.length, 1);
});
test('two quick presses are matched by id, not by order', () => {
  const b = bench().press('ping').press('mute');
  b.ack('mute', 'done', b.sent[1].payload.id);
  assert.deepEqual(b.results(), ['ping: awaiting reply', 'mute: confirmed: done']);
});
test('open without an answer: NO RESPONSE + COMMAND_FAILED after 5 s, never sent again', () => {
  const b = bench().press('open').wait(4);
  assert.equal(b.alerts.length, 0);
  b.wait(1);
  assert.equal(b.alerts[0].type, 'COMMAND_FAILED');
  b.link(false).wait(20).link(true).wait(20, true);
  assert.deepEqual(b.results(), ['open: NO RESPONSE']);
  assert.equal(b.sent.length, 1);
});
test('close without an answer (still shown ONLINE) waits, then is sent when the device is back', () => {
  const b = bench().press('close').wait(20);
  assert.deepEqual(b.results(), ['close: waiting for device']);
  assert.equal(b.sent.length, 1);                       // no sign of life: nothing is sent into the void
  assert.equal(b.alerts[0].severity, 'critical');
  assert.equal(b.dev.waiting, 'Close valve');
  b.link(false).wait(60).link(true).wait(1);
  assert.equal(b.sent.length, 2);
  b.ack('valve', 'closed', b.sent[1].payload.id).wait(5, true);
  assert.deepEqual(b.results(), ['close: confirmed: closed']);
  assert.equal(b.alerts.length, 1);
  assert.equal(b.dev.waiting, null);
});
test('device known to be offline: close waits, open/reset/ping are refused at once', () => {
  const b = bench(false).press('ping').press('close');
  assert.deepEqual(b.results(), ['ping: not sent: device offline', 'close: waiting for device']);
  assert.equal(b.sent.length, 0);
  assert.match(b.toasts[1], /close the main valve by hand/);
});
test('open or reset cancels a waiting close', () => {
  for (const later of ['open', 'reset']) {
    const b = bench(false).press('close').press(later);
    b.link(true).wait(30, true);
    assert.equal(b.sent.length, 0);
    assert.deepEqual(b.results(), [`close: replaced by ${later}`, `${later}: not sent: device offline`]);
  }
});
test('a second close does not send the valve command twice', () => {
  const b = bench(false).press('close').press('close').link(true).wait(1);
  assert.equal(b.sent.length, 1);
});
test('late answer corrects NO RESPONSE; a repeated answer changes nothing', () => {
  const b = bench().press('open').wait(8);
  const id = b.sent[0].payload.id;
  b.ack('valve', 'opened', id).ack('valve', 'opened', id);
  assert.deepEqual(b.results(), ['open: confirmed: opened']);
});
test('thresholds set while offline: published retained, confirmed on reconnect, no alert', () => {
  const b = bench(false).press('config').wait(30);
  assert.ok(b.sent.length === 1 && b.sent[0].retain && !('id' in b.sent[0].payload));
  assert.deepEqual(b.results(), ['config: waiting for device']);
  // the broker was down too: the device applied the OLD retained copy, so this ack must not count
  b.f.global.set('deviceConfig', { maxFlow: 30 });
  b.link(true).ack('config', 'applied');
  assert.deepEqual(b.results(), ['config: awaiting reply']);
  assert.equal(b.sent.length, 2);
  b.f.global.set('deviceConfig', { maxFlow: 20 });
  b.ack('config', 'applied');
  assert.deepEqual(b.results(), ['config: confirmed: applied']);
  assert.equal(b.alerts.length, 0);
});
test('after a Node-RED restart a waiting close is kept, an old open is not sent', () => {
  const b = bench(false);
  const old = b.t - 60000;
  b.log[old] = { cmd: 'open', result: 'awaiting reply' };
  b.log[old + 1] = { cmd: 'close', result: 'waiting for device' };
  b.run({ topic: 'restore', payload: [{ device: 'dev01', ts: old, command: 'open', payload: '{"valve":"open"}' },
                                      { device: 'dev01', ts: old + 1, command: 'close', payload: '{"valve":"close"}' }] });
  b.link(true).wait(1);
  assert.deepEqual(b.sent.map((m) => m.payload.valve), ['close']);
  assert.deepEqual(b.results(), ['open: NO RESPONSE', 'close: awaiting reply']);
});
test('a device that never answers is not flooded', () => {
  const b = bench().press('close').wait(60, true);
  assert.ok(b.sent.length <= 4, `${b.sent.length} sends in 60 s`);
  assert.equal(b.alerts.length, 1);
});
test('firmware without ids still gets its answers matched', () => {
  const b = bench().press('close').ack('valve', 'opened');   // somebody else's command
  assert.equal(b.results()[0], 'close: awaiting reply');
  b.ack('valve', 'closed');
  delete b.log[Object.keys(b.log)[1]];

  assert.deepEqual(b.results(), ['close: confirmed: closed']);
});

console.log(`\n${passed} tests passed`);
