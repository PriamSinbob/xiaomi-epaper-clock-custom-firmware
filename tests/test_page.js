#!/usr/bin/env node
/* The installation page in a browser, with a simulated clock behind it that runs Xiaomi's machine code (clock_server.py). Needs Playwright.

     test_page.js STOCK.img PAGE.html [part of a name]        about a minute on four cores */
const { chromium } = require('playwright'), { spawn } = require('child_process'), path = require('path'), assert = require('assert'), rl = require('readline'), { pathToFileURL } = require('url');
const [stock, html, only = ''] = process.argv.slice(2), WHOLE = 294;       // full blocks of 240 bytes in one update

/** Runs in the page: navigator.bluetooth with one clock */
function bluetooth(o) {
  const ask = q => window.__clock(q).then(r => { if (r.broken) throw new Error(r.broken); return r; }), later = ms => new Promise(r => setTimeout(r, ms)), key = u => typeof u === 'number' ? u.toString(16) : u.slice(0, 8);
  const error = (m, name = 'NetworkError') => new DOMException(m, name), b64 = v => btoa(String.fromCharCode(...new Uint8Array(v.buffer, v.byteOffset, v.byteLength)));
  const W = window.__world = { writes: [], data: 0, connects: 0, reads: 0, drop: () => gone() }; let order = 0;
  class Characteristic extends EventTarget {
    constructor(u) { super(); this.u = key(u); }
    check() { if (!gatt.connected) throw error('GATT Server is disconnected.'); }
    async stopNotifications() { this.check(); W.fresh = true; this.on = false; return this; }
    async startNotifications() { this.check(); if (o.stale && !W.fresh) return this; await ask({ do: 'write', uuid: this.u, value: btoa('\x01\x00') }); this.on = true; return this; }
    async readValue() { this.check(); await later(1); if (W.connects <= o.flaky && ++W.reads % 3 === 0) { gone(); throw error('GATT Server is disconnected. Cannot perform GATT operations.'); } return new DataView(Uint8Array.from(atob((await ask({ do: 'read', uuid: this.u })).value), c => c.charCodeAt(0)).buffer); }
    async writeValueWithResponse(v) {
      this.check(); const value = b64(v), bytes = [...new Uint8Array(v.buffer, v.byteOffset, v.byteLength)], end = this.u === '8082caa8' && bytes[3] === 0xfe, restart = this.u === '8082caa8' && bytes[3] === 0xfd;
      W.writes.push([this.u, bytes.length, this.u === '457871e8' ? '' : value]);
      if (this.u === '457871e8' && ++W.data === o.loseAt) { gone(); throw error('GATT Server disconnected.'); }
      const r = await ask({ do: 'write', uuid: this.u, value }); if (r.error) throw error(r.error, 'NotSupportedError');
      if (end && o.loseEnd) { o.loseEnd = false; gone(); throw error('GATT Server disconnected.'); }
      const tell = () => { const s = Object.values(chars).find(c => c.u === '5f78df94'); for (const x of r.status || []) if (s?.on) { s.value = new DataView(Uint8Array.of(x).buffer); s.dispatchEvent(new Event('characteristicvaluechanged')); } };
      if (order++ % 2) tell(); else setTimeout(tell, 2);                      // the answer comes before or after the end of the write
      if (r.restarted) { if (o.stays-- > 0) { gone(); return; } await ask({ do: 'restart' }); W.restarting = Date.now(); gone(); throw error('GATT operation failed.', 'NotSupportedError'); }
    }
  }
  let chars = {}; const device = new EventTarget(); device.name = o.name || 'LYWSD02'; device.id = 'x';
  const gone = () => { if (gatt.connected) { gatt.connected = false; chars = {}; device.dispatchEvent(new Event('gattserverdisconnected')); } };
  const gatt = device.gatt = { device, connected: false, disconnect: gone,
    async connect() { W.connects++; await later(5); if (W.connects <= (o.deaf || 0) || W.restarting && Date.now() - W.restarting < 2500) throw error('Connection attempt failed.'); gatt.connected = true; return gatt; },
    async getPrimaryService(s) { if (!gatt.connected) throw error('GATT Server is disconnected.'); if (s === 0xfef5 && o.noUpdate) throw error('No Services matching UUID.', 'NotFoundError'); return { getCharacteristic: async u => chars[key(u)] ??= new Characteristic(u) }; } };
  Object.defineProperty(navigator, 'bluetooth', { value: { async requestDevice(q) { W.asked = JSON.stringify(q); if (o.cancel) throw error(o.cancel, 'NotFoundError'); return device; } } });
}

const local = (at, zone) => Object.fromEntries(new Intl.DateTimeFormat('en-GB', { timeZone: zone, weekday: 'short', day: 'numeric', month: 'numeric', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' }).formatToParts(new Date(at)).map(p => [p.type, p.value]));
const GLYPHS = { Mon: ['^^o', '^o'], Tue: ['tUE', 'tU'], Wed: ['UUE', 'UE'], Thu: ['thU', 'th'], Fri: ['Fri', 'Fr'], Sat: ['5At', '5A'], Sun: ['5Un', '5U'] };
function onGlass(p, layout) {
  const d = p.day.padStart(2), m = p.month.replace(/^0/, '').padStart(2), g = GLYPHS[p.weekday];
  return [{ left: ' ' + g[0], middle: d, small: ' ' }, { left: m + d, middle: g[1], small: ' ' }, { left: '  ' + d, middle: m, small: String(Object.keys(GLYPHS).indexOf(p.weekday) + 1) }][layout];
}

async function scenario(browser, name, o, f) {
  const zone = o.zone || 'Europe/Berlin', server = spawn('python3', [path.join(__dirname, 'clock_server.py'), stock, JSON.stringify(o)], { stdio: ['pipe', 'pipe', 'inherit'] }), lines = rl.createInterface({ input: server.stdout }), waiting = [];
  let up; const ready = new Promise(r => { up = r; }); lines.on('line', l => l === '"ready"' ? up() : waiting.shift()(JSON.parse(l)));
  const ask = q => new Promise(r => { waiting.push(r); server.stdin.write(JSON.stringify(q) + '\n'); });
  const context = await browser.newContext({ timezoneId: zone, viewport: { width: 1000, height: 1100 } }), page = await context.newPage(), problems = []; page.on('pageerror', e => problems.push(e.message)); page.on('console', m => m.type() === 'error' && problems.push(m.text()));
  page.on('request', r => { if (!r.url().startsWith('file:')) problems.push('loads ' + r.url()); }); page.setDefaultTimeout(50000);
  try {
    await ready; await page.exposeFunction('__clock', ask); if (!o.bare) await page.addInitScript(bluetooth, o); await page.goto(pathToFileURL(path.resolve(html)).href);
    const t = { page, o, ask, zone, press: id => page.click('#' + id), said: re => page.waitForFunction(s => new RegExp(s).test(document.querySelector('#say').textContent), re.source), text: id => page.textContent('#' + id), world: () => page.evaluate(() => window.__world),
      choose: i => page.check(`input[name=layout][value="${i}"]`), connect: async () => { await t.press('connect'); await t.said(/right clock|running on this clock/); },
      async result(layout, slot) {
        const r = await ask({ do: 'look' }); if (r.broken) throw new Error(r.broken); const data = await page.evaluate(() => ({ crcs: FIRMWARE.crcs, crc: FIRMWARE.crc })), now = Date.now();
        const offset = await page.evaluate(() => -new Date().getTimezoneOffset()), whole = offset % 60 === 0 && Math.abs(offset) <= 720, at = r.shown * 1000 - (whole ? 0 : offset * 60000), p = local(at, zone);
        assert.equal(r.zone, whole ? offset : 0); assert(Math.abs(at - now - 100000) < 65000, `time is off by ${(at - now - 100000) / 1000} s`); assert.equal(r.text.time, `${p.hour}:${p.minute}`);
        if (layout === null) { assert.equal(r.app, data.crc); assert.equal(r.name, 'miaomiaoce.com'); assert.deepEqual([r.text.left, r.text.middle, r.symbols.includes('percent')], ['    ', '64', true]); }
        else { assert.equal(r.app, data.crcs[layout]); assert.equal(r.name, `LYWSD02-cal1-${layout + 1}`); const { left, middle, small } = r.text; assert.deepEqual({ left, middle, small }, onGlass(p, layout)); assert(!r.symbols.includes('percent')); }
        assert.equal(r.text.temp, ' 21.4'); assert.equal(r.slot, slot); assert(r.otherSlotKept && r.restKept, 'other parts of the memory have changed'); return r;
      },
      async untouched(re) { await t.said(re); const w = await t.world(); assert(!w.writes.some(x => x[0] === '8082caa8'), 'something was written'); } };
    const more = await f(t); assert.deepEqual(problems, []); return more || '';
  } finally { await context.close(); server.stdin.end(); server.kill(); }
}

const install = (layout, slot) => async t => { if (layout) await t.choose(layout); await t.connect(); await t.press('install'); await t.said(/^Done/); await t.result(layout, slot); };
const refused = (re, help) => async t => { await t.press('connect'); await t.untouched(re); assert(!await t.page.isVisible('#install')); if (help) assert(await t.page.evaluate(() => document.querySelector('#help').open)); };
const SCENARIOS = [
  ['installs layout 1, writes as planned', {}, async t => {
    await install(0, 2)(t); assert(await t.page.evaluate(() => !device.gatt.connected)); const w = await t.world(), u = w.writes.filter(x => x[0] !== 'ebe0ccb7').map(([k, n, v]) => [k, n, v && Buffer.from(v, 'base64').toString('hex')]);
    assert.deepEqual(u.slice(0, 3), [['8082caa8', 4, '00000013'], ['724249f0', 4, '00030605'], ['9d84b9a3', 2, 'f000']]); assert(u.slice(3, 3 + WHOLE).every(x => x[0] === '457871e8' && x[1] === 240));
    assert.deepEqual(u.slice(3 + WHOLE), [['9d84b9a3', 2, '3d00'], ['457871e8', 61, ''], ['8082caa8', 4, '000000fe'], ['8082caa8', 4, '000000fd']]); assert.equal(w.asked, JSON.stringify({ filters: [{ namePrefix: 'LYWSD02' }], optionalServices: [0x180a, 0xfef5, 'ebe0ccb0-7a0a-4b0c-8a1a-6ff2997da3a6'] }));
  }],
  ['layout 2, display LN, Xiaomi in slot 2', { display: 'LN', slots: 'second' }, install(1, 1)], ['layout 3, display A1, slot numbers wrapped round', { display: 'A1', slots: 'wrapped' }, install(2, 2)],
  ['display W2', { display: 'W2' }, install(0, 2)], ['display W3', { display: 'W3' }, install(1, 2)],
  ['small packets, long ones fail', { packets: 'small' }, install(0, 2)], ['small packets, long ones arrive in pieces', { packets: 'pieces' }, install(0, 2)],
  ['connection lost at packet 100, second attempt', { loseAt: 100 }, install(0, 2)], ['connection lost at the first packet', { loseAt: 1 }, install(0, 2)], ['connection lost before the last answer: keeps the other slot', { loseEnd: true }, async t => { await install(2, 2)(t); assert.equal((await t.world()).writes.filter(x => x[0] === '457871e8').length, WHOLE + 1); }], ['connects at the fifth attempt', { deaf: 4 }, install(0, 2)],
  ['connection breaks off twice while it asks who the clock is', { flaky: 2 }, async t => { await t.press('connect'); await t.said(/The clock answered, but the connection broke off. Trying again/); await t.said(/right clock/); await t.press('install'); await t.said(/^Done/); await t.result(0, 2); }],
  ['connection lost while nobody does anything', {}, async t => { await t.connect(); await t.page.evaluate(() => window.__world.drop()); await t.press('install'); await t.said(/^Done/); await t.result(0, 2); }],
  ['notifications have to be switched on again', { stale: true }, install(1, 2)],
  ['gives up when somebody presses Stop', { deaf: 99 }, async t => { await t.press('connect'); await t.said(/Trying again/); await t.press('stop'); await t.untouched(/^Stopped/); assert(await t.page.isVisible('#connect') && !await t.page.isVisible('#stop')); }],
  ['a wrong bit on the way: refused, old firmware goes on', { damage: 50 }, async t => { await t.connect(); await t.press('install'); await t.said(/refused the update: the data arrived damaged/); await t.ask({ do: 'restart' }); const r = await t.ask({ do: 'look' }); assert.equal(r.slot, 1); assert.equal(r.name, 'miaomiaoce.com'); assert(r.otherSlotKept === false && r.restKept); }],
  ['restarts only when asked twice', { stays: 1 }, install(0, 2)], ['the clock does not restart', { stays: 9 }, async t => { await t.connect(); await t.press('install'); await t.said(/still running the one that it had before. Take the batteries out/); }],
  ['knows its own firmware, back to Xiaomi', { slots: 'calendar' }, async t => { await t.connect(); assert.equal(await t.page.inputValue('input[name=layout]:checked'), '1'); assert.equal(await t.text('install'), 'Install again'); await t.press('stock'); await t.said(/^Done. Xiaomi/); await t.result(null, 1); assert(!await t.page.isVisible('#stock')); }],
  ['changes the layout', { slots: 'calendar' }, async t => { await t.connect(); await t.choose(2); assert.equal(await t.text('install'), 'Change to this layout'); await t.press('install'); await t.said(/^Done/); await t.result(2, 1); }],
  ['installs and goes back', {}, async t => { await install(0, 2)(t); await t.press('stock'); await t.said(/^Done. Xiaomi/); const r = await t.ask({ do: 'look' }); assert.equal(r.name, 'miaomiaoce.com'); assert.equal(r.slot, 1); }],
  ['sets only the time', { slots: 'calendar', zone: 'America/New_York' }, async t => { await t.connect(); await t.press('time'); await t.said(/time is set/); await t.result(1, 2); const w = await t.world(); assert.deepEqual(w.writes.map(x => x[0]), ['ebe0ccb7']); }],
  ...['Asia/Kolkata', 'Pacific/Auckland', 'Pacific/Pago_Pago', 'America/St_Johns', 'Pacific/Kiritimati'].map(zone => [`time in ${zone}`, { slots: 'calendar', zone }, async t => { await t.connect(); await t.press('time'); await t.said(/time is set/); await t.result(1, 2); }]),
  ['refuses the Telink clock by its name', { name: 'LYWSD02MMC' }, refused(/newer version of the clock/, true)], ['refuses the Telink clock by its firmware', { firmware: '2.0.1_0060', display: 'A1' }, refused(/newer version of the clock/, true)],
  ['refuses an unknown display', { display: 'W5' }, refused(/cannot draw on \(W5\)/)], ['refuses other firmware', { maker: 'LL0017 changed' }, refused(/Another custom firmware/)], ['refuses another model', { model: 'LYWSD03' }, refused(/does not look like the right clock/)], ['refuses without update service', { noUpdate: true }, refused(/no wireless update service/)],
  ['nobody chose a clock', { cancel: 'User cancelled the requestDevice() chooser.' }, refused(/No clock chosen/)], ['Bluetooth switched off by the browser (Brave)', { cancel: 'Web Bluetooth API globally disabled.' }, refused(/has Bluetooth switched off for web pages/)], ['Bluetooth is off', { cancel: 'Bluetooth adapter not available.' }, refused(/Bluetooth is off/)],
  ['weak batteries: asks first', { battery: 9 }, async t => { let q = ''; t.page.on('dialog', d => { q = d.message(); d.dismiss(); }); await t.connect(); assert.match(await t.text('found'), /batteries are low \(9 %\)/); await t.press('install'); await t.page.waitForFunction(() => !document.querySelector('#install').disabled); assert.match(q, /low/); await t.untouched(/Ready to install/); }],
  ['browser without Bluetooth', { bare: true }, async t => { assert(await t.page.isVisible('#nobluetooth')); assert(!await t.page.isVisible('#connect')); }],
];

(async () => {
  const browser = await chromium.launch(), began = Date.now(), list = SCENARIOS.filter(s => s[0].includes(only)); let failed = 0, next = 0;
  await Promise.all(Array.from({ length: 5 }, async () => { while (next < list.length) { const [name, o, f] = list[next++], t = Date.now();
    try { await scenario(browser, name, o, f); console.log(`ok      ${name} (${((Date.now() - t) / 1000).toFixed(0)} s)`); } catch (e) { failed++; console.log(`FAILED  ${name}: ${String(e.message).slice(0, 700)}`); } } }));
  await browser.close(); console.log(`${list.length - failed} of ${list.length} passed, ${((Date.now() - began) / 1000).toFixed(0)} s`); process.exit(failed ? 1 : 0);
})();
