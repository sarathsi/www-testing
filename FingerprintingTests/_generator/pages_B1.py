from gen_common import page

FULLSCREEN_VS = r'''
// A vertex shader that draws one big triangle covering the whole target.
const FULLSCREEN_VS = `
struct VO { @builtin(position) pos: vec4f, @location(0) uv: vec2f };
@vertex fn vs(@builtin(vertex_index) i: u32) -> VO {
  var p = array<vec2f, 3>(vec2f(-1.0, -3.0), vec2f(3.0, 1.0), vec2f(-1.0, 1.0));
  var o: VO;
  o.pos = vec4f(p[i], 0.0, 1.0);
  o.uv = vec2f(p[i].x * 0.5 + 0.5, 0.5 - p[i].y * 0.5);
  return o;
}`;
'''

page('B01', 'raster', 'Rasterization (triangles, lines, points)', 'Draw random thin shapes, hash the pixels', 'med',
'''
Draws 24 random triangles, 64 lines and 256 points into a 64x64 texture with additive blending, reads the pixels back with <code>copyTextureToBuffer</code> + <code>mapAsync</code>, and hashes them. The random positions come from a fixed seed, so every device draws exactly the same shapes.
''',
'''
GPUs differ in which pixels an edge, line or point covers (sub-pixel precision, line rasterization rules). Same shapes plus different pixels give a different hash, so the hash is a <b>GPU/driver signature</b>. The images below are what gets hashed.
''',
r'''
const SHADER = `
struct VO { @builtin(position) p: vec4f, @location(0) c: vec4f };
@vertex fn vs(@location(0) pos: vec2f, @location(1) col: vec4f) -> VO {
  var o: VO; o.p = vec4f(pos, 0.0, 1.0); o.c = col; return o;
}
@fragment fn fs(v: VO) -> @location(0) vec4f { return v.c; }`;

// Builds vertex data: per vertex x, y, r, g, b, a (6 floats). Same seed = same shapes everywhere.
function makeVertices(topology, seed, count) {
  const random = rng(seed);
  const verticesPerShape = topology === 'triangle-list' ? 3 : topology === 'line-list' ? 2 : 1;
  const data = new Float32Array(count * verticesPerShape * 6);
  let o = 0;
  for (let i = 0; i < count; i++) {
    const color = [random() * 0.3, random() * 0.3, random() * 0.3, 1];
    for (let v = 0; v < verticesPerShape; v++) {
      data[o++] = random() * 2 - 1;   // x in -1..1
      data[o++] = random() * 2 - 1;   // y in -1..1
      data.set(color, o); o += 4;
    }
  }
  return data;
}

runTest('B01', async function () {
  const { device } = await getDevice();
  const W = 64, H = 64;
  const module = device.createShaderModule({ code: SHADER });
  const result = {};
  for (const [topology, count] of [['triangle-list', 24], ['line-list', 64], ['point-list', 256]]) {
    const target = device.createTexture({ size: [W, H], format: 'rgba8unorm',
      usage: GPUTextureUsage.RENDER_ATTACHMENT | GPUTextureUsage.COPY_SRC });
    const vertices = makeVertices(topology, 1234, count);
    const vertexBuffer = device.createBuffer({ size: vertices.byteLength, usage: GPUBufferUsage.VERTEX | GPUBufferUsage.COPY_DST });
    device.queue.writeBuffer(vertexBuffer, 0, vertices);
    const pipeline = device.createRenderPipeline({
      layout: 'auto',
      vertex: { module, entryPoint: 'vs', buffers: [{ arrayStride: 24, attributes: [
        { shaderLocation: 0, offset: 0, format: 'float32x2' },
        { shaderLocation: 1, offset: 8, format: 'float32x4' }] }] },
      fragment: { module, entryPoint: 'fs', targets: [{ format: 'rgba8unorm', blend: {
        color: { srcFactor: 'one', dstFactor: 'one', operation: 'add' },      // additive: overlaps get brighter
        alpha: { srcFactor: 'one', dstFactor: 'zero', operation: 'add' } } }] },
      primitive: { topology },
    });
    const encoder = device.createCommandEncoder();
    const pass = encoder.beginRenderPass({ colorAttachments: [{ view: target.createView(), loadOp: 'clear',
      clearValue: [0, 0, 0, 1], storeOp: 'store' }] });
    pass.setPipeline(pipeline);
    pass.setVertexBuffer(0, vertexBuffer);
    pass.draw(vertices.length / 6);
    pass.end();
    device.queue.submit([encoder.finish()]);

    const pixels = await readTexture(device, target, W, H, 4);       // read the pixels back
    result[topology] = await sha256(pixels);                          // ... and hash them
    // brighten for display (values are small)
    const view = new Uint8Array(pixels).map((v, i) => (i % 4 === 3 ? 255 : Math.min(255, v * 3)));
    showImage(topology + '   hash = ' + result[topology], view, W, H, 4);
  }
  device.destroy();
  return result;
});
''')

page('B02', 'msaa', 'MSAA sample positions and coverage', '4x multisampling: where the samples are, edge and alpha-to-coverage patterns', 'med',
'''
Renders into a 4x multisampled texture and reads every individual sample with a compute shader. It measures (1) the 4 sample positions inside a pixel, (2) which samples a slanted triangle edge covers, and (3) the dither pattern used by <i>alpha-to-coverage</i>.
''',
'''
Sample positions are usually the standard pattern, but the alpha-to-coverage dither pattern is chosen by the driver and differs between GPU vendors, so it is a <b>signature</b>. The grids below show per-pixel bit masks (bit n = sample n covered).
''',
r'''
const RENDER = `
@vertex fn vs(@builtin(vertex_index) i: u32) -> @builtin(position) vec4f {
  var t = array<vec2f, 6>(vec2f(-1.0,-1.0), vec2f(1.0,-1.0), vec2f(-1.0,1.0),
                          vec2f(-1.0,1.0), vec2f(1.0,-1.0), vec2f(1.0,1.0));
  return vec4f(t[i], 0.0, 1.0);
}
// Runs once per SAMPLE (because it reads sample_index): p.xy is the sample position.
@fragment fn fsPos(@builtin(position) p: vec4f, @builtin(sample_index) s: u32) -> @location(0) vec4f {
  return vec4f(fract(p.x), fract(p.y), f32(s) / 8.0, 1.0);
}
@vertex fn vsEdge(@builtin(vertex_index) i: u32) -> @builtin(position) vec4f {
  var t = array<vec2f, 3>(vec2f(-0.93, -0.97), vec2f(0.91, -0.31), vec2f(-0.37, 0.95));
  return vec4f(t[i], 0.0, 1.0);
}
@fragment fn fsSolid() -> @location(0) vec4f { return vec4f(1.0, 1.0, 1.0, 1.0); }
@fragment fn fsA2C(@builtin(position) p: vec4f) -> @location(0) vec4f {
  return vec4f(1.0, 1.0, 1.0, fract(p.x / 8.0) * 0.5 + fract(p.y / 8.0) * 0.5);
}`;

// Compute shader that copies all 4 samples of every pixel into a buffer.
const READ = `
@group(0) @binding(0) var t: texture_multisampled_2d<f32>;
@group(0) @binding(1) var<storage, read_write> o: array<vec4f>;
@compute @workgroup_size(8, 8) fn main(@builtin(global_invocation_id) g: vec3u) {
  let d = textureDimensions(t);
  if (g.x >= d.x || g.y >= d.y) { return; }
  for (var s = 0u; s < 4u; s++) { o[(g.y * d.x + g.x) * 4u + s] = textureLoad(t, vec2i(g.xy), i32(s)); }
}`;

runTest('B02', async function () {
  const { device } = await getDevice();
  const W = 8, H = 8;
  const renderModule = device.createShaderModule({ code: RENDER });
  const readPipeline = device.createComputePipeline({ layout: 'auto',
    compute: { module: device.createShaderModule({ code: READ }), entryPoint: 'main' } });

  // Draws with the given shaders into a 4x MSAA texture and returns all samples as floats.
  async function drawAndReadSamples(format, vsEntry, fsEntry, vertexCount, multisampleExtra) {
    const tex = device.createTexture({ size: [W, H], format, sampleCount: 4,
      usage: GPUTextureUsage.RENDER_ATTACHMENT | GPUTextureUsage.TEXTURE_BINDING });
    const pipeline = device.createRenderPipeline({ layout: 'auto',
      vertex: { module: renderModule, entryPoint: vsEntry },
      fragment: { module: renderModule, entryPoint: fsEntry, targets: [{ format }] },
      multisample: Object.assign({ count: 4 }, multisampleExtra || {}) });
    const out = storageBuffer(device, W * H * 4 * 16);
    const enc = device.createCommandEncoder();
    const rp = enc.beginRenderPass({ colorAttachments: [{ view: tex.createView(), loadOp: 'clear',
      clearValue: [0, 0, 0, 0], storeOp: 'store' }] });
    rp.setPipeline(pipeline); rp.draw(vertexCount); rp.end();
    const cp = enc.beginComputePass();
    cp.setPipeline(readPipeline);
    cp.setBindGroup(0, device.createBindGroup({ layout: readPipeline.getBindGroupLayout(0), entries: [
      { binding: 0, resource: tex.createView() }, { binding: 1, resource: { buffer: out } }] }));
    cp.dispatchWorkgroups(1, 1); cp.end();
    device.queue.submit([enc.finish()]);
    return new Float32Array(await readBuffer(device, out, W * H * 4 * 16));
  }
  // Builds the per-pixel sample bitmask from the alpha channel of each sample.
  function masks(samples, threshold) {
    const list = [];
    for (let px = 0; px < W * H; px++) {
      let m = 0;
      for (let s = 0; s < 4; s++) if (samples[(px * 4 + s) * 4 + 3] > threshold) m |= 1 << s;
      list.push(m);
    }
    return list;
  }
  function grid(list) {
    const rows = [];
    for (let y = 0; y < H; y++) { const r = { row: y }; for (let x = 0; x < W; x++) r['x' + x] = list[y * W + x]; rows.push(r); }
    return rows;
  }

  const pos = await drawAndReadSamples('rgba16float', 'vs', 'fsPos', 6);
  const samplePositions = [];
  for (let s = 0; s < 4; s++) samplePositions.push([+pos[s * 4].toFixed(4), +pos[s * 4 + 1].toFixed(4)]);
  show('4x MSAA sample positions inside a pixel (x, y)', samplePositions.map((p, i) => ({ sample: i, x: p[0], y: p[1] })));

  const edgeMask = masks(await drawAndReadSamples('rgba8unorm', 'vsEdge', 'fsSolid', 3), 0.5);
  show('Triangle edge coverage mask per pixel (0..15)', grid(edgeMask));
  const a2cMask = masks(await drawAndReadSamples('rgba8unorm', 'vs', 'fsA2C', 6, { alphaToCoverageEnabled: true }), 0);
  show('Alpha-to-coverage mask per pixel (driver-chosen dither)', grid(a2cMask));

  const result = {
    samplePositions,
    edgeCoverageHash: await sha256(new Uint8Array(edgeMask)),
    alphaToCoverageHash: await sha256(new Uint8Array(a2cMask)),
  };
  show('Hashes', result);
  device.destroy();
  return result;
});
''')

page('B03', 'filtering', 'Texture filtering precision', 'Bilinear weight precision, mipmap LOD and anisotropic filtering', 'med',
'''
(1) Samples between two texels (black and white) at 256 positions and reads the filtered values. Ideal values are 0, 1/256, 2/256 …; the number of distinct steps shows how many bits of precision the texture unit uses. (2) Draws a plane receding into the distance with a mipmapped checkerboard (each mip level has its own color) using nearest, trilinear and 16x anisotropic filtering.
''',
'''
Filter precision, which mip level is chosen at which distance, and the anisotropic filtering algorithm are hardware specific, so the hashes are a <b>GPU signature</b>. In the plane images the color bands show where each mip level is used.
''',
r'''
const SUB = `
@group(0) @binding(0) var t: texture_2d<f32>;
@group(0) @binding(1) var s: sampler;
@group(0) @binding(2) var<storage, read_write> o: array<f32>;
@compute @workgroup_size(64) fn main(@builtin(global_invocation_id) g: vec3u) {
  if (g.x >= 256u) { return; }
  let u = (0.5 + f32(g.x) / 256.0) / 2.0;   // between the centre of texel 0 and texel 1
  o[g.x] = textureSampleLevel(t, s, vec2f(u, 0.5), 0.0).r;
}`;

const PLANE = `
struct VO { @builtin(position) p: vec4f, @location(0) uv: vec2f };
@vertex fn vs(@builtin(vertex_index) i: u32) -> VO {
  var P = array<vec4f, 6>(vec4f(-1.0,-1.0,0.0,1.0), vec4f(1.0,-1.0,0.0,1.0), vec4f(-0.015,0.05,0.0,0.05),
                          vec4f(-0.015,0.05,0.0,0.05), vec4f(1.0,-1.0,0.0,1.0), vec4f(0.015,0.05,0.0,0.05));
  var T = array<vec2f, 6>(vec2f(0.0,0.0), vec2f(1.0,0.0), vec2f(0.0,1.0), vec2f(0.0,1.0), vec2f(1.0,0.0), vec2f(1.0,1.0));
  var o: VO; o.p = P[i]; o.uv = T[i] * vec2f(4.0, 32.0); return o;
}
@group(0) @binding(0) var tex: texture_2d<f32>;
@group(0) @binding(1) var smp: sampler;
@fragment fn fs(v: VO) -> @location(0) vec4f { return textureSample(tex, smp, v.uv); }`;

runTest('B03', async function () {
  const { device } = await getDevice();
  const result = {};

  // --- 1. Bilinear weights between a black and a white texel ---
  const tiny = device.createTexture({ size: [2, 1], format: 'rgba8unorm', usage: GPUTextureUsage.TEXTURE_BINDING | GPUTextureUsage.COPY_DST });
  device.queue.writeTexture({ texture: tiny }, new Uint8Array([0, 0, 0, 255, 255, 255, 255, 255]), { bytesPerRow: 8 }, [2, 1]);
  const linear = device.createSampler({ magFilter: 'linear', minFilter: 'linear' });
  const out = storageBuffer(device, 256 * 4);
  const p = device.createComputePipeline({ layout: 'auto', compute: { module: device.createShaderModule({ code: SUB }), entryPoint: 'main' } });
  let enc = device.createCommandEncoder();
  const cp = enc.beginComputePass();
  cp.setPipeline(p);
  cp.setBindGroup(0, device.createBindGroup({ layout: p.getBindGroupLayout(0), entries: [
    { binding: 0, resource: tiny.createView() }, { binding: 1, resource: linear }, { binding: 2, resource: { buffer: out } }] }));
  cp.dispatchWorkgroups(4); cp.end();
  device.queue.submit([enc.finish()]);
  const weights = new Float32Array(await readBuffer(device, out, 1024));
  const distinct = new Set(Array.from(weights, v => v.toFixed(7))).size;
  result.subTexelWeights = await sha256(weights);
  result.subTexelDistinctSteps = distinct;
  result.subTexelPrecisionBits = Math.round(Math.log2(distinct));
  show('Bilinear filter precision', { distinctSteps: distinct, precisionBits: result.subTexelPrecisionBits,
    first8Values: Array.from(weights.subarray(0, 8), v => +v.toFixed(6)).join(', '), hash: result.subTexelWeights });

  // --- 2. Mipmapped checkerboard, each level tinted ---
  const N = 64, LEVELS = 7;
  const tex = device.createTexture({ size: [N, N], format: 'rgba8unorm', mipLevelCount: LEVELS,
    usage: GPUTextureUsage.TEXTURE_BINDING | GPUTextureUsage.COPY_DST });
  const tints = [[255,255,255],[255,64,64],[64,255,64],[64,64,255],[255,255,64],[255,64,255],[64,255,255]];
  for (let level = 0; level < LEVELS; level++) {
    const s = N >> level, d = new Uint8Array(s * s * 4);
    for (let y = 0; y < s; y++) for (let x = 0; x < s; x++) {
      const on = ((x >> Math.max(0, 2 - level)) + (y >> Math.max(0, 2 - level))) & 1;
      const k = (y * s + x) * 4, t = tints[level];
      d[k] = on ? t[0] : 0; d[k + 1] = on ? t[1] : 0; d[k + 2] = on ? t[2] : 0; d[k + 3] = 255;
    }
    device.queue.writeTexture({ texture: tex, mipLevel: level }, d, { bytesPerRow: s * 4 }, [s, s]);
  }
  const planeModule = device.createShaderModule({ code: PLANE });
  const W = 64, H = 64;
  for (const [name, samplerDesc] of [
    ['nearest', { magFilter: 'nearest', minFilter: 'nearest', mipmapFilter: 'nearest' }],
    ['trilinear', { magFilter: 'linear', minFilter: 'linear', mipmapFilter: 'linear' }],
    ['aniso16', { magFilter: 'linear', minFilter: 'linear', mipmapFilter: 'linear', maxAnisotropy: 16 }],
  ]) {
    const smp = device.createSampler(Object.assign({ addressModeU: 'repeat', addressModeV: 'repeat' }, samplerDesc));
    const target = device.createTexture({ size: [W, H], format: 'rgba8unorm', usage: GPUTextureUsage.RENDER_ATTACHMENT | GPUTextureUsage.COPY_SRC });
    const pipe = device.createRenderPipeline({ layout: 'auto', vertex: { module: planeModule, entryPoint: 'vs' },
      fragment: { module: planeModule, entryPoint: 'fs', targets: [{ format: 'rgba8unorm' }] } });
    enc = device.createCommandEncoder();
    const rp = enc.beginRenderPass({ colorAttachments: [{ view: target.createView(), loadOp: 'clear', clearValue: [0, 0, 0, 1], storeOp: 'store' }] });
    rp.setPipeline(pipe);
    rp.setBindGroup(0, device.createBindGroup({ layout: pipe.getBindGroupLayout(0), entries: [
      { binding: 0, resource: tex.createView() }, { binding: 1, resource: smp }] }));
    rp.draw(6); rp.end();
    device.queue.submit([enc.finish()]);
    const px = await readTexture(device, target, W, H, 4);
    result['plane_' + name] = await sha256(px);
    showImage('plane, ' + name + ' filtering   hash = ' + result['plane_' + name], px, W, H, 4);
  }
  device.destroy();
  return result;
});
''')

page('B04', 'derivatives', 'Fragment derivatives', 'dpdx / dpdy / fwidth (fine & coarse) of a non-linear function', 'low',
'''
A fragment shader computes a wavy function per pixel and outputs its screen-space derivatives (<code>dpdxFine</code>, <code>dpdyFine</code>, <code>dpdxCoarse</code>, <code>dpdyCoarse</code>, <code>fwidth</code>) into a 32-bit float texture, which is read back and hashed.
''',
'''
How the GPU computes derivatives inside each 2x2 pixel quad, especially "coarse" ones, is implementation specific, so the hash is a small <b>GPU signature</b>.
''',
FULLSCREEN_VS + r'''
const FS = `
@fragment fn fs(v: VO) -> @location(0) vec4f {
  let f = sin(v.pos.x * v.pos.y * 0.013) * exp(v.uv.x * 1.7);
  return vec4f(dpdxFine(f), dpdyFine(f), dpdxCoarse(f), dpdyCoarse(f));
}
@fragment fn fs2(v: VO) -> @location(0) vec4f {
  let g = v.uv * v.uv * 123.456;
  return vec4f(fwidth(g.x), fwidthFine(g.y), fwidthCoarse(g.x + g.y), dpdx(g.x * g.y));
}`;

runTest('B04', async function () {
  const { device } = await getDevice();
  const W = 32, H = 32;
  const module = device.createShaderModule({ code: FULLSCREEN_VS + FS });
  const result = {};
  for (const entry of ['fs', 'fs2']) {
    const target = device.createTexture({ size: [W, H], format: 'rgba32float', usage: GPUTextureUsage.RENDER_ATTACHMENT | GPUTextureUsage.COPY_SRC });
    const pipe = device.createRenderPipeline({ layout: 'auto', vertex: { module, entryPoint: 'vs' },
      fragment: { module, entryPoint: entry, targets: [{ format: 'rgba32float' }] } });
    const enc = device.createCommandEncoder();
    const rp = enc.beginRenderPass({ colorAttachments: [{ view: target.createView(), loadOp: 'clear', clearValue: [0, 0, 0, 0], storeOp: 'store' }] });
    rp.setPipeline(pipe); rp.draw(3); rp.end();
    device.queue.submit([enc.finish()]);
    const bytes = await readTexture(device, target, W, H, 16);   // 4 floats x 4 bytes per pixel
    result[entry] = await sha256(bytes);
    const f = new Float32Array(bytes);
    const rows = [];
    for (let i = 0; i < 4; i++) rows.push({ pixel: i, r: f[i * 4], g: f[i * 4 + 1], b: f[i * 4 + 2], a: f[i * 4 + 3] });
    show('Shader ' + entry + ': first 4 pixels of row 0   hash = ' + result[entry], rows);
    if (entry === 'fs') {
      // Coarse derivatives are usually the same for all 4 pixels of a 2x2 quad.
      let varies = false;
      for (let y = 0; y < H; y += 2) for (let x = 0; x < W; x += 2) {
        const a = (y * W + x) * 4, b = (y * W + x + 1) * 4, c = ((y + 1) * W + x) * 4;
        if (f[a + 2] !== f[b + 2] || f[a + 2] !== f[c + 2]) varies = true;
      }
      result.coarseVariesInQuad = varies;
    }
  }
  show('Result', result);
  device.destroy();
  return result;
});
''')
