import os
from gen_common import page, OUT
NOUT = os.path.join(OUT, 'baseline')
os.makedirs(NOUT, exist_ok=True)
NPAGES = []

def npage(id, slug, title, short, risk, what, leak, script, extra=''):
    page(id, slug, title, short, risk, what, leak, script, extra=extra, lib='../lib/', refs='mate60_baseline.js',
         refTitle='Result on Mate60 (baseline reference run)', out=NOUT)
    NPAGES.append((id, '%s_%s.html' % (id, slug), title, short, risk))

npage('N01', 'navigator', 'Navigator and User-Agent', 'UA string, Client Hints, platform, CPU cores, memory, languages, plugins', 'high',
'''
Reads the classic <code>navigator</code> properties every tracker collects: User-Agent, User-Agent Client Hints, <code>platform</code>, vendor, CPU core count, memory class, touch points, languages, Do-Not-Track, PDF viewer and plugin list.
''',
'''
The User-Agent alone reveals browser, engine and OS version; Client Hints can add the exact phone model and OS version. On the Mate60 the UA contains "OpenHarmony 7.1", "Android 10", "ArkWeb/7.1.0.99" and "HuaweiBrowser/6.1.3.350", and <code>platform</code> says "Linux x86_64" on an arm64 phone. No WebGPU needed.
''',
r'''
runTest('N01', async function () {
  const n = navigator;
  const result = {
    userAgent: n.userAgent, appVersion: n.appVersion, platform: n.platform, vendor: n.vendor,
    product: n.product, productSub: n.productSub,
    language: n.language, languages: Array.from(n.languages || []),
    hardwareConcurrency: n.hardwareConcurrency, deviceMemory: n.deviceMemory === undefined ? null : n.deviceMemory,
    maxTouchPoints: n.maxTouchPoints, cookieEnabled: n.cookieEnabled, doNotTrack: n.doNotTrack,
    globalPrivacyControl: n.globalPrivacyControl === undefined ? null : n.globalPrivacyControl,
    pdfViewerEnabled: n.pdfViewerEnabled === undefined ? null : n.pdfViewerEnabled,
    webdriver: n.webdriver,
    plugins: Array.from(n.plugins || [], p => p.name),
    mimeTypes: Array.from(n.mimeTypes || [], m => m.type),
  };
  // User-Agent Client Hints: low-entropy part is free, high-entropy part needs one async call
  if (n.userAgentData) {
    result.uaCHLow = { brands: n.userAgentData.brands.map(b => b.brand + ' ' + b.version),
                       mobile: n.userAgentData.mobile, platform: n.userAgentData.platform };
    try {
      result.uaCHHigh = await n.userAgentData.getHighEntropyValues(['architecture', 'bitness', 'model',
        'platformVersion', 'fullVersionList', 'formFactors', 'wow64']);
    } catch (e) { result.uaCHHigh = 'THROWS: ' + e.message; }
  } else {
    result.uaCHLow = 'not supported';
  }
  show('navigator', result, null, { highlight: r => ['userAgent', 'platform', 'uaCHHigh'].includes(r.name) });
  return result;
});
''')

npage('N02', 'screen_media', 'Screen and display settings', 'Screen size, pixel ratio, color depth, and 20 CSS media-query settings', 'med',
'''
Reads the screen size, available size, pixel ratio, color depth and orientation, and evaluates CSS media queries for user and display settings: dark mode, reduced motion, contrast, color gamut, HDR, pointer type, hover, and so on.
''',
'''
Screen size + pixel ratio narrow the device down to a few phone models. Accessibility settings (dark mode, reduced motion, larger text) add per-user bits. All of this is available to every page without WebGPU.
''',
r'''
// For each media feature, the list of values to try; the one that matches is the answer.
const MEDIA = {
  'prefers-color-scheme': ['light', 'dark'], 'prefers-reduced-motion': ['no-preference', 'reduce'],
  'prefers-contrast': ['no-preference', 'more', 'less', 'custom'], 'prefers-reduced-transparency': ['no-preference', 'reduce'],
  'prefers-reduced-data': ['no-preference', 'reduce'], 'forced-colors': ['none', 'active'], 'inverted-colors': ['none', 'inverted'],
  'color-gamut': ['srgb', 'p3', 'rec2020'], 'dynamic-range': ['standard', 'high'], 'video-dynamic-range': ['standard', 'high'],
  'pointer': ['none', 'coarse', 'fine'], 'any-pointer': ['none', 'coarse', 'fine'], 'hover': ['none', 'hover'],
  'any-hover': ['none', 'hover'], 'display-mode': ['browser', 'standalone', 'fullscreen', 'minimal-ui'],
  'update': ['none', 'slow', 'fast'], 'scripting': ['none', 'initial-only', 'enabled'], 'orientation': ['portrait', 'landscape'],
};

runTest('N02', async function () {
  const media = {};
  for (const feature of Object.keys(MEDIA)) {
    const hit = MEDIA[feature].filter(v => matchMedia('(' + feature + ': ' + v + ')').matches);
    media[feature] = hit.length ? hit.join(',') : '(none matched)';
  }
  let colorBits = 0;
  for (let b = 0; b <= 16; b++) if (matchMedia('(color: ' + b + ')').matches) colorBits = b;
  media.colorBitsPerComponent = colorBits;
  const result = {
    screen: { width: screen.width, height: screen.height, availWidth: screen.availWidth, availHeight: screen.availHeight,
              colorDepth: screen.colorDepth, pixelDepth: screen.pixelDepth },
    devicePixelRatio: devicePixelRatio,
    orientation: screen.orientation ? screen.orientation.type + ' ' + screen.orientation.angle : null,
    viewport: innerWidth + 'x' + innerHeight,
    media,
  };
  show('Screen', Object.assign({}, result.screen, { devicePixelRatio: result.devicePixelRatio, orientation: result.orientation,
                                                    viewport: result.viewport }));
  show('CSS media queries (user / display settings)', media);
  return result;
});
''')

npage('N03', 'canvas2d', 'Canvas 2D fingerprint', 'Draw text, emoji and shapes; hash the pixels (the classic canvas fingerprint)', 'high',
'''
Draws text (with emoji and different fonts) and overlapping colored shapes into 2D canvases, then hashes the pixels via <code>toDataURL()</code> and <code>getImageData()</code>. This is exactly what FingerprintJS and similar libraries do. It also draws the same image twice to check if the browser adds random noise (an anti-fingerprinting defence).
''',
'''
Font rasterization, anti-aliasing, emoji font and the 2D rendering backend (Skia + GPU) differ between devices and OS versions, so the hash is stable per device type. If the two drawings give different hashes, the browser randomizes canvas output (a protection); on ArkWeb they are identical.
''',
r'''
function drawText(c) {
  c.width = 240; c.height = 60;
  const g = c.getContext('2d');
  g.textBaseline = 'alphabetic';
  g.fillStyle = '#f60'; g.fillRect(100, 1, 62, 20);
  g.fillStyle = '#069'; g.font = '11pt "Times New Roman"';
  g.fillText('Cwm fjordbank gly ' + String.fromCharCode(55357, 56835), 2, 15);
  g.fillStyle = 'rgba(102, 204, 0, 0.2)'; g.font = '18pt Arial';
  g.fillText('Cwm fjordbank gly 😃 中文 Åé', 4, 45);
  return g;
}
function drawGeometry(c) {
  c.width = 122; c.height = 110;
  const g = c.getContext('2d');
  g.globalCompositeOperation = 'multiply';
  for (const [color, x, y] of [['#f2f', 40, 40], ['#2ff', 80, 40], ['#ff2', 60, 80]]) {
    g.fillStyle = color; g.beginPath(); g.arc(x, y, 40, 0, Math.PI * 2, true); g.closePath(); g.fill();
  }
  g.fillStyle = '#f9c';
  g.arc(60, 60, 60, 0, Math.PI * 2, true); g.arc(60, 60, 20, 0, Math.PI * 2, true);
  g.fill('evenodd');
  return g;
}

runTest('N03', async function () {
  const textCanvas = document.createElement('canvas');
  const geoCanvas = document.createElement('canvas');
  const gt = drawText(textCanvas), gg = drawGeometry(geoCanvas);
  note('The two images that get hashed:');
  output().appendChild(textCanvas); output().appendChild(geoCanvas);

  // Same drawing again in new canvases: equal hashes = no random noise
  const t2 = document.createElement('canvas'); drawText(t2);
  const g2 = document.createElement('canvas'); drawGeometry(g2);

  const winding = (() => { const c = document.createElement('canvas').getContext('2d');
    c.rect(0, 0, 10, 10); c.rect(2, 2, 6, 6); return !c.isPointInPath(5, 5, 'evenodd'); })();
  const result = {
    textDataURL: await sha256(textCanvas.toDataURL()),
    textPixels: await sha256(gt.getImageData(0, 0, 240, 60).data),
    geometryDataURL: await sha256(geoCanvas.toDataURL()),
    geometryPixels: await sha256(gg.getImageData(0, 0, 122, 110).data),
    evenOddWinding: winding,
    noiseDetected: textCanvas.toDataURL() !== t2.toDataURL() || geoCanvas.toDataURL() !== g2.toDataURL(),
    textMetrics: (() => { const m = gt.measureText('Cwm fjordbank gly 😃');
      return [m.width, m.actualBoundingBoxAscent, m.actualBoundingBoxDescent].map(v => +v.toFixed(4)); })(),
  };
  show('Canvas 2D hashes', result, null, { highlight: r => r.name === 'noiseDetected' && r.value });
  return result;
});
''')

npage('N04', 'webgl_params', 'WebGL renderer and parameters', 'UNMASKED_RENDERER (exact GPU), WebGL limits, extensions, precision', 'high',
'''
Reads WebGL 1 and WebGL 2 information: the masked and <b>unmasked</b> vendor/renderer strings (<code>WEBGL_debug_renderer_info</code>), ~20 limits, the extension list, shader precision formats and context attributes.
''',
'''
WebGL has shipped for 10+ years and is already enabled in ArkWeb. <code>UNMASKED_RENDERER_WEBGL</code> gives the <b>exact GPU model</b> ("Maleoon 910") — more than WebGPU's <code>adapter.info</code>, which only says "huawei / maleoon". The limits and extension list add a GPU/driver signature.
''',
r'''
function readWebGL(kind) {
  const gl = document.createElement('canvas').getContext(kind);   // 'webgl' or 'webgl2'
  if (!gl) return null;
  const P = (n) => { try { const v = gl.getParameter(n); return v && v.length !== undefined && typeof v !== 'string' ? Array.from(v) : v; } catch (e) { return 'ERR'; } };
  const dbg = gl.getExtension('WEBGL_debug_renderer_info');
  const out = {
    VENDOR: P(gl.VENDOR), RENDERER: P(gl.RENDERER), VERSION: P(gl.VERSION), SHADING_LANGUAGE_VERSION: P(gl.SHADING_LANGUAGE_VERSION),
    UNMASKED_VENDOR: dbg ? P(dbg.UNMASKED_VENDOR_WEBGL) : null, UNMASKED_RENDERER: dbg ? P(dbg.UNMASKED_RENDERER_WEBGL) : null,
    extensions: (gl.getSupportedExtensions() || []).sort(), params: {}, precision: {},
  };
  for (const n of ['MAX_TEXTURE_SIZE', 'MAX_CUBE_MAP_TEXTURE_SIZE', 'MAX_RENDERBUFFER_SIZE', 'MAX_VIEWPORT_DIMS',
    'MAX_VERTEX_ATTRIBS', 'MAX_VERTEX_UNIFORM_VECTORS', 'MAX_FRAGMENT_UNIFORM_VECTORS', 'MAX_VARYING_VECTORS',
    'MAX_TEXTURE_IMAGE_UNITS', 'MAX_VERTEX_TEXTURE_IMAGE_UNITS', 'MAX_COMBINED_TEXTURE_IMAGE_UNITS',
    'ALIASED_LINE_WIDTH_RANGE', 'ALIASED_POINT_SIZE_RANGE', 'MAX_SAMPLES', 'MAX_3D_TEXTURE_SIZE', 'MAX_ARRAY_TEXTURE_LAYERS',
    'MAX_DRAW_BUFFERS', 'MAX_UNIFORM_BLOCK_SIZE', 'MAX_COLOR_ATTACHMENTS', 'MAX_VERTEX_UNIFORM_COMPONENTS',
    'MAX_FRAGMENT_UNIFORM_COMPONENTS', 'MAX_ELEMENT_INDEX', 'MAX_SERVER_WAIT_TIMEOUT'])
    if (gl[n] !== undefined) out.params[n] = P(gl[n]);
  const aniso = gl.getExtension('EXT_texture_filter_anisotropic');
  if (aniso) out.params.MAX_TEXTURE_MAX_ANISOTROPY = P(aniso.MAX_TEXTURE_MAX_ANISOTROPY_EXT);
  for (const s of ['VERTEX_SHADER', 'FRAGMENT_SHADER']) for (const t of ['HIGH_FLOAT', 'MEDIUM_FLOAT', 'LOW_FLOAT', 'HIGH_INT']) {
    const f = gl.getShaderPrecisionFormat(gl[s], gl[t]);
    out.precision[s + '.' + t] = f ? [f.rangeMin, f.rangeMax, f.precision] : null;
  }
  out.contextAttributes = gl.getContextAttributes();
  return out;
}

runTest('N04', async function () {
  const webgl1 = readWebGL('webgl'), webgl2 = readWebGL('webgl2');
  const g = webgl2 || webgl1 || {};
  const result = {
    unmaskedVendor: g.UNMASKED_VENDOR, unmaskedRenderer: g.UNMASKED_RENDERER,
    webgl1Hash: await sha256(stableStringify(webgl1)), webgl2Hash: await sha256(stableStringify(webgl2)),
    webgl1ExtensionCount: webgl1 ? webgl1.extensions.length : 0, webgl2ExtensionCount: webgl2 ? webgl2.extensions.length : 0,
    webgl1, webgl2,
  };
  show('WebGL identity', { 'VENDOR / RENDERER (masked)': g.VENDOR + ' / ' + g.RENDERER, VERSION: g.VERSION,
    'UNMASKED_VENDOR (real)': g.UNMASKED_VENDOR, 'UNMASKED_RENDERER (real GPU model)': g.UNMASKED_RENDERER,
    'WebGL1 / WebGL2 extensions': result.webgl1ExtensionCount + ' / ' + result.webgl2ExtensionCount,
    'WebGL1 hash': result.webgl1Hash, 'WebGL2 hash': result.webgl2Hash }, null, { highlight: r => r.name.startsWith('UNMASKED') });
  show('WebGL2 parameters', (webgl2 || webgl1 || { params: {} }).params);
  return result;
});
''')

npage('N05', 'webgl_render', 'WebGL rendering and math signature', 'Render with WebGL, read the pixels back and hash them (no WebGPU)', 'med',
'''
The WebGL equivalent of the WebGPU readback tests (B01/B05): (1) draws anti-aliased triangles with a precision-sensitive "noise" fragment shader and reads the pixels with <code>readPixels</code>; (2) with WebGL 2 + float render targets, computes <code>sin</code>, <code>exp</code>, <code>pow</code>, <code>atan</code> ... per pixel into a 32-bit float texture and reads the exact float values.
''',
'''
This shows that a <b>GPU math and rendering signature is already available through WebGL</b>, before WebGPU. The float results expose the same driver-specific math precision that WebGPU's B05 measures.
''',
r'''
function compile(gl, type, src) {
  const s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s);
  if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error('GLSL: ' + gl.getShaderInfoLog(s));
  return s;
}
function program(gl, vs, fs) {
  const p = gl.createProgram();
  gl.attachShader(p, compile(gl, gl.VERTEX_SHADER, vs)); gl.attachShader(p, compile(gl, gl.FRAGMENT_SHADER, fs));
  gl.linkProgram(p);
  if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error('link: ' + gl.getProgramInfoLog(p));
  return p;
}

runTest('N05', async function () {
  const result = {};
  // --- 1. WebGL1, anti-aliased triangles + noise shader -> RGBA8 pixels ---
  const c1 = document.createElement('canvas'); c1.width = c1.height = 64;
  const gl = c1.getContext('webgl', { antialias: true, preserveDrawingBuffer: true });
  const p1 = program(gl,
    'attribute vec2 p; varying vec2 v; void main(){ v = p; gl_Position = vec4(p, 0.0, 1.0); }',
    'precision highp float; varying vec2 v; void main(){ float n = fract(sin(dot(gl_FragCoord.xy, vec2(12.9898, 78.233))) * 43758.5453);' +
    ' gl_FragColor = vec4(n, fract(v.x * 7.77 + v.y * 3.33), exp(v.y) * 0.3, 1.0); }');
  const tri = new Float32Array([-0.9, -0.83, 0.87, -0.31, -0.17, 0.95, 0.3, 0.9, 0.95, -0.95, -0.95, 0.2]);
  const b = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, b); gl.bufferData(gl.ARRAY_BUFFER, tri, gl.STATIC_DRAW);
  gl.useProgram(p1);
  const loc = gl.getAttribLocation(p1, 'p'); gl.enableVertexAttribArray(loc); gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
  gl.clearColor(0, 0, 0, 1); gl.clear(gl.COLOR_BUFFER_BIT); gl.drawArrays(gl.TRIANGLES, 0, 6);
  const px = new Uint8Array(64 * 64 * 4); gl.readPixels(0, 0, 64, 64, gl.RGBA, gl.UNSIGNED_BYTE, px);
  result.webgl1RenderPixels = await sha256(px);
  result.webgl1RenderDataURL = await sha256(c1.toDataURL());
  showImage('WebGL1 render (what gets hashed)   hash = ' + result.webgl1RenderPixels, px, 64, 64, 4);

  // --- 2. WebGL2 float math: 64x4 pixels, each pixel computes 4 functions of a fixed input ---
  const c2 = document.createElement('canvas');
  const gl2 = c2.getContext('webgl2');
  if (!gl2 || !gl2.getExtension('EXT_color_buffer_float')) {
    result.webgl2FloatMath = 'not supported';
  } else {
    const p2 = program(gl2,
      '#version 300 es\nin vec2 p; void main(){ gl_Position = vec4(p, 0.0, 1.0); }',
      '#version 300 es\nprecision highp float; out vec4 o;\n' +
      'void main(){ float x = (gl_FragCoord.x - 32.0) * 0.3137 + gl_FragCoord.y * 0.071; float row = floor(gl_FragCoord.y);\n' +
      ' if (row < 1.0) o = vec4(sin(x), cos(x), tan(x * 0.1), atan(x, 0.7));\n' +
      ' else if (row < 2.0) o = vec4(exp(x * 0.5), exp2(x), log(abs(x) + 0.001), log2(abs(x) + 0.001));\n' +
      ' else if (row < 3.0) o = vec4(pow(abs(x) + 0.01, 2.2), sqrt(abs(x)), inversesqrt(abs(x) + 0.001), x / 3.0);\n' +
      ' else o = vec4(sin(x * 1000.0), cos(x * 3000.0), asin(clamp(x * 0.05, -1.0, 1.0)), tanh(x * 0.2)); }');
    const tex = gl2.createTexture(); gl2.bindTexture(gl2.TEXTURE_2D, tex);
    gl2.texStorage2D(gl2.TEXTURE_2D, 1, gl2.RGBA32F, 64, 4);
    const fb = gl2.createFramebuffer(); gl2.bindFramebuffer(gl2.FRAMEBUFFER, fb);
    gl2.framebufferTexture2D(gl2.FRAMEBUFFER, gl2.COLOR_ATTACHMENT0, gl2.TEXTURE_2D, tex, 0);
    gl2.viewport(0, 0, 64, 4);
    const b2 = gl2.createBuffer(); gl2.bindBuffer(gl2.ARRAY_BUFFER, b2);
    gl2.bufferData(gl2.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl2.STATIC_DRAW);
    gl2.useProgram(p2);
    const l2 = gl2.getAttribLocation(p2, 'p'); gl2.enableVertexAttribArray(l2); gl2.vertexAttribPointer(l2, 2, gl2.FLOAT, false, 0, 0);
    gl2.drawArrays(gl2.TRIANGLES, 0, 3);
    const f = new Float32Array(64 * 4 * 4); gl2.readPixels(0, 0, 64, 4, gl2.RGBA, gl2.FLOAT, f);
    result.webgl2FloatMath = await sha256(f);
    show('WebGL2 float results (row 0, first 3 pixels: sin, cos, tan, atan)', [0, 1, 2].map(i => ({
      pixel: i, sin: f[i * 4], cos: f[i * 4 + 1], tan: f[i * 4 + 2], atan: f[i * 4 + 3] })));
  }
  show('Hashes', result);
  return result;
});
''')
