from gen_common import page
from pages_B1 import FULLSCREEN_VS

page('B09', 'external_image', 'copyExternalImageToTexture (text and image upload)', '2D canvas with text/emoji uploaded into GPU textures', 'med',
'''
Draws text (including emoji and Chinese characters), a gradient and an arc into a 2D canvas, then uploads it into GPU textures with <code>queue.copyExternalImageToTexture()</code> in 8 variants (rgba8 / rgba16float, premultiplied or not, sRGB or Display-P3), reads each one back and hashes it. The plain 2D canvas hash is shown for comparison.
''',
'''
Font rendering (installed fonts, anti-aliasing) plus GPU color conversion make these hashes differ between devices, OS versions and browsers. This combines the classic canvas fingerprint with the GPU path.
''',
r'''
runTest('B09', async function () {
  const { device } = await getDevice();
  const W = 128, H = 48;
  // 1. Draw something with text into an ordinary 2D canvas
  const c = document.createElement('canvas');
  c.width = W; c.height = H;
  c.style.width = W * 3 + 'px';
  const g = c.getContext('2d');
  const grad = g.createLinearGradient(0, 0, W, H);
  grad.addColorStop(0, 'rgba(255,0,80,0.9)'); grad.addColorStop(1, 'rgba(0,120,255,0.4)');
  g.fillStyle = grad; g.fillRect(0, 0, W, H);
  g.font = '18px sans-serif'; g.fillStyle = '#123'; g.shadowColor = 'rgba(0,0,0,0.5)'; g.shadowBlur = 3;
  g.fillText('WebGPU Fp Åé 😀 中文', 2, 20);
  g.font = 'italic 13px serif'; g.fillStyle = 'rgba(250,250,0,0.7)';
  g.fillText('Mate60 ArkWeb ∑∫√', 4, 40);
  g.beginPath(); g.arc(100, 30, 12, 0, Math.PI * 1.7); g.strokeStyle = 'rgb(0,200,100)'; g.lineWidth = 2.5; g.stroke();
  note('Source 2D canvas (enlarged):');
  output().appendChild(c);

  const result = { canvas2d: await sha256(g.getImageData(0, 0, W, H).data) };
  // 2. Upload it to GPU textures in 8 variants and hash what comes back
  const rows = [];
  for (const [format, bytesPerPixel] of [['rgba8unorm', 4], ['rgba16float', 8]]) {
    for (const premultipliedAlpha of [false, true]) {
      for (const colorSpace of ['srgb', 'display-p3']) {
        const key = format + '|pm=' + premultipliedAlpha + '|' + colorSpace;
        const tex = device.createTexture({ size: [W, H], format,
          usage: GPUTextureUsage.COPY_DST | GPUTextureUsage.COPY_SRC | GPUTextureUsage.RENDER_ATTACHMENT | GPUTextureUsage.TEXTURE_BINDING });
        try {
          device.queue.copyExternalImageToTexture({ source: c, flipY: false }, { texture: tex, premultipliedAlpha, colorSpace }, [W, H]);
          result[key] = await sha256(await readTexture(device, tex, W, H, bytesPerPixel));
        } catch (e) { result[key] = 'THROWS:' + e.message.slice(0, 100); }
        rows.push({ variant: key, hash: result[key] });
        tex.destroy();
      }
    }
  }
  // 3. ImageBitmap as the source
  const bmp = await createImageBitmap(c, { colorSpaceConversion: 'none', premultiplyAlpha: 'none' });
  const t2 = device.createTexture({ size: [W, H], format: 'rgba8unorm',
    usage: GPUTextureUsage.COPY_DST | GPUTextureUsage.COPY_SRC | GPUTextureUsage.RENDER_ATTACHMENT });
  device.queue.copyExternalImageToTexture({ source: bmp }, { texture: t2 }, [W, H]);
  result.imageBitmap = await sha256(await readTexture(device, t2, W, H, 4));
  rows.unshift({ variant: 'plain 2D canvas getImageData', hash: result.canvas2d });
  rows.push({ variant: 'ImageBitmap -> rgba8unorm', hash: result.imageBitmap });
  show('Hashes of the uploaded image', rows);
  device.destroy();
  return result;
});
''')

page('B10', 'compressed', 'Compressed texture decoding', 'Decode fixed random ETC2 / EAC / ASTC / BC blocks and hash the texels', 'med',
'''
Uploads the same fixed "random" bytes as compressed texture blocks (ETC2, EAC, ASTC, BC — whichever this GPU supports) and reads the decoded texel values with a compute shader. Random bytes are mostly invalid or unusual blocks, which exercises the decoder's edge cases.
''',
'''
How a decoder handles odd or invalid blocks is hardware specific. On the Mate60, random ASTC blocks decode to <b>NaN</b> for <code>astc-*-unorm</code> but to the magenta "error color" for <code>-srgb</code>: a very distinctive Maleoon signature, and possibly a conformance bug.
''',
r'''
// format, feature needed, block width, block height, bytes per block
const FORMATS = [
  ['etc2-rgb8unorm', 'texture-compression-etc2', 4, 4, 8], ['etc2-rgb8a1unorm', 'texture-compression-etc2', 4, 4, 8],
  ['etc2-rgba8unorm', 'texture-compression-etc2', 4, 4, 16], ['eac-r11unorm', 'texture-compression-etc2', 4, 4, 8],
  ['eac-rg11snorm', 'texture-compression-etc2', 4, 4, 16],
  ['astc-4x4-unorm', 'texture-compression-astc', 4, 4, 16], ['astc-4x4-unorm-srgb', 'texture-compression-astc', 4, 4, 16],
  ['astc-8x8-unorm', 'texture-compression-astc', 8, 8, 16],
  ['bc1-rgba-unorm', 'texture-compression-bc', 4, 4, 8], ['bc6h-rgb-ufloat', 'texture-compression-bc', 4, 4, 16],
  ['bc7-rgba-unorm', 'texture-compression-bc', 4, 4, 16],
];
const READ = `
@group(0) @binding(0) var t: texture_2d<f32>;
@group(0) @binding(1) var<storage, read_write> o: array<vec4f>;
@compute @workgroup_size(8, 8) fn main(@builtin(global_invocation_id) g: vec3u) {
  o[g.y * 8u + g.x] = textureLoad(t, vec2i(g.xy), 0);
}`;

runTest('B10', async function () {
  const adapter = await navigator.gpu.requestAdapter();
  const want = ['texture-compression-etc2', 'texture-compression-astc', 'texture-compression-bc'].filter(f => adapter.features.has(f));
  const device = await adapter.requestDevice({ requiredFeatures: want });
  const pipeline = device.createComputePipeline({ layout: 'auto', compute: { module: device.createShaderModule({ code: READ }), entryPoint: 'main' } });
  const result = { features: want };
  const rows = [];
  for (const [format, feature, bw, bh, blockBytes] of FORMATS) {
    if (!want.includes(feature)) { result[format] = 'unsupported'; rows.push({ format, result: 'unsupported' }); continue; }
    const W = 8, H = 8, blocksX = W / bw, blocksY = H / bh;
    const random = rng(99);
    const payload = new Uint8Array(blocksX * blocksY * blockBytes).map(() => (random() * 256) | 0);
    const tex = device.createTexture({ size: [W, H], format, usage: GPUTextureUsage.TEXTURE_BINDING | GPUTextureUsage.COPY_DST });
    device.queue.writeTexture({ texture: tex }, payload, { bytesPerRow: blocksX * blockBytes, rowsPerImage: blocksY }, [W, H]);
    const out = storageBuffer(device, W * H * 16);
    const enc = device.createCommandEncoder();
    const cp = enc.beginComputePass();
    cp.setPipeline(pipeline);
    cp.setBindGroup(0, device.createBindGroup({ layout: pipeline.getBindGroupLayout(0), entries: [
      { binding: 0, resource: tex.createView() }, { binding: 1, resource: { buffer: out } }] }));
    cp.dispatchWorkgroups(1); cp.end();
    device.queue.submit([enc.finish()]);
    const texels = new Float32Array(await readBuffer(device, out, W * H * 16));
    let nan = 0;
    for (const v of texels) if (Number.isNaN(v)) nan++;
    result[format] = await sha256(texels);
    result[format + ':nanTexels'] = nan;
    rows.push({ format, 'first texel (r,g,b,a)': Array.from(texels.subarray(0, 4), v => Number.isNaN(v) ? 'NaN' : +v.toFixed(4)).join(', '),
                'NaN values (of 256)': nan, hash: result[format] });
  }
  show('Decoded compressed textures', rows, null, { highlight: r => r['NaN values (of 256)'] > 0 });
  note('Yellow = decoder produced NaN values.');
  device.destroy();
  return result;
});
''')

page('B11', 'blend_precision', 'Color conversion and blending precision', 'Float-to-8bit rounding, sRGB encoding, 64 layers of alpha blending', 'low',
'''
(1) Writes 1024 exact values into 8-bit, sRGB and 10-bit textures and checks the rounding. (2) Blends 64 layers of 2%-opaque color on top of each other in four formats; tiny rounding differences add up layer after layer.
''',
'''
Rounding rules for float → 8-bit conversion and blending precision differ slightly between GPUs. The hashes form a small <b>signature</b>; "unormRoundMismatches = 0" means this GPU rounds exactly as the spec suggests.
''',
FULLSCREEN_VS + r'''
const FS = `
@fragment fn ramp(v: VO) -> @location(0) vec4f {
  let idx = floor(v.pos.y) * 32.0 + floor(v.pos.x);   // pixel number 0..1023
  return vec4f(idx / 1023.0, (idx + 0.5) / 1024.0 / 4.0, fract(idx * 0.618034), 1.0);
}
@fragment fn layer(v: VO) -> @location(0) vec4f { return vec4f(0.3 + v.uv.x * 0.01, 0.6, 0.9 * v.uv.y, 0.02); }`;

runTest('B11', async function () {
  const { device } = await getDevice();
  const W = 32, H = 32;
  const module = device.createShaderModule({ code: FULLSCREEN_VS + FS });
  // Draws `layers` full-screen triangles with the given fragment shader and returns the pixels.
  async function draw(format, bytesPerPixel, entry, layers, blend) {
    const target = device.createTexture({ size: [W, H], format, usage: GPUTextureUsage.RENDER_ATTACHMENT | GPUTextureUsage.COPY_SRC });
    const pipe = device.createRenderPipeline({ layout: 'auto', vertex: { module, entryPoint: 'vs' },
      fragment: { module, entryPoint: entry, targets: [{ format, blend }] } });
    const enc = device.createCommandEncoder();
    const rp = enc.beginRenderPass({ colorAttachments: [{ view: target.createView(), loadOp: 'clear', clearValue: [0, 0, 0, 1], storeOp: 'store' }] });
    rp.setPipeline(pipe);
    for (let i = 0; i < layers; i++) rp.draw(3);
    rp.end();
    device.queue.submit([enc.finish()]);
    return await readTexture(device, target, W, H, bytesPerPixel);
  }
  const result = {};
  const ramp = new Uint8Array(await draw('rgba8unorm', 4, 'ramp', 1));
  showImage('rgba8unorm ramp (what gets hashed)', ramp, W, H, 6);
  let mismatches = 0;
  for (let i = 0; i < 1024; i++) if (ramp[i * 4] !== Math.round(i / 1023 * 255)) mismatches++;
  result.unormRamp = await sha256(ramp);
  result.unormRoundMismatches = mismatches;
  result.srgbRamp = await sha256(await draw('rgba8unorm-srgb', 4, 'ramp', 1));
  result.rgb10a2Ramp = await sha256(await draw('rgb10a2unorm', 4, 'ramp', 1));
  const blend = { color: { srcFactor: 'src-alpha', dstFactor: 'one-minus-src-alpha' },
                  alpha: { srcFactor: 'one', dstFactor: 'one-minus-src-alpha' } };
  for (const [format, bpp] of [['rgba8unorm', 4], ['rgb10a2unorm', 4], ['rgba16float', 8], ['rgba8unorm-srgb', 4]]) {
    const px = await draw(format, bpp, 'layer', 64, blend);
    result['accum64_' + format] = await sha256(px);
    if (format === 'rgba8unorm') showImage('64 blended layers, rgba8unorm', px, W, H, 6);
  }
  show('Results', result);
  device.destroy();
  return result;
});
''')

page('B12', 'subgroups', 'Subgroup operations', 'Subgroup size, lane mapping, ballot and reduction order (needs subgroups)', 'low',
'''
If the optional <code>subgroups</code> feature exists, runs a compute shader that records the subgroup size, which lane each thread gets, a ballot pattern and two float reductions. Otherwise it reports "not supported".
''',
'''
Subgroup width (8, 16, 32, 64) and the order of float additions inside a reduction are hardware properties. On the Mate60 the feature is absent, which is itself a fingerprint bit.
''',
r'''
const CODE = (wg) => `
enable subgroups;
@group(0) @binding(0) var<storage, read_write> O: array<u32>;
@group(0) @binding(1) var<storage, read_write> F: array<f32>;
@compute @workgroup_size(${wg}) fn main(@builtin(local_invocation_index) li: u32,
    @builtin(subgroup_size) ss: u32, @builtin(subgroup_invocation_id) sid: u32,
    @builtin(workgroup_id) wg: vec3u) {
  let i = wg.x * ${wg}u + li;
  let b = subgroupBallot((li % 3u) == 0u);
  O[i * 4u + 0u] = ss;
  O[i * 4u + 1u] = sid;
  O[i * 4u + 2u] = b.x;
  O[i * 4u + 3u] = subgroupBroadcastFirst(li);
  let v = 1.1 / f32(li + 1u);
  F[i * 2u + 0u] = subgroupAdd(v);
  F[i * 2u + 1u] = subgroupExclusiveMul(1.0 + v * 0.01);
}`;

runTest('B12', async function () {
  const { adapter, device, features } = await getDevice(['subgroups']);
  if (!features.includes('subgroups')) {
    note('The subgroups feature is NOT supported here. That fact is the result.');
    device.destroy();
    return { supported: false, adapterHas: Array.from(adapter.features).filter(f => f.includes('subgroup')) };
  }
  const result = { supported: true };
  for (const wg of [64, 128, 256]) {
    if (wg > device.limits.maxComputeInvocationsPerWorkgroup) continue;
    const n = wg * 4;
    const O = storageBuffer(device, n * 16), F = storageBuffer(device, n * 8);
    await runCompute(device, CODE(wg), [O, F], 4);
    const o = new Uint32Array(await readBuffer(device, O, n * 16));
    const f = new Float32Array(await readBuffer(device, F, n * 8));
    const sizes = new Set();
    for (let i = 0; i < n; i++) sizes.add(o[i * 4]);
    result['wg' + wg] = {
      subgroupSizes: Array.from(sizes).sort((a, b) => a - b),
      laneMapHash: await sha256(o.filter((_, k) => k % 4 === 1)),
      ballotHash: await sha256(o.filter((_, k) => k % 4 === 2)),
      reduceHash: await sha256(f),
    };
    show('Workgroup size ' + wg, result['wg' + wg]);
  }
  device.destroy();
  return result;
});
''')
