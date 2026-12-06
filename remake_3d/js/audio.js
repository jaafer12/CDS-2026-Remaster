// Tactical Web Audio Synthesizer for Conflict: Desert Storm 2026 3D Remake
window.TacticalAudio = (function () {
  let ctx = null;
  let master = null;
  let noiseBuf = null;
  let windStarted = false;

  function ensure() {
    if (!ctx) {
      ctx = new (window.AudioContext || window.webkitAudioContext)();
      master = ctx.createGain();
      master.gain.value = 0.55;
      master.connect(ctx.destination);

      const len = ctx.sampleRate * 2;
      noiseBuf = ctx.createBuffer(1, len, ctx.sampleRate);
      const d = noiseBuf.getChannelData(0);
      for (let i = 0; i < len; i++) d[i] = Math.random() * 2 - 1;
    }
    if (ctx.state === "suspended") ctx.resume();
    if (!windStarted) startWind();
  }

  function startWind() {
    windStarted = true;
    const src = ctx.createBufferSource();
    src.buffer = noiseBuf;
    src.loop = true;
    const filt = ctx.createBiquadFilter();
    filt.type = "bandpass";
    filt.frequency.value = 320;
    filt.Q.value = 1.6;
    const g = ctx.createGain();
    g.gain.value = 0.055;
    src.connect(filt);
    filt.connect(g);
    g.connect(master);
    src.start();
  }

  function playGunshot(type = "rifle", dist = 0) {
    ensure();
    const atten = Math.max(0.06, 1.0 / (1.0 + dist * 0.025));
    const now = ctx.currentTime;

    const src = ctx.createBufferSource();
    src.buffer = noiseBuf;
    const filt = ctx.createBiquadFilter();
    const g = ctx.createGain();

    if (type === "sniper") {
      filt.type = "lowpass";
      filt.frequency.setValueAtTime(2600, now);
      filt.frequency.exponentialRampToValueAtTime(220, now + 0.32);
      g.gain.setValueAtTime(0.85 * atten, now);
      g.gain.exponentialRampToValueAtTime(0.001, now + 0.38);
    } else if (type === "suppressed") {
      filt.type = "bandpass";
      filt.frequency.setValueAtTime(1600, now);
      filt.Q.value = 1.8;
      g.gain.setValueAtTime(0.28 * atten, now);
      g.gain.exponentialRampToValueAtTime(0.001, now + 0.09);
    } else if (type === "lmg") {
      filt.type = "lowpass";
      filt.frequency.setValueAtTime(1800, now);
      filt.frequency.exponentialRampToValueAtTime(180, now + 0.16);
      g.gain.setValueAtTime(0.65 * atten, now);
      g.gain.exponentialRampToValueAtTime(0.001, now + 0.18);
    } else {
      // M16 / AK rifle
      filt.type = "lowpass";
      filt.frequency.setValueAtTime(2200, now);
      filt.frequency.exponentialRampToValueAtTime(260, now + 0.14);
      g.gain.setValueAtTime(0.55 * atten, now);
      g.gain.exponentialRampToValueAtTime(0.001, now + 0.16);
    }

    src.connect(filt);
    filt.connect(g);
    g.connect(master);
    src.start(now);
    src.stop(now + 0.42);

    // Punchy low thump
    const osc = ctx.createOscillator();
    const og = ctx.createGain();
    osc.type = "triangle";
    osc.frequency.setValueAtTime(type === "sniper" ? 130 : 170, now);
    osc.frequency.exponentialRampToValueAtTime(38, now + 0.09);
    og.gain.setValueAtTime((type === "suppressed" ? 0.12 : 0.42) * atten, now);
    og.gain.exponentialRampToValueAtTime(0.001, now + 0.1);
    osc.connect(og);
    og.connect(master);
    osc.start(now);
    osc.stop(now + 0.12);
  }

  function playExplosion(dist = 0) {
    ensure();
    const atten = Math.max(0.18, 1.0 / (1.0 + dist * 0.012));
    const now = ctx.currentTime;

    const src = ctx.createBufferSource();
    src.buffer = noiseBuf;
    const filt = ctx.createBiquadFilter();
    filt.type = "lowpass";
    filt.frequency.setValueAtTime(750, now);
    filt.frequency.exponentialRampToValueAtTime(65, now + 1.4);
    const g = ctx.createGain();
    g.gain.setValueAtTime(1.1 * atten, now);
    g.gain.exponentialRampToValueAtTime(0.001, now + 1.55);

    src.connect(filt);
    filt.connect(g);
    g.connect(master);
    src.start(now);
    src.stop(now + 1.6);

    const sub = ctx.createOscillator();
    const sg = ctx.createGain();
    sub.type = "sine";
    sub.frequency.setValueAtTime(92, now);
    sub.frequency.exponentialRampToValueAtTime(22, now + 0.7);
    sg.gain.setValueAtTime(0.9 * atten, now);
    sg.gain.exponentialRampToValueAtTime(0.001, now + 0.75);
    sub.connect(sg);
    sg.connect(master);
    sub.start(now);
    sub.stop(now + 0.8);
  }

  function playHitmarker() {
    ensure();
    const now = ctx.currentTime;
    const osc = ctx.createOscillator();
    const g = ctx.createGain();
    osc.type = "square";
    osc.frequency.setValueAtTime(1400, now);
    osc.frequency.exponentialRampToValueAtTime(620, now + 0.045);
    g.gain.setValueAtTime(0.16, now);
    g.gain.exponentialRampToValueAtTime(0.001, now + 0.05);
    osc.connect(g);
    g.connect(master);
    osc.start(now);
    osc.stop(now + 0.055);
  }

  function playReload() {
    ensure();
    const now = ctx.currentTime;
    [0, 0.22, 0.48].forEach((offset, i) => {
      const osc = ctx.createOscillator();
      const g = ctx.createGain();
      osc.type = "triangle";
      osc.frequency.setValueAtTime(320 + i * 160, now + offset);
      g.gain.setValueAtTime(0.14, now + offset);
      g.gain.exponentialRampToValueAtTime(0.001, now + offset + 0.06);
      osc.connect(g);
      g.connect(master);
      osc.start(now + offset);
      osc.stop(now + offset + 0.07);
    });
  }

  function playBeep(freq = 920) {
    ensure();
    const now = ctx.currentTime;
    const osc = ctx.createOscillator();
    const g = ctx.createGain();
    osc.type = "sine";
    osc.frequency.setValueAtTime(freq, now);
    g.gain.setValueAtTime(0.22, now);
    g.gain.exponentialRampToValueAtTime(0.001, now + 0.12);
    osc.connect(g);
    g.connect(master);
    osc.start(now);
    osc.stop(now + 0.13);
  }

  function playRadioClick() {
    ensure();
    const now = ctx.currentTime;
    const src = ctx.createBufferSource();
    src.buffer = noiseBuf;
    const filt = ctx.createBiquadFilter();
    filt.type = "bandpass";
    filt.frequency.value = 2100;
    const g = ctx.createGain();
    g.gain.setValueAtTime(0.14, now);
    g.gain.exponentialRampToValueAtTime(0.001, now + 0.07);
    src.connect(filt);
    filt.connect(g);
    g.connect(master);
    src.start(now);
    src.stop(now + 0.08);
  }

  return {
    ensure,
    playGunshot,
    playExplosion,
    playHitmarker,
    playReload,
    playBeep,
    playRadioClick,
  };
})();
