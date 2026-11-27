from pages_N1 import npage

npage('N11', 'api_surface', 'Web API surface', 'Which of ~90 Web APIs and CSS features exist (browser build / flags)', 'med',
'''
Checks the presence of ~70 JavaScript APIs (Bluetooth, USB, Serial, WebXR, Web Share, Contacts, Battery, Payment, Barcode detection, File System Access, AI APIs, ...) and ~20 CSS features (<code>CSS.supports</code>).
''',
'''
Which APIs exist depends on the browser, its version and its build flags. ArkWeb's set differs from Chrome's, so it identifies the browser even with a fake User-Agent. (WebGPU's own presence, <code>navigator.gpu</code>, is one bit of this list.)
''',
r'''
const NAV = ['bluetooth', 'usb', 'serial', 'hid', 'xr', 'gpu', 'ml', 'share', 'canShare', 'contacts', 'getBattery', 'connection',
  'wakeLock', 'vibrate', 'credentials', 'keyboard', 'virtualKeyboard', 'windowControlsOverlay', 'userActivation', 'scheduling',
  'ink', 'presentation', 'mediaSession', 'geolocation', 'storage', 'storageBuckets', 'locks', 'clipboard', 'login', 'managed',
  'devicePosture', 'setAppBadge', 'getInstalledRelatedApps', 'protectedAudience', 'joinAdInterestGroup', 'runAdAuction',
  'deprecatedRunAdAuctionEnforcesKAnonymity', 'mediaDevices', 'permissions', 'serviceWorker', 'getGamepads', 'requestMIDIAccess'];
const WIN = ['PaymentRequest', 'BarcodeDetector', 'FaceDetector', 'TextDetector', 'EyeDropper', 'IdleDetector', 'NDEFReader',
  'documentPictureInPicture', 'SharedWorker', 'Sanitizer', 'cookieStore', 'WebTransport', 'WebSocketStream', 'showOpenFilePicker',
  'showSaveFilePicker', 'showDirectoryPicker', 'launchQueue', 'LanguageModel', 'Translator', 'Summarizer', 'Writer', 'Rewriter',
  'LanguageDetector', 'ai', 'queryLocalFonts', 'getScreenDetails', 'PressureObserver', 'ViewTransition', 'Highlight', 'trustedTypes',
  'WebAssembly', 'VideoDecoder', 'AudioEncoder', 'ImageDecoder', 'MediaStreamTrackProcessor', 'CaptureController', 'Fence',
  'SharedStorage', 'sharedStorage', 'Observable', 'ScrollTimeline', 'CSSMarginRule', 'Accelerometer', 'Gyroscope',
  'AbsoluteOrientationSensor', 'AmbientLightSensor', 'Magnetometer', 'DeviceMotionEvent', 'DeviceOrientationEvent',
  'TouchEvent', 'PointerEvent', 'OffscreenCanvas', 'WebGL2RenderingContext', 'GPU', 'XRSystem', 'Notification', 'PushManager',
  'SyncManager', 'PeriodicSyncManager', 'BackgroundFetchManager', 'ContentIndex', 'MediaSession', 'Profiler', 'Scheduler'];
const CSS_FEATURES = ['display: grid', 'display: contents', 'container-type: inline-size', 'anchor-name: --a',
  'field-sizing: content', 'interpolate-size: allow-keywords', 'text-wrap: balance', 'text-wrap: pretty', 'view-transition-name: a',
  'color: color-mix(in srgb, red, blue)', 'color: oklch(0.5 0.1 100)', 'color: light-dark(red, blue)', 'height: 1dvh',
  'font-palette: dark', 'reading-flow: normal', 'scroll-timeline-name: --t', 'appearance: base-select', 'corner-shape: squircle',
  'text-box: trim-both cap alphabetic', 'position-try-fallbacks: flip-block'];

runTest('N11', async function () {
  const navApis = {}, winApis = {}, css = {};
  for (const n of NAV) navApis[n] = n in navigator;
  for (const n of WIN) winApis[n] = n in window;
  for (const f of CSS_FEATURES) css[f] = CSS.supports(f);
  const present = (o) => Object.keys(o).filter(k => o[k]);
  show('navigator.* APIs present (' + present(navApis).length + ' of ' + NAV.length + ')',
       Object.keys(navApis).map(k => ({ api: 'navigator.' + k, present: navApis[k] ? 'yes' : '-' })));
  show('window.* APIs present (' + present(winApis).length + ' of ' + WIN.length + ')',
       Object.keys(winApis).map(k => ({ api: k, present: winApis[k] ? 'yes' : '-' })));
  show('CSS features (' + present(css).length + ' of ' + CSS_FEATURES.length + ')',
       Object.keys(css).map(k => ({ feature: k, supported: css[k] ? 'yes' : '-' })));
  return { navApis, winApis, css, apiSurfaceHash: await sha256(stableStringify([navApis, winApis, css])) };
});
''')

npage('N12', 'storage_permissions', 'Storage quota and permission states', 'navigator.storage.estimate (reveals disk size), permission states', 'med',
'''
Reads the storage quota (<code>navigator.storage.estimate()</code>), whether storage is persisted, and the state (granted / denied / prompt) of 20 permissions via <code>navigator.permissions.query()</code>. Nothing is requested; only the current state is read.
''',
'''
Chromium sets the quota as a share of the free disk space, so the quota reveals the phone's storage size and how full it is (changes slowly). Permission states reveal what the user granted to this site before. Both work without WebGPU.
''',
r'''
const PERMISSIONS = ['geolocation', 'notifications', 'camera', 'microphone', 'clipboard-read', 'clipboard-write', 'persistent-storage',
  'midi', 'accelerometer', 'gyroscope', 'magnetometer', 'ambient-light-sensor', 'background-sync', 'push', 'screen-wake-lock',
  'idle-detection', 'storage-access', 'window-management', 'local-fonts', 'display-capture'];

runTest('N12', async function () {
  const result = {};
  if (navigator.storage && navigator.storage.estimate) {
    const e = await navigator.storage.estimate();
    result.quotaBytes = e.quota;
    result.quotaGB = +(e.quota / 1e9).toFixed(2);
    result.usageBytes = e.usage;
    result.persisted = navigator.storage.persisted ? await navigator.storage.persisted() : null;
  }
  const perms = {};
  for (const name of PERMISSIONS) {
    try {
      const desc = name === 'push' ? { name, userVisibleOnly: true } : { name };
      perms[name] = (await navigator.permissions.query(desc)).state;
    } catch (e) { perms[name] = 'unsupported'; }
  }
  result.permissions = perms;
  result.notificationPermission = window.Notification ? Notification.permission : null;
  result.indexedDB = !!window.indexedDB;
  try { localStorage.setItem('__t', '1'); localStorage.removeItem('__t'); result.localStorage = true; } catch (e) { result.localStorage = false; }
  show('Storage', { 'quota (GB)': result.quotaGB, 'usage (bytes)': result.usageBytes, persisted: result.persisted,
                    indexedDB: result.indexedDB, localStorage: result.localStorage });
  show('Permission states', perms, null, { highlight: r => r.value === 'granted' });
  return result;
});
''')

npage('N13', 'network_webrtc', 'Network, WebRTC and battery', 'Connection type, WebRTC codecs and ICE candidates (IP leak?), battery', 'med',
'''
Reads <code>navigator.connection</code> (network type, estimated speed), the WebRTC codec capabilities (<code>RTCRtpSender.getCapabilities</code>), gathers local WebRTC ICE candidates <b>without any server</b> and checks whether they reveal a local IP address or a hidden mDNS name, and reads battery status.
''',
'''
The codec list identifies the browser and hardware encoders. If an ICE candidate contains a real local IP address, that is a classic privacy leak (modern browsers hide it behind a random <code>.local</code> name). Network speed and battery change over time, so they are weak but extra signals.
''',
r'''
runTest('N13', async function () {
  const result = {};
  const c = navigator.connection;
  result.connection = c ? { type: c.type || null, effectiveType: c.effectiveType, saveData: c.saveData } : null;
  const volatile = c ? { rttMs: c.rtt, downlinkMbps: c.downlink } : null;
  // WebRTC codec lists
  const codecs = (kind) => window.RTCRtpSender && RTCRtpSender.getCapabilities
    ? RTCRtpSender.getCapabilities(kind).codecs.map(x => x.mimeType + (x.sdpFmtpLine ? ' ' + x.sdpFmtpLine : '')).sort() : null;
  const audio = codecs('audio'), video = codecs('video');
  result.webrtcAudioCodecs = audio ? audio.length : null;
  result.webrtcVideoCodecs = video ? video.length : null;
  result.webrtcCodecsHash = await sha256(stableStringify([audio, video]));
  // Local ICE candidates (no STUN server): do they show a real IP or a random .local name?
  const candidates = [];
  if (window.RTCPeerConnection) {
    const pc = new RTCPeerConnection({ iceServers: [] });
    pc.createDataChannel('x');
    pc.onicecandidate = (e) => { if (e.candidate && e.candidate.candidate) candidates.push(e.candidate.candidate); };
    await pc.setLocalDescription(await pc.createOffer());
    await new Promise(res => setTimeout(res, 2000));
    pc.close();
  }
  const kinds = candidates.map(line => {
    const addr = line.split(' ')[4] || '';
    const kind = addr.endsWith('.local') ? 'mDNS name (hidden IP)' : /^\d+\.\d+\.\d+\.\d+$/.test(addr) ? 'IPv4 ADDRESS' :
                 addr.includes(':') ? 'IPv6 ADDRESS' : addr;
    return { protocol: line.split(' ')[2], type: (line.match(/typ (\w+)/) || [])[1], address: kind };
  });
  result.iceCandidates = kinds.map(k => k.protocol + ' ' + k.type + ' ' + k.address).sort();
  result.localIpLeaked = kinds.some(k => k.address.includes('ADDRESS'));
  let battery = null;
  if (navigator.getBattery) { try { const b = await navigator.getBattery(); battery = { level: b.level, charging: b.charging }; } catch (e) {} }
  show('Network', Object.assign({}, result.connection || {}, volatile || {}));
  show('WebRTC', { audioCodecs: audio ? audio.join(', ') : null, videoCodecs: video ? video.join(', ') : null,
                   'local ICE candidates': result.iceCandidates.join(' | ') || '(none)', 'local IP leaked': result.localIpLeaked },
       null, { highlight: r => r.name === 'local IP leaked' && r.value === true });
  show('Battery (changes over time)', battery || { battery: 'API not available' });
  return result;
});
''')

npage('N14', 'injected_dom', 'Browser-injected globals and system styles', 'Objects the browser adds to pages, default fonts, system colors, scrollbar', 'high',
'''
Lists global JavaScript names that exist on this page but not in a clean iframe (objects injected by the browser app), and reads rendering defaults: default font family and size, the CSS system colors (<code>Canvas</code>, <code>LinkText</code>, <code>AccentColor</code>, ...) and the scrollbar width.
''',
'''
On Huawei Browser the injected objects (<code>_hwbrNative</code>, <code>arkMessager</code>, ...) identify the browser in one line, independent of WebGPU. System colors and the default font reveal OS theme and version.
''',
r'''
const SYSTEM_COLORS = ['Canvas', 'CanvasText', 'LinkText', 'VisitedText', 'ActiveText', 'ButtonFace', 'ButtonText', 'ButtonBorder',
  'Field', 'FieldText', 'Highlight', 'HighlightText', 'SelectedItem', 'SelectedItemText', 'Mark', 'MarkText', 'GrayText',
  'AccentColor', 'AccentColorText'];
const OUR_NAMES = /^(MATE60|__manualDone|__manualResult|toText|el|output|note|show|showImage|showBars|showError|stableStringify|sha256|rng|getDevice|readBuffer|readTexture|storageBuffer|compileWGSL|runCompute|catchGpuError|stats|showMate60|compareWithMate60|runTest|SYSTEM_COLORS|OUR_NAMES)$/;

runTest('N14', async function () {
  await new Promise(res => setTimeout(res, 3000));   // the browser injects some objects after load
  const frame = document.createElement('iframe');
  frame.style.display = 'none';
  document.body.appendChild(frame);
  const standard = new Set(Object.getOwnPropertyNames(frame.contentWindow));
  const injected = Object.getOwnPropertyNames(window).filter(n => !standard.has(n) && !OUR_NAMES.test(n) && !/^\d+$/.test(n)).sort();

  const probe = document.createElement('div');
  document.body.appendChild(probe);
  const colors = {};
  for (const c of SYSTEM_COLORS) { probe.style.color = c; colors[c] = getComputedStyle(probe).color; }
  const scroller = document.createElement('div');
  scroller.style.cssText = 'width:100px;height:100px;overflow:scroll;position:absolute;top:-9999px';
  document.body.appendChild(scroller);
  const bodyStyle = getComputedStyle(document.body);
  const result = {
    injectedGlobals: injected,
    defaultFontFamily: getComputedStyle(document.documentElement).fontFamily,
    defaultFontSize: getComputedStyle(document.documentElement).fontSize,
    bodyFontFamily: bodyStyle.fontFamily,
    systemColors: colors,
    scrollbarWidth: scroller.offsetWidth - scroller.clientWidth,
  };
  scroller.remove(); probe.remove();
  show('Globals injected by the browser', injected.length ? injected.map(n => ({ global: n, type: typeof window[n] })) : [{ global: '(none)' }],
       null, { highlight: r => r.global === '_hwbrNative' });
  show('Rendering defaults', { defaultFontFamily: result.defaultFontFamily, defaultFontSize: result.defaultFontSize,
                               scrollbarWidth: result.scrollbarWidth });
  show('CSS system colors', colors);
  return result;
});
''')

npage('N15', 'text_rendering', 'Text and emoji rendering metrics', 'Exact sizes of emoji and text glyphs in the DOM (sub-pixel)', 'med',
'''
Puts 30 emoji and special characters into the page and measures their exact rendered size with <code>getBoundingClientRect()</code> (sub-pixel precision). No canvas is used, so this works even when canvas readback is blocked or randomized.
''',
'''
Glyph sizes depend on the installed emoji font and its version, the text shaping engine and the font fallback order. The result is stable per OS version and differs between vendors.
''',
r'''
const CHARS = ['😀', '😃', '👍🏽', '🧑‍💻', '🏳️‍🌈', '🇫🇮', '🇨🇳', '🫠', '🥹', '🪿', '🩷', '🫨', '❤️', '✅', '☺️', '©', '™', '€', '₹', '∑',
  '∫', '√', '漢', '한', 'あ', 'ﷺ', 'א', 'अ', 'ก', 'Ꭰ'];

runTest('N15', async function () {
  const box = document.createElement('div');
  box.style.cssText = 'position:absolute;top:-9999px;font-size:40px;white-space:nowrap';
  document.body.appendChild(box);
  const sizes = {};
  for (const ch of CHARS) {
    const span = document.createElement('span');
    span.textContent = ch;
    box.appendChild(span);
    const r = span.getBoundingClientRect();
    sizes[ch] = r.width.toFixed(4) + ' x ' + r.height.toFixed(4);
  }
  box.remove();
  show('Rendered size of each character at 40px (width x height)', Object.keys(sizes).map(ch => ({ character: ch, size: sizes[ch] })));
  return { glyphSizes: sizes, glyphHash: await sha256(stableStringify(sizes)) };
});
''')
