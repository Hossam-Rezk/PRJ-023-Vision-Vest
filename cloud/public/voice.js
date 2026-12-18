// voice.js - speaks the dashboard's messages.
//
// "built-in" (default): plays recorded clips (public/voice/*.mp3, made by scripts/make_voice.sh) with Web Audio.
//   Works on every browser, also where the device has no speech voice installed (Chrome on Linux, some
//   Android and Windows setups) - the usual reason the browser's own speech stays silent.
// "device": the browser's speech synthesis. If it does not start within 1.5 s it is taken as broken and the
//   built-in clips are used instead.
//
// Browsers only allow sound after a tap: call unlock() inside a click handler (Start, Test voice).
export const CLIPS = ["STOP", "LEFT", "RIGHT", "FORWARD", "SENSOR_LOST", "SENSOR_FAULT", "CAMERA_LOST", "BATTERY_LOW", "READY"];

export class Voice {
  constructor(log = () => {}) {
    this.log = log;
    this.mode = localStorage.getItem("vv.voiceMode") === "device" ? "device" : "builtin";
    this.ctx = null;
    this.buffers = {};
    this.loading = null;
    this.current = null;          // { key, source }
    this.next = null;             // the newest message waiting for the current one to finish
    this.deviceOk = null;         // null = not tried yet, true / false after the first try
    this.played = [];             // [time, key, engine] - shown in the log, used by the tests
    this.synth = window.speechSynthesis || null;
    this.utterances = [];         // keep references: Chrome drops utterances that are garbage-collected
  }

  // Must run inside a user gesture (click / tap).
  unlock() {
    try { if (navigator.audioSession) navigator.audioSession.type = "playback"; } catch {}   // iPhone: play even in silent mode
    const AC = window.AudioContext || window.webkitAudioContext;
    if (!this.ctx && AC) this.ctx = new AC();
    if (this.ctx) {
      const b = this.ctx.createBuffer(1, 1, 22050), s = this.ctx.createBufferSource();   // a tiny silent sound unlocks iOS
      s.buffer = b; s.connect(this.ctx.destination); s.start(0);
      if (this.ctx.state !== "running") this.ctx.resume().catch(() => {});
    }
    if (this.synth) { try { this.synth.resume(); } catch {} }
    return this.load();
  }

  load() {
    if (!this.loading) {
      this.loading = Promise.all(CLIPS.map(async k => {
        try {
          const data = await (await fetch("/voice/" + k + ".mp3")).arrayBuffer();
          this.buffers[k] = await new Promise((ok, bad) => {
            const p = this.ctx.decodeAudioData(data, ok, bad);      // callback form: also older Safari
            if (p && p.then) p.then(ok, bad);
          });
        } catch (e) { this.log("WARNING", "voice", `clip ${k} not loaded: ${e && e.message || e}`); }
      })).then(() => Object.keys(this.buffers).length);
    }
    return this.loading;
  }

  setMode(m) {
    this.mode = m === "device" ? "device" : "builtin";
    localStorage.setItem("vv.voiceMode", this.mode);
    this.deviceOk = null;
  }

  status() {
    if (!this.ctx) return { text: "press Start", cls: "" };
    if (this.ctx.state !== "running") return { text: "sound blocked: tap Test voice", cls: "bad" };
    if (this.mode === "device" && this.deviceOk !== false) return { text: this.deviceOk ? "device voice" : "device voice (testing)", cls: "ok" };
    const n = Object.keys(this.buffers).length;
    if (!n) return { text: "loading voice ...", cls: "warn" };
    return { text: this.mode === "device" ? "built-in voice (device voice silent)" : "built-in voice", cls: "ok" };
  }

  stop() {
    this.next = null;
    if (this.current) { try { this.current.source.stop(); } catch {} this.current = null; }
    if (this.synth) { try { this.synth.cancel(); } catch {} }
  }

  // urgent: cut off whatever is playing (STOP). Otherwise wait for it, and keep only the newest message.
  say(key, text, urgent = false) {
    if (this.ctx && this.ctx.state !== "running") this.ctx.resume().catch(() => {});
    if (this.mode === "device" && this.deviceOk !== false && this.synth) return this.speakDevice(key, text, urgent);
    return this.playClip(key, text, urgent);
  }

  playClip(key, text, urgent) {
    const buf = this.buffers[key];
    if (!this.ctx || !buf) {                     // not loaded (yet): the device voice is better than nothing
      if (this.synth && text) return this.speakDevice(key, text, urgent, true);
      return false;
    }
    if (this.current) {
      if (!urgent) { this.next = [key, text]; return true; }
      try { this.current.source.stop(); } catch {}
    }
    const src = this.ctx.createBufferSource();
    src.buffer = buf;
    src.connect(this.ctx.destination);
    const me = { key, source: src };
    src.onended = () => {
      if (this.current !== me) return;
      this.current = null;
      if (this.next) { const [k, t] = this.next; this.next = null; this.playClip(k, t, false); }
    };
    this.current = me;
    src.start(0);
    this.played.push([Date.now(), key, "built-in"]);
    return true;
  }

  speakDevice(key, text, urgent, noFallback = false) {
    const go = () => {
      const u = new SpeechSynthesisUtterance(text);
      const vs = this.synth.getVoices();
      const v = vs.find(v => /^en(-|_)/i.test(v.lang) && v.localService) || vs.find(v => /^en/i.test(v.lang));
      if (v) u.voice = v;
      u.rate = 1.1; u.volume = 1;
      let started = false;
      u.onstart = () => { started = true; if (!this.deviceOk) { this.deviceOk = true; this.log("INFO", "voice", "device voice works" + (v ? ": " + v.name : "")); } };
      u.onend = u.onerror = () => { this.utterances = this.utterances.filter(x => x !== u); };
      this.utterances.push(u);
      this.synth.speak(u);
      this.played.push([Date.now(), key, "device"]);
      if (!noFallback && this.deviceOk !== true) {
        setTimeout(() => {
          if (started || this.deviceOk) return;
          this.deviceOk = false;
          try { this.synth.cancel(); } catch {}
          this.log("WARNING", "voice", "the device's speech voice stayed silent: using the built-in voice");
          this.playClip(key, text, true);
        }, 1500);
      }
    };
    if (urgent && (this.synth.speaking || this.synth.pending)) {
      this.synth.cancel();
      setTimeout(go, 80);                        // Chrome drops an utterance spoken right after cancel()
    } else go();
    return true;
  }
}
