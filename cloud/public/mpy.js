// mpy.js - talk to a MicroPython board (the Pico) over a serial link, from the browser.
// Uses MicroPython's "raw REPL" (the same protocol mpremote uses): Ctrl-A enters it, each block of code
// is sent and ended with Ctrl-D, the board answers "OK", the output, \x04, the error text, \x04, ">".
//
//   const link = await SerialLink.fromWebSerial(port);      // or new SerialLink(writeFn) + link.feed(bytes)
//   const repl = new RawRepl(link, msg => console.log(msg));
//   await repl.enter();  await repl.writeFile("main.py", bytes);  await repl.softReset();

const enc = new TextEncoder(), dec = new TextDecoder();
const sleep = ms => new Promise(r => setTimeout(r, ms));

export class SerialLink {
  constructor(write) {
    this._write = write;          // async (Uint8Array) => void
    this.buf = new Uint8Array(0);
    this.waiters = [];
    this.listeners = [];          // (text) => void, for a live console
  }

  static async fromWebSerial(port, baudRate = 115200) {
    if (!port.readable) await port.open({ baudRate });
    const writer = port.writable.getWriter();
    const link = new SerialLink(async data => { await writer.write(data); });
    link.port = port;
    link.writer = writer;
    link.reader = port.readable.getReader();
    link.closed = false;
    (async () => {
      try {
        while (!link.closed) {
          const { value, done } = await link.reader.read();
          if (done) break;
          if (value) link.feed(value);
        }
      } catch (e) { link.error = e; }
    })();
    return link;
  }

  async close() {
    this.closed = true;
    try { await this.reader.cancel(); } catch {}
    try { this.reader.releaseLock(); } catch {}
    try { this.writer.releaseLock(); } catch {}
    try { await this.port.close(); } catch {}
  }

  feed(data) {
    const b = new Uint8Array(this.buf.length + data.length);
    b.set(this.buf); b.set(data, this.buf.length);
    this.buf = b;
    const text = dec.decode(data);
    for (const l of this.listeners) l(text);
    for (const w of [...this.waiters]) w();
  }

  async write(data) {
    if (typeof data === "string") data = enc.encode(data);
    for (let i = 0; i < data.length; i += 256) {           // small slices: the board's USB buffer is small
      await this._write(data.subarray(i, i + 256));
    }
  }

  clear() { this.buf = new Uint8Array(0); }

  // Wait until the received bytes contain `pattern`; return everything up to and including it.
  async readUntil(pattern, timeoutMs = 5000) {
    const pat = typeof pattern === "string" ? enc.encode(pattern) : pattern;
    const t0 = Date.now();
    for (;;) {
      const i = indexOf(this.buf, pat);
      if (i >= 0) {
        const out = this.buf.slice(0, i + pat.length);
        this.buf = this.buf.slice(i + pat.length);
        return out;
      }
      const left = timeoutMs - (Date.now() - t0);
      if (left <= 0) throw new Error(`timeout waiting for ${JSON.stringify(dec.decode(pat))} (got ${JSON.stringify(dec.decode(this.buf.slice(-120)))})`);
      await new Promise(res => {
        const w = () => { clearTimeout(tm); this.waiters = this.waiters.filter(x => x !== w); res(); };
        const tm = setTimeout(w, Math.min(left, 200));
        this.waiters.push(w);
      });
    }
  }
}

function indexOf(hay, needle) {
  outer: for (let i = 0; i + needle.length <= hay.length; i++) {
    for (let j = 0; j < needle.length; j++) if (hay[i + j] !== needle[j]) continue outer;
    return i;
  }
  return -1;
}

function b64(bytes) {
  let s = "";
  for (let i = 0; i < bytes.length; i += 0x8000) s += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  return btoa(s);
}

export class RawRepl {
  constructor(link, log = () => {}) { this.link = link; this.log = log; }

  // Stop the running program (main.py) and enter the raw REPL. Retries: a busy program may need a moment.
  async enter() {
    for (let attempt = 1; attempt <= 4; attempt++) {
      await this.link.write("\r\x03");
      await sleep(150);
      await this.link.write("\x03");
      await sleep(250);
      this.link.clear();
      await this.link.write("\r\x01");
      try {
        await this.link.readUntil("raw REPL; CTRL-B to exit\r\n>", 2500);
        return true;
      } catch (e) {
        this.log(`no answer yet (try ${attempt} of 4)`);
      }
    }
    throw new Error("The board did not answer. Is MicroPython installed? (see step 1)");
  }

  // Run code on the board. Returns its printed output; throws with the board's error text.
  async exec(code, timeoutMs = 10000) {
    await this.link.write(code);
    await this.link.write("\x04");
    const ok = await this.link.readUntil("OK", timeoutMs);
    if (dec.decode(ok).trim() !== "OK") {
      // anything before OK is unexpected (echo or noise): ignore it but keep going
    }
    const out = dec.decode(await this.link.readUntil("\x04", timeoutMs)).slice(0, -1);
    const err = dec.decode(await this.link.readUntil("\x04", timeoutMs)).slice(0, -1);
    await this.link.readUntil(">", timeoutMs);
    if (err.trim()) throw new Error(err.trim());
    return out;
  }

  async writeFile(name, bytes, progress = () => {}) {
    if (typeof bytes === "string") bytes = enc.encode(bytes);
    const tmp = name + ".tmp";
    await this.exec(`import binascii\nf=open(${JSON.stringify(tmp)},'wb')\nw=f.write`);
    const CH = 2048;
    for (let i = 0; i < bytes.length; i += CH) {
      await this.exec(`w(binascii.a2b_base64(${JSON.stringify(b64(bytes.subarray(i, i + CH)))}))`);
      progress(Math.min(bytes.length, i + CH), bytes.length);
    }
    await this.exec("f.close()");
    // check: same size and same SHA-256 as the file we sent, then rename (a half-written file never replaces a good one)
    const want = await sha256hex(bytes);
    const got = (await this.exec(
      `import hashlib\nh=hashlib.sha256()\nf=open(${JSON.stringify(tmp)},'rb')\n` +
      `while True:\n b=f.read(1024)\n if not b: break\n h.update(b)\nf.close()\nprint(binascii.hexlify(h.digest()).decode())`)).trim();
    if (got !== want) throw new Error(`${name}: check failed after copying (sha256 ${got.slice(0, 12)} instead of ${want.slice(0, 12)})`);
    await this.exec(`import os\ntry:\n os.remove(${JSON.stringify(name)})\nexcept OSError:\n pass\nos.rename(${JSON.stringify(tmp)},${JSON.stringify(name)})`);
  }

  async listFiles() {
    const out = await this.exec("import os\nfor n in sorted(os.listdir()):\n print(n, os.stat(n)[6])");
    return out.trim().split(/\r?\n/).filter(Boolean).map(l => { const [n, s] = l.split(" "); return { name: n, size: +s }; });
  }

  // Leave the raw REPL and soft-reset: the board starts main.py again.
  async softReset() {
    await this.link.write("\x02");
    await sleep(100);
    await this.link.write("\x04");
  }
}

export async function sha256hex(bytes) {
  const d = new Uint8Array(await crypto.subtle.digest("SHA-256", bytes));
  return [...d].map(x => x.toString(16).padStart(2, "0")).join("");
}
