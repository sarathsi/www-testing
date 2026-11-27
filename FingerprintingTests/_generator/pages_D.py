from gen_common import page

page('D01', 'validation_errors', 'Validation error messages', 'Wording of 18 WebGPU error messages: do they leak driver details?', 'low',
'''
Makes 18 deliberate mistakes (wrong buffer usage, misaligned copy, too-large texture, bad shader, ...) and shows the exact error message WebGPU reports for each. It also scans the messages for words like Vulkan, GLES, Mali, Maleoon, driver, or hex addresses.
''',
'''
Error messages that mention the backend (Vulkan / OpenGL ES), the driver or hardware would leak information. On the Mate60 no message leaked such words (protected). The wording still reveals the Dawn/Chromium version.
''',
r'''
// Words that would indicate a leak of backend / driver / hardware details
const LEAK = /vulkan|\bvk[A-Z_]|vk_|gles|opengl|egl|mali|maleoon|adreno|powervr|huawei|hisilicon|driver|spir-?v|0x[0-9a-f]{4,}/i;

runTest('D01', async function () {
  const { device } = await getDevice();
  const U = GPUBufferUsage, T = GPUTextureUsage;
  const okModule = device.createShaderModule({ code: `
@group(0) @binding(0) var<storage, read_write> o: array<u32>;
@compute @workgroup_size(1) fn main() { o[0] = 1u; }
@vertex fn vs() -> @builtin(position) vec4f { return vec4f(0.0); }
@fragment fn fs() -> @location(0) vec4f { return vec4f(1.0); }` });

  // Each entry is one deliberate mistake.
  const mistakes = {
    mappedAtCreationUnaligned: () => device.createBuffer({ size: 3, usage: U.MAP_WRITE, mappedAtCreation: true }),
    zeroSizeTexture: () => device.createTexture({ size: [0, 0], format: 'rgba8unorm', usage: T.TEXTURE_BINDING }),
    hugeTexture: () => device.createTexture({ size: [65536, 65536], format: 'rgba8unorm', usage: T.TEXTURE_BINDING }),
    msaaRgba32float: () => device.createTexture({ size: [4, 4], format: 'rgba32float', sampleCount: 4, usage: T.RENDER_ATTACHMENT }),
    bindGroupWrongUsage: () => {
      const p = device.createComputePipeline({ layout: 'auto', compute: { module: okModule, entryPoint: 'main' } });
      const b = device.createBuffer({ size: 16, usage: U.UNIFORM });   // UNIFORM, but the shader wants STORAGE
      device.createBindGroup({ layout: p.getBindGroupLayout(0), entries: [{ binding: 0, resource: { buffer: b } }] });
    },
    writeBufferMisaligned: () => device.queue.writeBuffer(device.createBuffer({ size: 16, usage: U.COPY_DST }), 3, new Uint8Array(4)),
    mapNonMappable: async () => { await device.createBuffer({ size: 16, usage: U.STORAGE }).mapAsync(GPUMapMode.READ); },
    missingEntryPoint: () => device.createComputePipeline({ layout: 'auto', compute: { module: okModule, entryPoint: 'nope' } }),
    renderTargetIntoDepthFormat: () => device.createRenderPipeline({ layout: 'auto', vertex: { module: okModule, entryPoint: 'vs' },
      fragment: { module: okModule, entryPoint: 'fs', targets: [{ format: 'depth32float' }] } }),
    dispatchTooLarge: () => {
      const p = device.createComputePipeline({ layout: 'auto', compute: { module: okModule, entryPoint: 'main' } });
      const b = device.createBuffer({ size: 16, usage: U.STORAGE });
      const enc = device.createCommandEncoder(); const c = enc.beginComputePass();
      c.setPipeline(p);
      c.setBindGroup(0, device.createBindGroup({ layout: p.getBindGroupLayout(0), entries: [{ binding: 0, resource: { buffer: b } }] }));
      c.dispatchWorkgroups(70000); c.end(); device.queue.submit([enc.finish()]);
    },
    bytesPerRowUnaligned: () => {
      const t = device.createTexture({ size: [4, 4], format: 'rgba8unorm', usage: T.COPY_SRC });
      const b = device.createBuffer({ size: 4096, usage: U.COPY_DST });
      const enc = device.createCommandEncoder();
      enc.copyTextureToBuffer({ texture: t }, { buffer: b, bytesPerRow: 16 }, [4, 4]);
      device.queue.submit([enc.finish()]);
    },
    hugeBuffer: () => device.createBuffer({ size: 2 ** 40, usage: U.STORAGE }),
    nearLimitBuffer: () => device.createBuffer({ size: device.limits.maxBufferSize, usage: U.STORAGE }),
    resubmit: () => { const cb = device.createCommandEncoder().finish(); device.queue.submit([cb]); device.queue.submit([cb]); },
    badSampler: () => device.createSampler({ maxAnisotropy: 0 }),
    drawNoPipeline: () => {
      const t = device.createTexture({ size: [4, 4], format: 'rgba8unorm', usage: T.RENDER_ATTACHMENT });
      const enc = device.createCommandEncoder();
      const p = enc.beginRenderPass({ colorAttachments: [{ view: t.createView(), loadOp: 'clear', storeOp: 'store' }] });
      p.draw(3); p.end(); device.queue.submit([enc.finish()]);
    },
    badShader: () => device.createShaderModule({ code: 'fn main( { let x = ; }' }),
    destroyedBufferUse: () => {
      const b = device.createBuffer({ size: 16, usage: U.COPY_DST }); b.destroy();
      device.queue.writeBuffer(b, 0, new Uint8Array(4));
    },
  };

  const messages = {};
  const rows = [];
  let leakCount = 0;
  for (const name of Object.keys(mistakes)) {
    // Error scopes are a stack: out-of-memory, internal, then validation on top.
    device.pushErrorScope('out-of-memory');
    device.pushErrorScope('internal');
    device.pushErrorScope('validation');
    let thrown = null;
    try { await mistakes[name](); } catch (e) { thrown = String(e.message || e); }
    const validation = await device.popErrorScope();
    const internal = await device.popErrorScope();
    const oom = await device.popErrorScope();
    const rec = { validation: validation && validation.message, thrown, internal: internal && internal.message, oom: oom && oom.message };
    messages[name] = rec;
    const text = rec.validation || rec.thrown || rec.internal || rec.oom || '(no error)';
    const leak = Object.values(rec).some(s => s && LEAK.test(s));
    if (leak) leakCount++;
    rows.push({ mistake: name, 'error message (first line)': text.split('\n')[0], 'leaks driver words?': leak ? 'YES' : 'no' });
  }
  show('Error messages', rows, null, { highlight: r => r['leaks driver words?'] === 'YES' });
  device.destroy();
  return { messages, leakCount };
});
''')

page('D02', 'compilation_info', 'Shader compiler messages', 'Wording of WGSL compiler errors (Tint version)', 'low',
'''
Compiles 10 small WGSL programs with deliberate errors and shows the messages from <code>shaderModule.getCompilationInfo()</code>: line, column and text. One of them is a huge array, compiled again as a pipeline to see whether the driver's compiler gives an error.
''',
'''
The message wording, and the list of extensions in the "unknown enable" error, are specific to the Chromium/Tint version. That reveals the browser version even with a fake UA. The extension list also reveals which experimental Chromium extensions are built in.
''',
r'''
const SOURCES = {
  syntax: 'fn f( { }',
  typeMismatch: 'fn f() { let a: u32 = 1.5; }',
  unknownIdent: 'fn f() -> f32 { return qqq; }',
  unknownEnable: 'enable chromium_this_does_not_exist; fn f() {}',
  f16NotEnabled: 'fn f() { let a = 1.0h; }',
  uniformityWarning: `@group(0) @binding(0) var<storage, read> s: array<f32>;
@diagnostic(warning, derivative_uniformity) @fragment fn fs(@builtin(position) p: vec4f) -> @location(0) vec4f {
  var r = 0.0; if (s[u32(p.x)] > 0.0) { r = dpdx(p.x); } return vec4f(r); }`,
  recursion: 'fn a() { a(); }',
  hugeArray: 'var<private> x: array<f32, 100000000>; @compute @workgroup_size(1) fn m() { x[0] = 1.0; }',
  shadowBuiltin: 'fn f() { let sin = 1.0; }',
  ok: '@compute @workgroup_size(1) fn m() {}',
};

runTest('D02', async function () {
  const { device } = await getDevice();
  const result = {};
  const rows = [];
  for (const name of Object.keys(SOURCES)) {
    device.pushErrorScope('validation');
    const module = device.createShaderModule({ code: SOURCES[name] });
    const info = await module.getCompilationInfo();   // list of {type, lineNum, linePos, message}
    const err = await device.popErrorScope();
    result[name] = {
      messages: info.messages.map(m => ({ type: m.type, line: m.lineNum, pos: m.linePos, offset: m.offset, length: m.length, message: m.message })),
      scopeError: err ? err.message.split('\n').slice(0, 4).join(' | ') : null,
    };
    if (!info.messages.length) rows.push({ shader: name, type: '-', where: '-', message: '(no messages)' });
    for (const m of info.messages) rows.push({ shader: name, type: m.type, where: m.lineNum + ':' + m.linePos, message: m.message });
  }
  show('Compiler messages', rows);

  // Same huge array, but as a pipeline
  device.pushErrorScope('validation'); device.pushErrorScope('internal');
  try {
    await device.createComputePipelineAsync({ layout: 'auto', compute: { module: device.createShaderModule({ code: SOURCES.hugeArray }), entryPoint: 'm' } });
    result.hugeArrayPipeline = 'created';
  } catch (e) { result.hugeArrayPipeline = e.name + ': ' + e.message.slice(0, 400); }
  const ie = await device.popErrorScope(), ve = await device.popErrorScope();
  result.hugeArrayScopes = { internal: ie && ie.message.slice(0, 300), validation: ve && ve.message.slice(0, 300) };
  show('Huge array as a pipeline', { result: result.hugeArrayPipeline });
  device.destroy();
  return result;
});
''')

page('D03', 'device_lost', 'Device lost and requestDevice errors', 'Messages when a device is destroyed or requestDevice fails', 'low',
'''
Destroys a device and reads <code>device.lost</code>; reuses an adapter that was already used; and asks for an unknown feature, an unsupported feature, a too-high limit and an unknown limit. Each error message is shown.
''',
'''
On the Mate60 the "adapter consumed" error contains a Dawn <b>source file path and line number</b> (<code>Adapter.cpp:314</code>), which pins down the exact build. The other messages are generic.
''',
r'''
runTest('D03', async function () {
  const result = {};
  // 1. Destroy a device and wait for "lost"
  const adapter = await navigator.gpu.requestAdapter();
  const device = await adapter.requestDevice();
  device.destroy();
  const lost = await device.lost;
  result.destroyed = { reason: lost.reason, message: lost.message };

  // 2. An adapter can only create one device ("consumed")
  try {
    const d2 = await adapter.requestDevice();
    result.secondRequestDevice = await Promise.race([
      d2.lost.then(l => ({ reason: l.reason, message: l.message })),
      new Promise(res => setTimeout(() => res('not-lost-after-2s'), 2000))]);
  } catch (e) { result.secondRequestDevice = e.name + ': ' + e.message; }

  // 3. Invalid requests (each on a fresh adapter)
  async function tryRequest(desc) {
    const a = await navigator.gpu.requestAdapter();
    try { await a.requestDevice(desc(a)); return 'resolved'; } catch (e) { return e.name + ': ' + e.message; }
  }
  result.badFeature = await tryRequest(() => ({ requiredFeatures: ['no-such-feature'] }));
  result.unsupportedFeature = await tryRequest(a => ({ requiredFeatures: ['texture-compression-bc'].filter(x => !a.features.has(x)) }));
  result.limitTooHigh = await tryRequest(() => ({ requiredLimits: { maxBufferSize: 2 ** 52 } }));
  result.unknownLimit = await tryRequest(() => ({ requiredLimits: { maxNoSuchLimit: 1 } }));

  show('Messages', Object.keys(result).map(k => ({ case: k, message: typeof result[k] === 'string' ? result[k] : JSON.stringify(result[k]) })),
       null, { highlight: r => /\.cpp:\d+/.test(r.message) });
  note('Yellow = message contains a source file path (build detail).');
  return result;
});
''')

page('D04', 'cross_api', 'WebGL, User-Agent and device info', 'WebGL UNMASKED_RENDERER (exact GPU), UA, platform, screen, CPU, memory', 'high',
'''
Reads what a page can combine with WebGPU: WebGL's vendor/renderer strings including <code>WEBGL_debug_renderer_info</code> (the "unmasked" real GPU name), WebGL limits and extensions, the User-Agent, User-Agent Client Hints, <code>navigator.platform</code>, CPU core count, memory, screen size, language and time zone.
''',
'''
This is the <b>biggest leak</b>: WebGPU hides the GPU model, but WebGL's <code>UNMASKED_RENDERER</code> gives it away ("Maleoon 910" on the Mate60). The UA also contains both "OpenHarmony 7.1" and "Android 10", <code>navigator.platform</code> says "Linux x86_64" on an arm64 phone, and Client Hints are empty. The rows marked in yellow are those leaks.
''',
r'''
function readWebGL(kind) {
  const canvas = document.createElement('canvas');
  const gl = canvas.getContext(kind);                    // 'webgl' or 'webgl2'
  if (!gl) return null;
  const P = (n) => { try { const v = gl.getParameter(n); return v && v.length !== undefined && typeof v !== 'string' ? Array.from(v) : v; } catch (e) { return 'ERR'; } };
  const dbg = gl.getExtension('WEBGL_debug_renderer_info');   // gives the REAL GPU name
  const out = {
    VENDOR: P(gl.VENDOR), RENDERER: P(gl.RENDERER), VERSION: P(gl.VERSION),
    SHADING_LANGUAGE_VERSION: P(gl.SHADING_LANGUAGE_VERSION),
    UNMASKED_VENDOR: dbg ? P(dbg.UNMASKED_VENDOR_WEBGL) : null,
    UNMASKED_RENDERER: dbg ? P(dbg.UNMASKED_RENDERER_WEBGL) : null,
    extensions: (gl.getSupportedExtensions() || []).sort(),
  };
  const names = ['MAX_TEXTURE_SIZE', 'MAX_CUBE_MAP_TEXTURE_SIZE', 'MAX_RENDERBUFFER_SIZE', 'MAX_VIEWPORT_DIMS',
    'MAX_VERTEX_ATTRIBS', 'MAX_VERTEX_UNIFORM_VECTORS', 'MAX_FRAGMENT_UNIFORM_VECTORS', 'MAX_VARYING_VECTORS',
    'MAX_TEXTURE_IMAGE_UNITS', 'MAX_VERTEX_TEXTURE_IMAGE_UNITS', 'MAX_COMBINED_TEXTURE_IMAGE_UNITS',
    'ALIASED_LINE_WIDTH_RANGE', 'ALIASED_POINT_SIZE_RANGE', 'MAX_SAMPLES', 'MAX_3D_TEXTURE_SIZE',
    'MAX_ARRAY_TEXTURE_LAYERS', 'MAX_DRAW_BUFFERS', 'MAX_UNIFORM_BLOCK_SIZE', 'MAX_COLOR_ATTACHMENTS', 'SAMPLES'];
  out.params = {};
  for (const n of names) if (gl[n] !== undefined) out.params[n] = P(gl[n]);
  const aniso = gl.getExtension('EXT_texture_filter_anisotropic');
  if (aniso) out.params.MAX_TEXTURE_MAX_ANISOTROPY = P(aniso.MAX_TEXTURE_MAX_ANISOTROPY_EXT);
  out.precision = {};
  for (const s of ['VERTEX_SHADER', 'FRAGMENT_SHADER']) for (const t of ['HIGH_FLOAT', 'MEDIUM_FLOAT', 'HIGH_INT']) {
    const f = gl.getShaderPrecisionFormat(gl[s], gl[t]);
    out.precision[s + '.' + t] = f ? [f.rangeMin, f.rangeMax, f.precision] : null;
  }
  out.contextAttributes = gl.getContextAttributes();
  return out;
}

runTest('D04', async function () {
  let uaCH = null;
  if (navigator.userAgentData) {
    try {
      uaCH = await navigator.userAgentData.getHighEntropyValues(['architecture', 'bitness', 'model',
        'platformVersion', 'fullVersionList', 'uaFullVersion', 'formFactors', 'wow64']);
    } catch (e) { uaCH = 'THROWS:' + e.message; }
  }
  const webgl1 = readWebGL('webgl'), webgl2 = readWebGL('webgl2');
  const result = {
    webgl1, webgl2,
    webglHash: await sha256(JSON.stringify([webgl1, webgl2])),
    userAgent: navigator.userAgent, uaCH,
    platform: navigator.platform, vendor: navigator.vendor,
    hardwareConcurrency: navigator.hardwareConcurrency, deviceMemory: navigator.deviceMemory,
    maxTouchPoints: navigator.maxTouchPoints, languages: navigator.languages,
    timezone: Intl.DateTimeFormat().resolvedOptions().timeZone,
    screen: { w: screen.width, h: screen.height, aw: screen.availWidth, ah: screen.availHeight,
              colorDepth: screen.colorDepth, pixelDepth: screen.pixelDepth, dpr: devicePixelRatio },
    pdfViewerEnabled: navigator.pdfViewerEnabled,
  };
  const g = webgl2 || webgl1 || {};
  show('WebGL identity', { 'VENDOR (masked)': g.VENDOR, 'RENDERER (masked)': g.RENDERER, VERSION: g.VERSION,
    'UNMASKED_VENDOR (real)': g.UNMASKED_VENDOR, 'UNMASKED_RENDERER (real GPU model)': g.UNMASKED_RENDERER,
    'WebGL1 extensions': webgl1 ? webgl1.extensions.length : 0, 'WebGL2 extensions': webgl2 ? webgl2.extensions.length : 0 },
    null, { highlight: r => r.name.startsWith('UNMASKED') && r.value });
  show('Browser and device', { userAgent: result.userAgent, 'navigator.platform': result.platform, vendor: result.vendor,
    'UA Client Hints': uaCH, hardwareConcurrency: result.hardwareConcurrency, deviceMemory: result.deviceMemory,
    maxTouchPoints: result.maxTouchPoints, languages: result.languages, timezone: result.timezone, screen: result.screen },
    null, { highlight: r => ['userAgent', 'navigator.platform', 'UA Client Hints'].includes(r.name) });
  show('WebGL parameters', (webgl2 || webgl1 || { params: {} }).params);
  return result;
});
''')

page('D05', 'injected_globals', 'Objects the browser adds to every page', 'Huawei Browser / ArkWeb globals visible to web pages (_hwbrNative, ...)', 'high',
'''
Compares the page's <code>window</code> with a fresh empty iframe: any global name that exists on this page but not in the empty iframe was added by the browser itself (or by this page). For each such object the test lists its methods. It <b>never calls</b> them.
''',
'''
On Huawei Browser these objects (<code>_hwbrNative</code>, <code>arkMessager</code>, <code>ArkWebPageSceneReady</code>, ...) let any page recognise the browser in one line, even with a fake User-Agent. <code>_hwbrNative.invoke / invokeSync</code> is a bridge into native browser code that any web page can reach, so it deserves a security review. On desktop Chrome this list should be empty.
''',
r'''
runTest('D05', async function () {
  // The browser injects some objects a moment AFTER the page loads, so wait first.
  note('Waiting 3 seconds so the browser can finish injecting its scripts...');
  await new Promise(res => setTimeout(res, 3000));
  // A fresh iframe has only the standard globals
  const frame = document.createElement('iframe');
  frame.style.display = 'none';
  document.body.appendChild(frame);
  const standard = new Set(Object.getOwnPropertyNames(frame.contentWindow));
  // Names created by these manual-test scripts themselves (helpers.js, mate60_results.js) are ignored
  const ours = new Set(['MATE60', '__manualDone', '__manualResult']);
  const extra = Object.getOwnPropertyNames(window)
      .filter(n => !standard.has(n) && !ours.has(n) && !/^\d+$/.test(n) && typeof window[n] !== 'undefined' &&
                   !(typeof window[n] === 'function' && /^(toText|el|output|note|show|showImage|showBars|showError|stableStringify|sha256|rng|getDevice|readBuffer|readTexture|storageBuffer|compileWGSL|runCompute|catchGpuError|stats|showMate60|compareWithMate60|runTest)$/.test(n)))
      .sort();

  const rows = [];
  for (const name of extra) {
    const v = window[name];
    const members = [];
    if (v && (typeof v === 'object' || typeof v === 'function')) {
      let p = v, depth = 0;
      while (p && p !== Object.prototype && p !== Function.prototype && depth < 3) {
        for (const k of Object.getOwnPropertyNames(p)) if (k !== 'constructor' && !members.includes(k)) members.push(k);
        p = Object.getPrototypeOf(p); depth++;
      }
    }
    rows.push({ global: name, type: typeof v, 'members (NOT called)': members.join(', ') || '(none)' });
  }
  if (rows.length) show('Globals added by the browser', rows, null, { highlight: r => r.global === '_hwbrNative' });
  else note('No extra globals found: this browser does not inject page-visible objects.', 'ok');

  // Are they also present inside a same-origin iframe with real content (srcdoc)?
  const docFrame = document.createElement('iframe');
  docFrame.style.display = 'none';
  docFrame.srcdoc = '<p>hello</p>';
  document.body.appendChild(docFrame);
  await new Promise(res => setTimeout(res, 1500));     // give the browser time to inject
  const inFrame = {};
  for (const name of ['_hwbrNative', 'arkMessager', 'sniffAllResources']) inFrame[name] = typeof docFrame.contentWindow[name];
  show('Same names inside a same-origin srcdoc iframe', inFrame);
  return { extraGlobals: extra.filter(n => n !== '0') };
});
''')
