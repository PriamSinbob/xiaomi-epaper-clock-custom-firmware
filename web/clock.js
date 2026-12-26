/* Talks to the LYWSD02 (Dialog chip) over Web Bluetooth: who are you, update, set the time. Nothing here knows about the page.
   The update service is Dialog's SUOTA; what Xiaomi's receiver expects was checked against its machine code, see tests/receiver.py. */
const CLOCK = (() => {
  const own = n => `ebe0cc${n}-7a0a-4b0c-8a1a-6ff2997da3a6`;
  const INFO = 0x180a, UPDATE = 0xfef5, MAIN = own('b0'), TIME = own('b7'), BATTERY = own('c4');
  const U = { memory: '8082caa8-41a6-4021-91c6-56f9b954cc34', pins: '724249f0-5ec3-4b5f-8804-42345af08651', length: '9d84b9a3-000c-49d8-9183-855b673fda31',
    data: '457871e8-d516-4ca1-9116-57d0b17b9cb2', status: '5f78df94-798c-46f5-990a-b3eb6a065c88' };
  const STOCK_NAME = 'miaomiaoce.com', OUR_NAME = 'LYWSD02-cal1-', DISPLAYS = ['WF', 'LN', 'W2', 'W3', 'A1'];
  const BLOCK = 240, SMALL = 20;                                         // bytes in one write; 20 fit into every Bluetooth packet
  const REASONS = { 4: 'the data arrived damaged', 5: 'a packet had the wrong length', 6: 'its memory could not be written', 0x11: 'wrong memory slot', 0x12: 'it does not recognise the firmware',
    0x13: 'the firmware is too large', 0x14: 'its memory is laid out differently', 0x15: 'it already has exactly this firmware', 0x16: 'its memory could not be read' };

  /** Something that another attempt will not change. The text is for the person in front of the page */
  class Refusal extends Error {}
  class TooLong extends Error {}

  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const within = (promise, ms, what) => { let t; return Promise.race([promise, new Promise((_, no) => { t = setTimeout(() => no(new Error(`${what}: no answer`)), ms); })]).finally(() => clearTimeout(t)); };
  const le = (v, n) => Uint8Array.from({ length: n }, (_, i) => v / 2 ** (8 * i) & 255);
  const hex = v => '0x' + v.toString(16).padStart(2, '0');

  const TABLE = Uint32Array.from({ length: 256 }, (_, n) => { for (let i = 0; i < 8; i++) n = n & 1 ? n >>> 1 ^ 0xedb88320 : n >>> 1; return n; });
  function crc32(bytes) { let c = ~0; for (const b of bytes) c = c >>> 8 ^ TABLE[(c ^ b) & 255]; return ~c >>> 0; }

  // ---------------------------------------------------------------- the firmware
  /** Xiaomi's update image + the changes [[address in the image, bytes in hex], ...] -> changed image */
  function change(stock, changes) {
    const image = stock.slice();
    for (const [at, bytes] of changes) image.set(bytes.match(/../g).map(x => parseInt(x, 16)), at);
    new DataView(image.buffer).setUint32(8, crc32(image.subarray(64)), true);
    return image;
  }

  /** What goes to the clock: the image with a new date, because the clock refuses one that it already has, and one byte of checksum */
  function packet(image, now = Date.now()) {
    const v = new DataView(image.buffer, image.byteOffset, image.length);
    if (image[0] !== 0x70 || image[1] !== 0x51 || v.getUint32(4, true) !== image.length - 64 || v.getUint32(8, true) !== crc32(image.subarray(64))) throw new Refusal('The firmware in this page is damaged. Get a fresh copy of the file.');
    const p = new Uint8Array(image.length + 1); p.set(image); p.set(le(Math.floor(now / 1000), 4), 28);
    p[image.length] = p.reduce((x, b) => x ^ b, 0); return p;
  }

  // ---------------------------------------------------------------- the connection
  async function connect(device, ms = 60000) {
    if (device.gatt.connected) return device.gatt;
    try { return await within(device.gatt.connect(), ms, 'Connecting'); } catch (e) { try { device.gatt.disconnect(); } catch {} throw e; }
  }
  /** Hangs up. The computer needs some seconds to really end a connection, until then it would hand out the old one again */
  async function pause(device, wait) { try { device.gatt.disconnect(); } catch {} await wait(4000); }
  /** Connects, with patience: with weak reception it often works only after several attempts */
  async function link(device, tries, log, wait) {
    for (let n = 1; ; n++) try { return await connect(device); } catch (e) { log(`No connection (${n}): ${e.message}`); if (n === tries) throw e; await pause(device, wait); }
  }
  async function read(gatt, service, characteristic) {
    const c = await within((await within(gatt.getPrimaryService(service), 30000, 'Service')).getCharacteristic(characteristic), 15000, 'Characteristic');
    return within(c.readValue(), 15000, 'Reading');
  }
  const text = v => new TextDecoder().decode(v).replace(/\0[^]*$/, '').trim();

  /** Which clock is it, and which firmware is running? Throws a Refusal when this firmware does not fit */
  async function identify(gatt) {
    const name = gatt.device.name || '', newer = 'This is the newer version of the clock, with a different chip (Telink). This firmware is not for it.';
    if (name === 'LYWSD02MMC') throw Object.assign(new Refusal(newer), { telink: true });
    const info = { name, model: text(await read(gatt, INFO, 0x2a24)), hardware: text(await read(gatt, INFO, 0x2a27)), firmware: text(await read(gatt, INFO, 0x2a26)), maker: text(await read(gatt, INFO, 0x2a29)) };
    info.display = info.hardware.split('_')[1] || ''; info.layout = info.maker.startsWith(OUR_NAME) ? Number(info.maker.slice(OUR_NAME.length)) - 1 : null;
    try { info.battery = (await read(gatt, MAIN, BATTERY)).getUint8(0); } catch { info.battery = null; }
    const facts = ` It says: model "${info.model}", hardware "${info.hardware}", firmware "${info.firmware}", maker "${info.maker}".`;
    if (/^2\./.test(info.firmware) || info.model === 'LYWSD02MMC') throw Object.assign(new Refusal(newer + facts), { telink: true });
    if (info.model !== 'LYWSD02' || !/^1\./.test(info.firmware)) throw new Refusal('This does not look like the right clock, so nothing was changed.' + facts);
    if (info.layout === null && info.maker !== STOCK_NAME) throw new Refusal('Another custom firmware is running on this clock. Go back to Xiaomi’s firmware with its own installer first.' + facts);
    if (!DISPLAYS.includes(info.display)) throw new Refusal(`This clock has a display that this firmware cannot draw on (${info.display || 'unknown'}), so nothing was changed.` + facts);
    try { await within(gatt.getPrimaryService(UPDATE), 15000, 'Update service'); } catch (e) { if (!gatt.connected) throw e; throw new Refusal('This clock has no wireless update service, so nothing was changed.' + facts); }
    return info;
  }

  /** Connects and identifies, again and again for up to 5 minutes. stopped() says that the person does not want to wait any longer */
  async function reach(device, say, log = () => {}, stopped = () => false, wait = sleep) {
    let held = 0; const end = Date.now() + 300000, halt = () => { if (stopped()) throw Object.assign(new Refusal('Stopped. Nothing was changed.'), { stopped: true }); };
    for (let n = 1; ; n++) {
      const began = Date.now(), after = () => `after ${((Date.now() - began) / 1000).toFixed(1)} s`; let connected = false;
      say(n === 1 ? 'Connecting. This can take a minute.' : `${held ? 'The clock answered, but the connection broke off.' : 'No connection yet.'} Trying again (${n}) …`);
      try { const gatt = await connect(device); connected = true; log(`Connected ${after()}`); const info = await identify(gatt); log(`Identified ${after()}`); return info; }
      catch (e) {
        log(`Attempt ${n}, ${connected ? 'connection lost' : 'no connection'} ${after()}: ${e.name}: ${e.message}`); held += connected;
        if (e instanceof Refusal) { device.gatt.disconnect(); throw e; }
        halt();
        if (n >= 20 || Date.now() > end) throw new Error(held ? 'The clock answers, but the connection breaks off every time. Switch Bluetooth off on your phone, remove the clock from this computer’s Bluetooth settings if it is listed there, put it right next to the computer and press “Connect” again.'
          : 'The clock can’t be reached. Take its batteries out for 10 seconds, put them back in and press “Connect” again.');
        await pause(device, wait); halt();
      }
    }
  }

  // ---------------------------------------------------------------- the update
  async function transfer(gatt, data, size, progress, log) {
    const service = await within(gatt.getPrimaryService(UPDATE), 30000, 'Update service'), c = {};
    for (const [k, uuid] of Object.entries(U)) c[k] = await within(service.getCharacteristic(uuid), 15000, 'Update service');
    const write = (what, bytes) => within(what.writeValueWithResponse(bytes), 20000, 'Writing');
    const got = []; let wake = () => {}, lost = false;
    const heard = e => { const v = e.target.value; for (let i = 0; i < v.byteLength; i++) got.push(v.getUint8(i)); wake(); }, gone = () => { lost = true; wake(); };
    const expect = async (code, ms) => {
      const end = Date.now() + ms;
      while (!got.length) {
        if (lost || !gatt.connected) throw new Error('The connection broke off');
        if (Date.now() >= end) throw new Error('The clock did not confirm');
        await new Promise(r => { wake = r; setTimeout(r, Math.min(500, Math.max(1, end - Date.now()))); });
      }
      const s = got.shift(); if (s === 3 && code !== 3 || s === 0x10 && code === 2) return expect(code, end - Date.now());      // a late answer to an earlier attempt
      if (s !== code) throw Object.assign(new Refusal(`The clock refused the update: ${REASONS[s] || 'code ' + hex(s)}. It keeps its present firmware.`), { code: s });
    };
    c.status.addEventListener('characteristicvaluechanged', heard); gatt.device.addEventListener('gattserverdisconnected', gone);
    let begun = false, ended = false;
    try {
      for (let n = 1; ; n++) {
        await within(c.status.startNotifications(), 15000, 'Notifications'); await write(c.memory, le(0x13000000, 4));       // flash memory, the older of the two slots
        try { await expect(0x10, 8000); begun = true; break; } catch (e) {
          if (n === 3 || e instanceof Refusal || !gatt.connected) throw e;
          log('No answer, asking for notifications once more'); try { await within(c.status.stopNotifications(), 5000, 'Notifications'); } catch {}      // the computer may think that they are still on since the last connection
        }
      }
      await write(c.pins, le(0x05060300, 4));
      while (data.length % size === 1) size--;                           // the last block has to be more than the checksum
      let said = 0;
      for (let at = 0; at < data.length;) {
        const n = Math.min(size, data.length - at);
        if (n !== said) { await write(c.length, le(n, 2)); said = n; }      // it takes a block only when a single write is exactly as long as announced
        try { await write(c.data, data.subarray(at, at + n)); await expect(2, 15000); }
        catch (e) { throw at === 0 && size > SMALL && gatt.connected && (!(e instanceof Refusal) || e.code === 5) ? new TooLong(e.message) : e; }
        at += n; progress(at / data.length);
      }
      ended = true; await write(c.memory, le(0xfe000000, 4)); await expect(2, 30000); begun = false;          // checksum right, from now on the new program is the valid one
    } catch (e) {
      if (begun && gatt.connected) try { await write(c.memory, le(0xff000000, 4)); } catch {}
      throw ended && !(e instanceof Refusal) ? Object.assign(e, { ended }) : e;
    } finally { c.status.removeEventListener('characteristicvaluechanged', heard); gatt.device.removeEventListener('gattserverdisconnected', gone); }
  }

  /** Restarts the clock, which then starts the newest complete firmware, and waits for it -> name of what is running, null: not reached */
  async function restart(device, log, wait) {
    try { const gatt = await connect(device), c = await within((await within(gatt.getPrimaryService(UPDATE), 30000, 'Update service')).getCharacteristic(U.memory), 15000, 'Update service'); await within(c.writeValueWithResponse(le(0xfd000000, 4)), 8000, 'Restart'); }
    catch (e) { log(`Restart: ${e.message}`); }                          // often the connection ends before the answer
    for (let i = 0; i < 16 && device.gatt.connected; i++) await wait(500);
    if (device.gatt.connected) device.gatt.disconnect();
    let maker = null;
    for (let i = 0; i < 10; i++) {
      await wait(i ? 4000 : 3000);
      try { maker = text(await read(await connect(device, 30000), INFO, 0x2a29)); log(`Running now: ${maker}`); return maker; } catch (e) { log(`After the restart: ${e.message}`); }
    }
    return maker;
  }

  /** The whole installation. say(text) and progress(0..1) tell what happens. Afterwards the wanted firmware runs, or it throws */
  async function install(device, image, wanted, say, progress, log = () => {}, wait = sleep) {
    let size = BLOCK;
    for (let attempt = 1; ; attempt++) {
      try {
        say(attempt === 1 ? 'Connecting …' : 'The connection broke off. Connecting again …'); const gatt = await link(device, 8, log, wait);
        say('Sending the new firmware. Keep the clock next to this device.'); progress(0); await transfer(gatt, packet(image), size, progress, log); break;
      } catch (e) {
        log(`Attempt ${attempt}: ${e.message}`);
        if (e instanceof Refusal) throw e;
        if (e instanceof TooLong) { size = SMALL; log('Going on with small packets'); }
        if (e.ended) {                                                   // everything was sent, only the answer is missing. Sending again would replace the firmware in the other slot: look first
          say('The clock is restarting …'); await wait(3000); const maker = await restart(device, log, wait); if (maker === wanted) return device.gatt;
        }
        if (attempt === 6) throw new Error(`${e.message}. The clock keeps its present firmware. Put it next to this device and try again.`);
        await (e instanceof TooLong ? wait(500) : pause(device, wait));
      }
    }
    progress(1); say('Sent. The clock is restarting …'); let maker = await restart(device, log, wait);
    if (maker !== null && maker !== wanted) { say('Asking the clock once more to restart …'); maker = await restart(device, log, wait); }
    if (maker === wanted) return device.gatt;
    throw new Error(maker !== null ? 'The firmware has arrived, but the clock is still running the one that it had before. Take the batteries out for 10 seconds, put them back in and press “Connect” again.'
      : 'The firmware was sent, but the clock could not be reached after the restart. Look at it: when it goes on normally, press “Connect” again. Otherwise take the batteries out for 10 seconds first.');
  }

  // ---------------------------------------------------------------- the time
  /** 5 bytes: seconds and time zone in whole hours. The clock ignores zones beyond 12 hours and knows no half hours: there, local time and zone 0 */
  function timeBytes(now = new Date()) {
    const s = Math.floor(now.getTime() / 1000), zone = -now.getTimezoneOffset(), whole = zone % 60 === 0 && Math.abs(zone) <= 720;
    return Uint8Array.of(...le(whole ? s : s + zone * 60, 4), (whole ? zone / 60 : 0) & 255);
  }
  async function setTime(gatt) {
    const service = await within(gatt.getPrimaryService(MAIN), 30000, 'Clock service'), c = await within(service.getCharacteristic(TIME), 15000, 'Clock service');
    await sleep(1000 - Date.now() % 1000); const want = timeBytes(new Date(Date.now() + 20)); await within(c.writeValueWithResponse(want), 15000, 'Setting the time');
    const v = await within(c.readValue(), 15000, 'Reading the time');
    return Math.abs(v.getUint32(0, true) - new DataView(want.buffer).getUint32(0, true)) < 10;      // did the clock take it?
  }

  return { INFO, UPDATE, MAIN, STOCK_NAME, OUR_NAME, Refusal, crc32, change, packet, connect, link, reach, install, timeBytes, setTime };
})();
if (typeof module !== 'undefined') module.exports = CLOCK;
