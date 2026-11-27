from gen_common import page

page('B05', 'math_f32', 'GPU math precision (f32)', 'sin, cos, exp, pow ... on the GPU vs exact values: error in ULP', 'med',
'''
Runs 28 math functions (<code>sin</code>, <code>cos</code>, <code>atan2</code>, <code>exp</code>, <code>pow</code>, <code>sqrt</code>, ...) in a compute shader on 128 fixed inputs each, and compares every GPU result with the exact value computed in JavaScript (double precision). The error is shown in <b>ULP</b>: 1 ULP = the smallest possible step of a 32-bit float.
''',
'''
WGSL allows approximate math, and each GPU/driver uses different approximations. The exact result bits, and the error pattern, differ between GPU families, so they form a strong <b>signature</b> that is identical every time on the same device. On the Mate60, <code>atan</code> is off by up to about 2700 ULP and large-argument <code>cos</code> by about 4 million ULP.
''',
r'''
const N = 128;   // inputs per function
// name, WGSL expression, exact JS reference, x range, y range
const FUNCS = [
  ['sin', 'sin(x)', Math.sin, [-10, 10]], ['cos', 'cos(x)', Math.cos, [-10, 10]],
  ['tan', 'tan(x)', Math.tan, [-1.5, 1.5]], ['asin', 'asin(x)', Math.asin, [-1, 1]],
  ['acos', 'acos(x)', Math.acos, [-1, 1]], ['atan', 'atan(x)', Math.atan, [-10, 10]],
  ['atan2', 'atan2(y, x)', (x, y) => Math.atan2(y, x), [-10, 10], [-10, 10]],
  ['sinh', 'sinh(x)', Math.sinh, [-5, 5]], ['cosh', 'cosh(x)', Math.cosh, [-5, 5]],
  ['tanh', 'tanh(x)', Math.tanh, [-5, 5]], ['asinh', 'asinh(x)', Math.asinh, [-10, 10]],
  ['acosh', 'acosh(x)', Math.acosh, [1, 10]], ['atanh', 'atanh(x)', Math.atanh, [-0.99, 0.99]],
  ['exp', 'exp(x)', Math.exp, [-20, 20]], ['exp2', 'exp2(x)', (x) => 2 ** x, [-20, 20]],
  ['log', 'log(x)', Math.log, [1e-3, 100]], ['log2', 'log2(x)', Math.log2, [1e-3, 100]],
  ['pow', 'pow(x, y)', (x, y) => x ** y, [1e-2, 10], [-3, 3]],
  ['sqrt', 'sqrt(x)', Math.sqrt, [0, 100]], ['inverseSqrt', 'inverseSqrt(x)', (x) => 1 / Math.sqrt(x), [1e-3, 100]],
  ['div', 'x / y', (x, y) => x / y, [-100, 100], [0.1, 7]],
  ['length2', 'length(vec2f(x, y))', (x, y) => Math.hypot(x, y), [-10, 10], [-10, 10]],
  ['normalize3', 'normalize(vec3f(x, y, 1.0)).x', (x, y) => x / Math.hypot(x, y, 1), [-10, 10], [-10, 10]],
  ['smoothstep', 'smoothstep(0.0, 1.0, x)', (x) => { const t = Math.min(1, Math.max(0, x)); return t * t * (3 - 2 * t); }, [-0.5, 1.5]],
  ['sinLarge', 'sin(x)', Math.sin, [-1e4, 1e4]], ['cosLarge', 'cos(x)', Math.cos, [-1e5, 1e5]],
  ['expMul', 'exp(x) * y', (x, y) => Math.exp(x) * y, [-5, 5], [-3, 3]],
  ['degrees', 'degrees(x)', (x) => x * 180 / Math.PI, [-10, 10]],
];

// Distance between two floats in "units in the last place" (via their bit patterns).
function ulpDistance(aBits, bBits) {
  const order = (u) => (u & 0x80000000) ? (0x80000000 - (u & 0x7fffffff)) : (u + 0x80000000);
  return Math.abs(order(aBits >>> 0) - order(bBits >>> 0));
}
const f32Bits = (x) => new Uint32Array(new Float32Array([x]).buffer)[0];
const bitsToF32 = (u) => new Float32Array(new Uint32Array([u]).buffer)[0];

runTest('B05', async function () {
  const { device } = await getDevice();
  // 1. Inputs: fixed pseudo-random numbers in each function's range
  const random = rng(42);
  const X = new Float32Array(FUNCS.length * N), Y = new Float32Array(FUNCS.length * N);
  FUNCS.forEach(([, , , xr, yr], f) => {
    for (let i = 0; i < N; i++) {
      X[f * N + i] = xr[0] + (xr[1] - xr[0]) * random();
      Y[f * N + i] = yr ? yr[0] + (yr[1] - yr[0]) * random() : 0;
    }
  });
  // 2. One compute shader with a switch: row g.y = function number, column g.x = input number
  const cases = FUNCS.map(([, expr], f) => `case ${f}u: { r = ${expr}; }`).join('\n    ');
  const code = `
@group(0) @binding(0) var<storage, read> X: array<f32>;
@group(0) @binding(1) var<storage, read> Y: array<f32>;
@group(0) @binding(2) var<storage, read_write> O: array<u32>;
@compute @workgroup_size(64) fn main(@builtin(global_invocation_id) g: vec3u) {
  let idx = g.y * ${N}u + g.x;
  let x = X[idx]; let y = Y[idx];
  var r: f32 = 0.0;
  switch g.y {
    ${cases}
    default: {}
  }
  O[idx] = bitcast<u32>(r);   // store the raw bits so nothing is lost
}`;
  const out = storageBuffer(device, X.byteLength);
  await runCompute(device, code, [storageBuffer(device, X), storageBuffer(device, Y), out], [N / 64, FUNCS.length]);
  const O = new Uint32Array(await readBuffer(device, out, X.byteLength));

  // 3. Compare with JavaScript
  const result = { functions: {}, maxUlp: {} };
  const rows = [];
  for (let f = 0; f < FUNCS.length; f++) {
    const [name, expr, exact] = FUNCS[f];
    const bits = O.slice(f * N, f * N + N);
    result.functions[name] = await sha256(bits);
    let maxU = 0, sumU = 0;
    for (let i = 0; i < N; i++) {
      const u = ulpDistance(bits[i], f32Bits(exact(X[f * N + i], Y[f * N + i])));
      maxU = Math.max(maxU, u); sumU += u;
    }
    result.maxUlp[name] = maxU;
    rows.push({ function: expr, 'input x': X[f * N], 'GPU result': bitsToF32(bits[0]),
                'exact (JS)': exact(X[f * N], Y[f * N]), 'max ULP error': maxU,
                'mean ULP': +(sumU / N).toFixed(2), hash: result.functions[name] });
  }
  result.allHash = await sha256(O);
  show('GPU vs exact (first input shown; errors over all ' + N + ' inputs)', rows, null, { highlight: r => r['max ULP error'] > 100 });
  note('Yellow = error above 100 ULP. All hashes together: ' + result.allHash);
  device.destroy();
  return result;
});
''')

page('B06', 'math_f16', 'GPU math precision (f16)', 'Same as B05 for half-precision floats (needs shader-f16)', 'low',
'''
Same idea as B05, but with 16-bit (half precision) floats, which needs the optional <code>shader-f16</code> feature. On GPUs without it the test just reports "not supported".
''',
'''
Whether <code>shader-f16</code> exists is itself a fingerprint bit; on the Mate60 it does not. Where it exists, f16 rounding differs strongly between GPUs.
''',
r'''
const N = 128;
const FUNCS = [
  ['sin', 'sin(x)', [-6, 6]], ['cos', 'cos(x)', [-6, 6]], ['exp', 'exp(x)', [-8, 8]], ['exp2', 'exp2(x)', [-12, 12]],
  ['log', 'log(x)', [0.01, 100]], ['log2', 'log2(x)', [0.01, 100]], ['pow', 'pow(x, y)', [0.1, 4], [-2, 2]],
  ['sqrt', 'sqrt(x)', [0, 100]], ['inverseSqrt', 'inverseSqrt(x)', [0.01, 100]], ['tanh', 'tanh(x)', [-4, 4]],
  ['atan2', 'atan2(y, x)', [-10, 10], [-10, 10]], ['div', 'x / y', [-100, 100], [0.1, 7]],
  ['mulAdd', 'x * y + x', [-10, 10], [-10, 10]], ['sum100', 'acc', [-1, 1], [-1, 1]],
];

runTest('B06', async function () {
  const { device, features } = await getDevice(['shader-f16']);
  if (!features.includes('shader-f16')) {
    note('shader-f16 is NOT supported on this GPU/browser. That fact is the result.');
    device.destroy();
    return { supported: false };
  }
  const random = rng(7);
  const X = new Float32Array(FUNCS.length * N), Y = new Float32Array(FUNCS.length * N);
  FUNCS.forEach(([, , xr, yr], f) => {
    for (let i = 0; i < N; i++) {
      X[f * N + i] = xr[0] + (xr[1] - xr[0]) * random();
      Y[f * N + i] = yr ? yr[0] + (yr[1] - yr[0]) * random() : 0;
    }
  });
  const cases = FUNCS.map(([name, expr], f) => name === 'sum100'
    ? `case ${f}u: { var acc = x; for (var k = 0; k < 100; k++) { acc = acc * h(0.97) + y; } r = acc; }`
    : `case ${f}u: { r = ${expr}; }`).join('\n    ');
  const code = `
enable f16;
alias h = f16;
@group(0) @binding(0) var<storage, read> X: array<f32>;
@group(0) @binding(1) var<storage, read> Y: array<f32>;
@group(0) @binding(2) var<storage, read_write> O: array<f32>;
@compute @workgroup_size(64) fn main(@builtin(global_invocation_id) g: vec3u) {
  let idx = g.y * ${N}u + g.x;
  let x = f16(X[idx]); let y = f16(Y[idx]);
  var r: f16 = 0.0h;
  switch g.y {
    ${cases}
    default: {}
  }
  O[idx] = f32(r);
}`;
  const out = storageBuffer(device, X.byteLength);
  await runCompute(device, code, [storageBuffer(device, X), storageBuffer(device, Y), out], [N / 64, FUNCS.length]);
  const O = new Float32Array(await readBuffer(device, out, X.byteLength));
  const result = { supported: true, functions: {} };
  const rows = [];
  for (let f = 0; f < FUNCS.length; f++) {
    result.functions[FUNCS[f][0]] = await sha256(O.slice(f * N, f * N + N));
    rows.push({ function: FUNCS[f][1], 'first result': O[f * N], hash: result.functions[FUNCS[f][0]] });
  }
  result.allHash = await sha256(O);
  show('f16 results', rows);
  device.destroy();
  return result;
});
''')

page('B07', 'float_edge', 'Special float values and integer edge cases', 'Denormals, NaN, Inf, rounding, conversions, packing', 'med',
'''
Feeds 22 special numbers (0, -0, tiny "denormal" numbers, the largest float, infinity, NaN, 0.5, 2.5, ...) into 53 operations (<code>a*1</code>, <code>min</code>, <code>round</code>, <code>i32(a)</code>, <code>pack4x8unorm</code>, integer division, ...) for every pair of values, i.e. 484 x 53 results.
''',
'''
GPUs differ in whether they flush denormals to zero, how <code>min/max</code> treat NaN, how NaN bits look, and how they round. These answers are stable per GPU/driver, so they are a <b>signature</b>. The table shows the human-readable probes; on the Mate60 denormals are kept (not flushed).
''',
r'''
const V = [0x00000000, 0x80000000, 0x3f800000, 0xbf800000, 0x00000001, 0x007fffff, 0x00800000,
           0x7f7fffff, 0x7f800000, 0xff800000, 0x7fc00000, 0x7f800001, 0x3f000000, 0x3fc00000,
           0x40200000, 0xbf000000, 0xc0200000, 0x4b800001, 0x4f000000, 0xcf000001, 0x33800000, 0x477fe000];
const VALUE_NAMES = ['0', '-0', '1', '-1', 'denorm min', 'denorm max', 'min normal', 'FLT_MAX', '+Inf', '-Inf',
                     'qNaN', 'sNaN', '0.5', '1.5', '2.5', '-0.5', '-2.5', '16777218', '2^31', '-2^31-256', '2^-24', '65504'];
const OPS = [
  'f(a * 1.0)', 'f(a + b)', 'f(a * b)', 'f(a / b)', 'f(min(a, b))', 'f(max(a, b))',
  'select(0u, 1u, a < b)', 'select(0u, 1u, a == a)', 'f(round(a))', 'f(floor(a))', 'f(sqrt(a))',
  'bitcast<u32>(i32(a))', 'u32(a)', 'f(fma(a, b, 1.0))', 'f(quantizeToF16(a))',
  'pack4x8unorm(vec4f(a, b, 0.5, 0.25))', 'pack4x8snorm(vec4f(a, b, -0.5, 0.25))', 'pack2x16float(vec2f(a, b))',
  'pack2x16unorm(vec2f(a, b))', 'f(frexp(a).fract)', 'bitcast<u32>(frexp(a).exp)', 'f(ldexp(a, 10))',
  'f(sign(a))', 'f(abs(a))', 'f(trunc(a))', 'f(clamp(a, 0.0, 1.0))', 'f(saturate(a))', 'f(a - a)',
  'f(exp(a))', 'f(1.0 / a)', 'f(inverseSqrt(a))', 'f(dot(vec2f(a, b), vec2f(b, a)))', 'f(mix(a, b, 0.3))',
  'f(step(a, b))', 'f(fract(a))', 'f(modf(a).fract)', 'f(a % b)', 'f(log(a))', 'f(pow(a, b))',
  'f(unpack2x16float(bitcast<u32>(a)).x)', 'f(unpack4x8snorm(bitcast<u32>(a)).w)',
  'bitcast<u32>(ia / ib)', 'bitcast<u32>(ia % ib)', 'bitcast<u32>(ia * ib)', 'ua / ub', 'ua % ub',
  'bitcast<u32>(ia >> 31u)', 'countOneBits(ua)', 'firstLeadingBit(ua)', 'reverseBits(ua)',
  'extractBits(ua, 3u, 9u)', 'bitcast<u32>(firstLeadingBit(ia))', 'bitcast<u32>(dot4I8Packed(ua, ub))',
];

runTest('B07', async function () {
  const { device } = await getDevice();
  const K = V.length, P = K * K;
  // every pair (a, b) of special values
  const A = new Uint32Array(P), B = new Uint32Array(P);
  for (let i = 0; i < K; i++) for (let j = 0; j < K; j++) { A[i * K + j] = V[i]; B[i * K + j] = V[j]; }
  const cases = OPS.map((e, k) => `case ${k}u: { r = ${e}; }`).join('\n    ');
  const code = `
@group(0) @binding(0) var<storage, read> A: array<u32>;
@group(0) @binding(1) var<storage, read> B: array<u32>;
@group(0) @binding(2) var<storage, read_write> O: array<u32>;
fn f(x: f32) -> u32 { return bitcast<u32>(x); }
@compute @workgroup_size(64) fn main(@builtin(global_invocation_id) g: vec3u) {
  if (g.x >= ${P}u) { return; }
  let ua = A[g.x]; let ub = B[g.x];
  let a = bitcast<f32>(ua); let b = bitcast<f32>(ub);
  let ia = bitcast<i32>(ua); let ib = bitcast<i32>(ub);
  var r: u32 = 0u;
  switch g.y {
    ${cases}
    default: {}
  }
  O[g.y * ${P}u + g.x] = r;
}`;
  const out = storageBuffer(device, P * OPS.length * 4);
  await runCompute(device, code, [storageBuffer(device, A), storageBuffer(device, B), out], [Math.ceil(P / 64), OPS.length]);
  const O = new Uint32Array(await readBuffer(device, out, P * OPS.length * 4));

  const ops = {};
  for (let k = 0; k < OPS.length; k++) ops[OPS[k]] = await sha256(O.slice(k * P, k * P + P));
  // read one result: operation name, index of a, index of b
  const at = (op, i, j) => O[OPS.indexOf(op) * P + i * K + j] >>> 0;
  const hex = (u) => '0x' + u.toString(16).padStart(8, '0');
  const probes = {
    denormMinTimes1: hex(at('f(a * 1.0)', 4, 0)), denormMaxTimes1: hex(at('f(a * 1.0)', 5, 0)),
    denormPlusZero: hex(at('f(a + b)', 4, 0)), snanTimes1: hex(at('f(a * 1.0)', 11, 0)),
    qnanTimes1: hex(at('f(a * 1.0)', 10, 0)),
    minWithNaN: hex(at('f(min(a, b))', 2, 10)), maxWithNaN: hex(at('f(max(a, b))', 2, 10)),
    nanEqNaN: at('select(0u, 1u, a == a)', 10, 0),
    round0_5: hex(at('f(round(a))', 12, 0)), round2_5: hex(at('f(round(a))', 14, 0)),
    roundNeg2_5: hex(at('f(round(a))', 16, 0)), floorNeg0: hex(at('f(floor(a))', 1, 0)),
    sqrtNeg0: hex(at('f(sqrt(a))', 1, 0)), sqrtNeg1: hex(at('f(sqrt(a))', 3, 0)),
    i32OfInf: hex(at('bitcast<u32>(i32(a))', 8, 0)), i32OfNaN: hex(at('bitcast<u32>(i32(a))', 10, 0)),
    u32OfNeg1: hex(at('u32(a)', 3, 0)),
    quantizeF16Max: hex(at('f(quantizeToF16(a))', 21, 0)), quantizeF16Denorm: hex(at('f(quantizeToF16(a))', 20, 0)),
    oneOverNeg0: hex(at('f(1.0 / a)', 1, 0)), infMinusInf: hex(at('f(a - a)', 8, 0)),
    zeroDivZero: hex(at('f(a / b)', 0, 0)), int0div0: hex(at('bitcast<u32>(ia / ib)', 0, 0)),
    expOfMax: hex(at('f(exp(a))', 7, 0)), fmaDenorm: hex(at('f(fma(a, b, 1.0))', 4, 4)),
  };
  show('Readable probes (result bits in hex)', probes);
  note('Examples: denormMinTimes1 = 0x00000001 means tiny numbers are kept; 0x00000000 would mean they are flushed to zero. ' +
       'Values used: ' + VALUE_NAMES.map((n, i) => i + '=' + n).join(', '));
  show('One hash per operation (over all 484 pairs)', OPS.map(o => ({ operation: o, hash: ops[o] })));
  const result = { ops, probes, allHash: await sha256(O) };
  device.destroy();
  return result;
});
''')

page('B08', 'canvas_readback', 'WebGPU canvas readback', 'Render to a visible canvas, then toDataURL / drawImage / createImageBitmap', 'med',
'''
Renders overlapping semi-transparent triangles into a visible WebGPU canvas (with "premultiplied" and "opaque" alpha modes), then reads the canvas back the three ways a page can: <code>canvas.toDataURL()</code>, <code>drawImage()</code> into a 2D canvas + <code>getImageData()</code>, and <code>createImageBitmap()</code>.
''',
'''
This is the classic "canvas fingerprint", but through the GPU path: blending, color conversion and PNG encoding all affect the bytes. The canvases below are the images that get hashed.
''',
r'''
const SHADER = `
struct VO { @builtin(position) p: vec4f, @location(0) c: vec4f };
@vertex fn vs(@builtin(vertex_index) i: u32) -> VO {
  var P = array<vec2f, 6>(vec2f(-0.9,-0.8), vec2f(0.85,-0.6), vec2f(-0.2,0.9),
                          vec2f(-0.6,0.7), vec2f(0.3,-0.95), vec2f(0.95,0.4));
  var C = array<vec4f, 6>(vec4f(1.0,0.1,0.1,0.8), vec4f(0.1,1.0,0.2,0.6), vec4f(0.2,0.3,1.0,0.9),
                          vec4f(0.9,0.9,0.1,0.35), vec4f(0.0,0.8,0.9,0.5), vec4f(0.7,0.1,0.8,0.7));
  var o: VO; o.p = vec4f(P[i], 0.0, 1.0); o.c = C[i]; return o;
}
@fragment fn fs(v: VO) -> @location(0) vec4f { return vec4f(v.c.rgb * v.c.a, v.c.a); }`;

runTest('B08', async function () {
  const { device } = await getDevice();
  const format = navigator.gpu.getPreferredCanvasFormat();
  const result = {};
  for (const alphaMode of ['premultiplied', 'opaque']) {
    note('Canvas with alphaMode = ' + alphaMode + ' (shown enlarged):');
    const canvas = document.createElement('canvas');
    canvas.width = 64; canvas.height = 64;
    canvas.style.width = '192px';
    output().appendChild(canvas);
    const ctx = canvas.getContext('webgpu');
    ctx.configure({ device, format, alphaMode });
    const module = device.createShaderModule({ code: SHADER });
    const pipeline = device.createRenderPipeline({ layout: 'auto', vertex: { module, entryPoint: 'vs' },
      fragment: { module, entryPoint: 'fs', targets: [{ format, blend: {
        color: { srcFactor: 'one', dstFactor: 'one-minus-src-alpha' },
        alpha: { srcFactor: 'one', dstFactor: 'one-minus-src-alpha' } } }] } });
    const enc = device.createCommandEncoder();
    const rp = enc.beginRenderPass({ colorAttachments: [{ view: ctx.getCurrentTexture().createView(),
      loadOp: 'clear', clearValue: [0.05, 0.05, 0.1, 0.5], storeOp: 'store' }] });
    rp.setPipeline(pipeline); rp.draw(6); rp.end();
    device.queue.submit([enc.finish()]);

    // Read back in the SAME task (before the frame is presented).
    const dataUrl = canvas.toDataURL('image/png');
    const c2 = document.createElement('canvas');
    c2.width = c2.height = 64;
    const g = c2.getContext('2d');
    g.drawImage(canvas, 0, 0);
    const pixels = g.getImageData(0, 0, 64, 64).data;
    let bitmapHash;
    try {
      const bmp = await createImageBitmap(canvas);
      const c3 = new OffscreenCanvas(64, 64);
      const g3 = c3.getContext('2d');
      g3.drawImage(bmp, 0, 0);
      bitmapHash = await sha256(g3.getImageData(0, 0, 64, 64).data);
    } catch (e) { bitmapHash = 'THROWS:' + e.message; }
    result[alphaMode] = { toDataURL: await sha256(dataUrl), drawImage: await sha256(pixels), imageBitmapAfterAwait: bitmapHash };
    show('Readback hashes (' + alphaMode + ')', Object.assign({ 'PNG size (chars)': dataUrl.length,
      'pixel at centre (RGBA)': Array.from(pixels.subarray((32 * 64 + 32) * 4, (32 * 64 + 32) * 4 + 4)).join(', ') },
      result[alphaMode]));
  }
  device.destroy();
  return result;
});
''')
