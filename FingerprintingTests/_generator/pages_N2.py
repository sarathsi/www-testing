from pages_N1 import npage

npage('N06', 'fonts', 'Installed fonts', 'Detect ~70 fonts by measuring text width (no font API needed)', 'high',
'''
For each of ~70 font names (Windows, macOS, Android, HarmonyOS, Samsung, Xiaomi, ...), draws a test string in that font with a generic fallback and compares the width/height with the fallback alone. A difference means the font is installed. Also measures the default serif / sans-serif / monospace / system-ui fonts.
''',
'''
The installed font set identifies the OS and vendor (e.g. "HarmonyOS Sans" only on Huawei), and sometimes the OS version or region. It is one of the strongest classic fingerprints.
''',
r'''
const FONTS = ['HarmonyOS Sans', 'HarmonyOS Sans SC', 'HarmonyOS Sans TC', 'HarmonyOS Sans Condensed', 'HarmonyOS Sans Naskh Arabic',
  'HwChinese-Medium', 'Noto Sans CJK SC', 'Noto Sans CJK JP', 'Noto Sans SC', 'Noto Serif CJK SC', 'Noto Sans', 'Noto Serif',
  'Noto Color Emoji', 'Noto Sans Arabic', 'Noto Sans Devanagari', 'Noto Sans Thai', 'Noto Sans Hebrew', 'Noto Sans Mono',
  'Roboto', 'Roboto Condensed', 'Roboto Mono', 'Roboto Flex', 'Google Sans', 'Google Sans Text', 'Product Sans', 'Droid Sans',
  'Droid Sans Mono', 'Droid Serif', 'Cutive Mono', 'Coming Soon', 'Dancing Script', 'Carrois Gothic SC', 'Source Sans Pro',
  'Source Han Sans SC', 'SamsungOne', 'Samsung Sans', 'SECRobotoLight', 'MiSans', 'MI Lan Pro', 'OPPOSans', 'vivo Sans', 'FZLanTingHei',
  'Arial', 'Helvetica', 'Helvetica Neue', 'Times New Roman', 'Times', 'Courier New', 'Courier', 'Georgia', 'Verdana', 'Tahoma',
  'Trebuchet MS', 'Comic Sans MS', 'Impact', 'Segoe UI', 'Segoe UI Emoji', 'Calibri', 'Cambria', 'Consolas', 'Microsoft YaHei',
  'SimSun', 'SimHei', 'PingFang SC', 'Hiragino Sans', 'SF Pro', 'Menlo', 'Monaco', 'Apple Color Emoji', 'Ubuntu', 'DejaVu Sans',
  'Liberation Sans', 'Cantarell'];
const BASES = ['monospace', 'serif', 'sans-serif'];
const TEXT = 'mmmmmmmmmmlli WwQq 1234 中文字体 ÅÉ';

runTest('N06', async function () {
  const ctx = document.createElement('canvas').getContext('2d');
  // Width + height of TEXT in a given CSS font-family list
  const measure = (family) => { ctx.font = '48px ' + family; const m = ctx.measureText(TEXT);
                                return m.width.toFixed(3) + 'x' + (m.actualBoundingBoxAscent + m.actualBoundingBoxDescent).toFixed(3); };
  const base = {};
  for (const b of BASES) base[b] = measure(b);
  const installed = [];
  for (const font of FONTS) {
    // installed if, for any fallback, the size differs from the fallback alone
    if (BASES.some(b => measure('"' + font + '", ' + b) !== base[b])) installed.push(font);
  }
  const generics = {};
  for (const g of ['serif', 'sans-serif', 'monospace', 'cursive', 'fantasy', 'system-ui', 'math', 'emoji', 'ui-rounded'])
    generics[g] = measure(g);
  let checkApi = null;
  try { checkApi = FONTS.filter(f => document.fonts.check('16px "' + f + '"')).length; } catch (e) {}
  const result = { installedFonts: installed, installedCount: installed.length, genericFontMetrics: generics,
                   fontsHash: await sha256(stableStringify([installed, generics])) };
  show('Installed fonts detected (' + installed.length + ' of ' + FONTS.length + ' tested)', installed.map(f => ({ font: f })));
  show('Generic font families (width x height of the test string)', generics);
  note('document.fonts.check() says ' + checkApi + ' fonts are available (less reliable).');
  return result;
});
''')

npage('N07', 'audio', 'Audio fingerprint', 'OfflineAudioContext: oscillator + compressor, sum the output samples', 'med',
'''
Renders a 10 kHz triangle wave through a dynamics compressor in an <code>OfflineAudioContext</code> (no sound is played) and sums the output samples — the standard audio fingerprint used by FingerprintJS. Also reads the audio output properties (sample rate, channel count).
''',
'''
The tiny floating-point differences in the audio DSP code (CPU, compiler, SIMD path) give a value that is stable per device type and browser build. No permission and no sound needed.
''',
r'''
runTest('N07', async function () {
  const OfflineCtx = window.OfflineAudioContext || window.webkitOfflineAudioContext;
  const ctx = new OfflineCtx(1, 5000, 44100);
  const osc = ctx.createOscillator();
  osc.type = 'triangle';
  osc.frequency.value = 10000;
  const comp = ctx.createDynamicsCompressor();
  comp.threshold.value = -50; comp.knee.value = 40; comp.ratio.value = 12; comp.attack.value = 0; comp.release.value = 0.25;
  osc.connect(comp); comp.connect(ctx.destination);
  osc.start(0);
  const buffer = await ctx.startRendering();          // renders offline, nothing is played
  const samples = buffer.getChannelData(0);
  let sum = 0;
  for (let i = 4500; i < 5000; i++) sum += Math.abs(samples[i]);
  const result = {
    compressorSum: sum,                                 // the classic "audio fingerprint" number
    samplesHash: await sha256(samples),
  };
  try {
    const ac = new (window.AudioContext || window.webkitAudioContext)();
    result.sampleRate = ac.sampleRate;
    result.maxChannelCount = ac.destination.maxChannelCount;
    result.baseLatency = ac.baseLatency;
    ac.close();
  } catch (e) { result.audioContext = 'THROWS: ' + e.message; }
  show('Audio fingerprint', result);
  return result;
});
''')

npage('N08', 'js_engine', 'JavaScript engine, math and Intl', 'Math function results, Intl/locale/time zone, engine quirks', 'med',
'''
Computes JavaScript math functions whose last digits differ between engines/versions (<code>Math.tan(-1e300)</code>, <code>Math.sinh(1)</code>, ...), reads locale, time zone, calendar and number formatting from <code>Intl</code>, and checks engine quirks (error stack format, number of window globals, newest supported JS features).
''',
'''
These reveal the JS engine version (V8 14.4 in ArkWeb), the user's language/region and time zone. Time zone + language is a strong per-user signal; the global-property count also changes with injected browser scripts.
''',
r'''
runTest('N08', async function () {
  const math = {
    'tan(-1e300)': Math.tan(-1e300), 'sinh(1)': Math.sinh(1), 'cosh(10)': Math.cosh(10), 'tanh(0.5)': Math.tanh(0.5),
    'asinh(1)': Math.asinh(1), 'acosh(1e300)': Math.acosh(1e300), 'atanh(0.5)': Math.atanh(0.5),
    'expm1(1)': Math.expm1(1), 'log1p(10)': Math.log1p(10), 'cbrt(100)': Math.cbrt(100),
    'pow(PI,-100)': Math.pow(Math.PI, -100), 'exp(10)': Math.exp(10), 'atan2(0.04,-0.8)': Math.atan2(0.04, -0.8),
    'sin(1e10)': Math.sin(1e10),
  };
  const dtf = Intl.DateTimeFormat().resolvedOptions();
  const intl = {
    locale: dtf.locale, calendar: dtf.calendar, numberingSystem: dtf.numberingSystem, timeZone: dtf.timeZone,
    hourCycle: new Intl.DateTimeFormat(undefined, { hour: 'numeric' }).resolvedOptions().hourCycle || null,
    timezoneOffsetMinutes: new Date(2026, 0, 1).getTimezoneOffset(),
    numberFormat: new Intl.NumberFormat().format(1234567.891),
    dateFormat: new Date(Date.UTC(2026, 0, 2, 3, 4, 5)).toLocaleString(),
    collatorSort: ['a', 'ä', 'z', 'Å', 'ø'].sort(new Intl.Collator().compare).join(''),
    supportedTimeZones: Intl.supportedValuesOf ? Intl.supportedValuesOf('timeZone').length : null,
    supportedCurrencies: Intl.supportedValuesOf ? Intl.supportedValuesOf('currency').length : null,
  };
  let stackFirstLine = '';
  try { null.x; } catch (e) { stackFirstLine = String(e.stack).split('\n')[0]; }
  const engine = {
    errorMessage: stackFirstLine,
    evalToStringLength: eval.toString().length,
    windowGlobalCount: Object.getOwnPropertyNames(window).length,
    newestFeatures: {
      'Array.fromAsync': typeof Array.fromAsync, 'Promise.try': typeof Promise.try, 'Iterator.from': typeof (self.Iterator && Iterator.from),
      'Set.prototype.union': typeof Set.prototype.union, 'RegExp.escape': typeof RegExp.escape, 'Math.sumPrecise': typeof Math.sumPrecise,
      'Error.isError': typeof Error.isError, 'Float16Array': typeof self.Float16Array, 'Temporal': typeof self.Temporal,
    },
  };
  show('Math results (last digits are engine specific)', math);
  show('Intl / locale / time zone', intl);
  show('Engine quirks', engine);
  return { math, mathHash: await sha256(stableStringify(math)), intl, engine };
});
''')

npage('N09', 'timers', 'Timers and isolation', 'performance.now / Date resolution, SharedArrayBuffer, JS heap limit', 'low',
'''
Measures the smallest step of <code>performance.now()</code> and <code>Date.now()</code>, checks whether the page is cross-origin isolated (which enables high-resolution timers and <code>SharedArrayBuffer</code>), and reads Chrome's <code>performance.memory.jsHeapSizeLimit</code>, which depends on device RAM.
''',
'''
Precise timers enable timing side channels (cache attacks, Spectre) without any GPU API. Chromium rounds <code>performance.now()</code> to 100 µs when not cross-origin isolated (same as the WebGPU C02 result). The heap limit reveals a RAM class.
''',
r'''
function minStep(clock, ms) {
  const steps = [];
  let last = clock();
  const end = performance.now() + ms;
  while (performance.now() < end) { const t = clock(); if (t !== last) { steps.push(t - last); last = t; } }
  return steps.length ? Math.min(...steps) : null;
}

runTest('N09', async function () {
  const result = {
    perfNowMinStepUs: +(minStep(() => performance.now(), 200) * 1000).toFixed(1),
    dateNowMinStepMs: minStep(() => Date.now(), 200),
    crossOriginIsolated: self.crossOriginIsolated,
    sharedArrayBuffer: typeof SharedArrayBuffer,
    jsHeapSizeLimit: performance.memory ? performance.memory.jsHeapSizeLimit : null,
  };
  // A rough "CPU speed class": how many loop iterations in 50 ms
  let n = 0;
  const end = performance.now() + 50;
  while (performance.now() < end) { for (let i = 0; i < 1000; i++) n++; }
  result.cpuLoopClass = 2 ** Math.round(Math.log2(n));
  show('Timers', result);
  return result;
});
''')

npage('N10', 'media', 'Media codecs, hardware decoders and DRM', 'canPlayType, MediaCapabilities (power-efficient = hardware), EME key systems, TTS voices', 'med',
'''
Asks which audio/video formats can be played (<code>canPlayType</code>, <code>MediaSource.isTypeSupported</code>), whether decoding H.264 / HEVC / VP9 / AV1 at 1080p and 4K is "smooth" and "power-efficient" (that means a <b>hardware decoder</b>) via <code>navigator.mediaCapabilities</code>, which DRM systems exist (Widevine, PlayReady, Huawei WisePlay, ClearKey), and the list of text-to-speech voices.
''',
'''
Hardware decoder support identifies the SoC (chip) family; DRM systems identify the vendor (WisePlay only on Huawei); TTS voices reveal installed language packs. Classic fingerprint, no WebGPU involved.
''',
r'''
const TYPES = ['video/mp4; codecs="avc1.42E01E"', 'video/mp4; codecs="avc1.640028"', 'video/mp4; codecs="hvc1.1.6.L93.B0"',
  'video/mp4; codecs="hev1.1.6.L93.B0"', 'video/webm; codecs="vp8"', 'video/webm; codecs="vp9"', 'video/webm; codecs="vp09.02.10.10"',
  'video/mp4; codecs="av01.0.05M.08"', 'video/mp4; codecs="dvh1.05.06"', 'video/ogg; codecs="theora"', 'audio/mp4; codecs="mp4a.40.2"',
  'audio/mp4; codecs="ec-3"', 'audio/mp4; codecs="ac-3"', 'audio/webm; codecs="opus"', 'audio/ogg; codecs="vorbis"', 'audio/flac',
  'audio/mpeg', 'audio/wav', 'audio/aac', 'application/vnd.apple.mpegurl', 'application/x-mpegURL'];
const DECODE = [['h264', 'video/mp4; codecs="avc1.640028"'], ['hevc', 'video/mp4; codecs="hvc1.1.6.L120.B0"'],
                ['vp9', 'video/webm; codecs="vp09.00.40.08"'], ['av1', 'video/mp4; codecs="av01.0.12M.08"']];
const KEY_SYSTEMS = ['com.widevine.alpha', 'com.microsoft.playready', 'com.microsoft.playready.recommendation',
                     'com.wiseplay.drm', 'com.chinadrm.drm', 'org.w3.clearkey', 'com.apple.fps'];

runTest('N10', async function () {
  const v = document.createElement('video');
  const canPlay = {}, mse = {};
  for (const t of TYPES) {
    canPlay[t] = v.canPlayType(t) || 'no';
    mse[t] = window.MediaSource ? MediaSource.isTypeSupported(t) : null;
  }
  const decode = {};
  for (const [name, contentType] of DECODE) {
    for (const [w, h] of [[1920, 1080], [3840, 2160]]) {
      try {
        const r = await navigator.mediaCapabilities.decodingInfo({ type: 'media-source',
          video: { contentType, width: w, height: h, bitrate: 8000000, framerate: 30 } });
        decode[name + ' ' + h + 'p'] = (r.supported ? 'supported' : 'NO') + (r.smooth ? ', smooth' : '') +
                                       (r.powerEfficient ? ', power-efficient (HW)' : '');
      } catch (e) { decode[name + ' ' + h + 'p'] = 'error'; }
    }
  }
  const drm = {};
  for (const ks of KEY_SYSTEMS) {
    try {
      await navigator.requestMediaKeySystemAccess(ks, [{ initDataTypes: ['cenc'],
        videoCapabilities: [{ contentType: 'video/mp4; codecs="avc1.42E01E"' }] }]);
      drm[ks] = 'available';
    } catch (e) { drm[ks] = 'no'; }
  }
  const voices = await new Promise((resolve) => {
    if (!window.speechSynthesis) return resolve(null);
    const list = speechSynthesis.getVoices();
    if (list.length) return resolve(list);
    speechSynthesis.onvoiceschanged = () => resolve(speechSynthesis.getVoices());
    setTimeout(() => resolve(speechSynthesis.getVoices()), 1500);
  });
  const voiceNames = voices ? voices.map(x => x.name + ' (' + x.lang + ')').sort() : null;
  show('Hardware decoding (mediaCapabilities)', decode);
  show('DRM key systems', drm, null, { highlight: r => r.value === 'available' });
  show('canPlayType / MediaSource', TYPES.map(t => ({ type: t, canPlayType: canPlay[t], MediaSource: mse[t] })));
  show('Text-to-speech voices (' + (voiceNames ? voiceNames.length : 0) + ')', (voiceNames || []).slice(0, 30).map(n => ({ voice: n })));
  return { canPlay, mse, decode, drm, voiceCount: voiceNames ? voiceNames.length : null,
           voicesHash: voiceNames ? await sha256(voiceNames.join('|')) : null };
});
''')
