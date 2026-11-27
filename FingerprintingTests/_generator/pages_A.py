from gen_common import page

page('A01', 'navigator_gpu', 'navigator.gpu basics', 'Is WebGPU there? Preferred canvas format, WGSL features, list of GPU* classes', 'med',
'''
Checks the most basic WebGPU facts a page can read without even asking for a GPU: whether <code>navigator.gpu</code> exists, which WGSL language features the browser supports, the preferred canvas format, and the list of <code>GPU*</code> JavaScript classes and their methods. It also checks if WebGPU works inside a Web Worker.
''',
'''
<code>getPreferredCanvasFormat()</code> returns <b>rgba8unorm</b> on Android/OHOS and <b>bgra8unorm</b> on desktop, so it reveals the platform type. The WGSL feature list and the set of GPU* classes change with each Chromium version, so they reveal the browser version even if the User-Agent is faked.
''',
r'''
runTest('A01', async function () {
  const gpu = navigator.gpu;                       // undefined if WebGPU is not available

  // 1. Simple facts
  const basics = {
    hasNavigatorGpu: !!gpu,
    isSecureContext: isSecureContext,              // WebGPU only works in secure contexts (https, localhost, file)
    preferredCanvasFormat: gpu ? gpu.getPreferredCanvasFormat() : null,
  };
  show('Basic facts', basics);

  // 2. WGSL language features (a Set of strings)
  const wgslLanguageFeatures = gpu ? Array.from(gpu.wgslLanguageFeatures).sort() : null;
  show('navigator.gpu.wgslLanguageFeatures', (wgslLanguageFeatures || []).map(f => ({ feature: f })));

  // 3. Every global class whose name starts with "GPU", and its methods/properties
  const gpuInterfaces = Object.getOwnPropertyNames(self).filter(n => n.startsWith('GPU')).sort();
  const gpuMembers = {};
  for (const name of gpuInterfaces) {
    const proto = self[name] && self[name].prototype;
    if (proto) gpuMembers[name] = Object.getOwnPropertyNames(proto).filter(m => m !== 'constructor').sort();
  }
  show('GPU* classes exposed by this browser (' + gpuInterfaces.length + ')',
       gpuInterfaces.map(n => ({ class: n, members: (gpuMembers[n] || []).join(', ') })));

  // 4. Constant tables (bit values of usage flags)
  const gpuUsageConstants = {
    GPUBufferUsage: Object.fromEntries(Object.entries(GPUBufferUsage)),
    GPUTextureUsage: Object.fromEntries(Object.entries(GPUTextureUsage)),
    GPUShaderStage: Object.fromEntries(Object.entries(GPUShaderStage)),
  };

  // 5. Does WebGPU exist inside a Worker? (start a tiny worker from a Blob)
  const workerHasGpu = await new Promise((resolve) => {
    const code = 'postMessage({gpu: !!self.navigator.gpu, fmt: self.navigator.gpu ? self.navigator.gpu.getPreferredCanvasFormat() : null})';
    const worker = new Worker(URL.createObjectURL(new Blob([code], { type: 'text/javascript' })));
    worker.onmessage = (e) => { resolve(e.data); worker.terminate(); };
    worker.onerror = (e) => resolve('error: ' + e.message);
    setTimeout(() => resolve('timeout'), 5000);
  });
  show('WebGPU inside a Worker', workerHasGpu);

  return Object.assign({}, basics, { wgslLanguageFeatures, gpuInterfaces, gpuMembers, gpuUsageConstants, workerHasGpu });
});
''')

page('A02', 'adapter_info', 'adapter.info (GPU identity)', 'Vendor / architecture / device / description - which fields are hidden?', 'med',
'''
Asks for a GPU adapter with <code>navigator.gpu.requestAdapter()</code> and reads every field of <code>adapter.info</code>. Each field is shown with a "hidden?" column. Chromium deliberately leaves <code>device</code> and <code>description</code> empty and does not expose driver/backend/memory fields unless the <code>--enable-webgpu-developer-features</code> flag is set.
''',
'''
<code>vendor</code> and <code>architecture</code> (here "huawei" / "maleoon") are always visible by design and identify the GPU family. If <code>device</code> or <code>description</code> are NOT empty, the exact GPU model leaks; that would be a missing protection.
''',
r'''
runTest('A02', async function () {
  const adapter = await navigator.gpu.requestAdapter();  // ask the browser for a GPU
  const info = adapter.info;                             // GPUAdapterInfo object

  // All property names (getters) defined on GPUAdapterInfo in THIS browser build
  const getters = Object.getOwnPropertyNames(GPUAdapterInfo.prototype)
      .filter(n => Object.getOwnPropertyDescriptor(GPUAdapterInfo.prototype, n).get).sort();

  // Read each field
  const values = {};
  for (const name of getters) {
    const v = info[name];
    values[name] = (v !== null && typeof v === 'object') ? Array.from(v, x => JSON.parse(JSON.stringify(x))) : v;
  }

  // Fields that upstream Chromium hides unless developer features are on
  const devOnly = ['driver', 'backend', 'type', 'd3dShaderModel', 'vkDriverVersion', 'powerPreference', 'memoryHeaps'];
  const rows = [];
  for (const name of getters.concat(devOnly.filter(n => !getters.includes(n)))) {
    const present = getters.includes(name);
    const v = values[name];
    let hidden;
    if (!present) hidden = 'hidden (field not exposed)';
    else if (v === '' || v === undefined || v === null) hidden = 'hidden (empty)';
    else hidden = 'VISIBLE';
    rows.push({ field: name, value: present ? v : '-', 'hidden?': hidden });
  }
  show('adapter.info fields', rows, ['field', 'value', 'hidden?'], { highlight: r => r['hidden?'] === 'VISIBLE' });
  note('Yellow rows are visible to every web page.');

  const adapterGetters = Object.getOwnPropertyNames(GPUAdapter.prototype)
      .filter(n => Object.getOwnPropertyDescriptor(GPUAdapter.prototype, n).get).sort();
  const result = {
    values, getters, adapterGetters,
    legacyIsFallbackAdapter: 'isFallbackAdapter' in adapter ? adapter.isFallbackAdapter : '__absent__',
    featureLevel: 'featureLevel' in adapter ? adapter.featureLevel : '__absent__',
  };
  show('Other adapter facts', { adapterGetters: adapterGetters.join(', '),
                                legacyIsFallbackAdapter: result.legacyIsFallbackAdapter, featureLevel: result.featureLevel });
  return result;
});
''')

page('A03', 'adapter_features', 'adapter.features', 'List of optional GPU features (not rounded = high entropy)', 'med',
'''
Lists <code>adapter.features</code>: the optional capabilities this GPU + driver offers (half-precision floats, subgroups, texture compression formats, timestamp queries, ...).
''',
'''
Features are not rounded or bucketed, so the exact list differs between GPU families and driver versions. A missing feature tells as much as a present one: on the Mate60, <code>shader-f16</code>, <code>subgroups</code> and <code>texture-compression-bc</code> are absent.
''',
r'''
runTest('A03', async function () {
  const adapter = await navigator.gpu.requestAdapter();
  const features = Array.from(adapter.features).sort();      // GPUSupportedFeatures is a Set-like object
  show('adapter.features (' + features.length + ')', features.map(f => ({ feature: f })));

  // A few well-known features, present or not
  const watch = ['shader-f16', 'subgroups', 'timestamp-query', 'texture-compression-bc',
                 'texture-compression-etc2', 'texture-compression-astc', 'float32-filterable', 'dual-source-blending'];
  show('Notable features', watch.map(f => ({ feature: f, supported: adapter.features.has(f) ? 'yes' : 'NO' })),
       ['feature', 'supported']);
  return { features, count: features.length };
});
''')

page('A04', 'adapter_limits', 'adapter.limits and Dawn tiers', 'Hardware limits, and whether they are rounded to standard tiers', 'ok',
'''
Reads every value of <code>adapter.limits</code> (maximum texture size, buffer size, workgroup size, ...) and checks each one against Chromium's (Dawn's) tier table. Instead of the real hardware number, Chromium reports the nearest lower standard value, so many GPUs report the same numbers.
''',
'''
If a value matches a tier, it is <b>protected</b> (rounded). A value marked <b>off-tier</b> would mean the real hardware limit leaks. On the Mate60 every limit matched a tier, so this protection works.
''',
r'''
// Dawn tier table (third_party/dawn/src/dawn/native/Limits.cpp). Each list = allowed values.
const MiB = 1048576, GiB = 1073741824;
const TIERS = {
  maxComputeWorkgroupStorageSize: [16384, 32768, 49152, 65536],
  maxComputeInvocationsPerWorkgroup: [128, 256, 1024], maxComputeWorkgroupSizeX: [128, 256, 1024],
  maxComputeWorkgroupSizeY: [128, 256, 1024], maxComputeWorkgroupSizeZ: [64],
  maxComputeWorkgroupsPerDimension: [65535],
  maxStorageBufferBindingSize: [128 * MiB, 256 * MiB, 512 * MiB, GiB, 2 * GiB - 4, 4 * GiB - 4],
  maxBufferSize: [256 * MiB, GiB, 2 * GiB, 4 * GiB - 4],
  maxDynamicUniformBuffersPerPipelineLayout: [8, 10], maxDynamicStorageBuffersPerPipelineLayout: [4, 8],
  maxSampledTexturesPerShaderStage: [16, 48], maxSamplersPerShaderStage: [16],
  maxStorageTexturesPerShaderStage: [4, 8], maxStorageTexturesInFragmentStage: [4, 8],
  maxStorageTexturesInVertexStage: [0, 4, 8], maxUniformBuffersPerShaderStage: [12],
  maxStorageBuffersPerShaderStage: [8, 10, 16], maxStorageBuffersInFragmentStage: [4, 8, 10, 16],
  maxStorageBuffersInVertexStage: [0, 8, 10, 16], maxColorAttachmentBytesPerSample: [32, 64, 128],
  maxInterStageShaderVariables: [15, 16, 28], maxTextureDimension1D: [4096, 8192, 16384],
  maxTextureDimension2D: [4096, 8192, 16384], maxTextureDimension3D: [2048], maxTextureArrayLayers: [256, 2048],
  maxBindGroups: [4], maxBindGroupsPlusVertexBuffers: [24], maxBindingsPerBindGroup: [1000],
  maxUniformBufferBindingSize: [16384, 65536], minUniformBufferOffsetAlignment: [256],
  minStorageBufferOffsetAlignment: [256], maxVertexBuffers: [8], maxVertexAttributes: [16, 30],
  maxVertexBufferArrayStride: [2048], maxColorAttachments: [4, 8],
};

runTest('A04', async function () {
  const adapter = await navigator.gpu.requestAdapter();
  const limits = {};
  for (const name in adapter.limits) limits[name] = adapter.limits[name];   // copy every limit

  const rows = Object.keys(limits).sort().map(name => {
    const value = limits[name];
    let tier;
    if (!TIERS[name]) tier = '(not in tier table)';
    else tier = TIERS[name].includes(value) ? 'tier value (protected)' : 'OFF-TIER (real value leaks?)';
    return { limit: name, value: value, tier: tier };
  });
  show('adapter.limits', rows, ['limit', 'value', 'tier'], { highlight: r => r.tier.startsWith('OFF') });
  return { limits };
});
''')

page('A05', 'adapter_variants', 'requestAdapter() options', 'Low-power / high-performance / fallback / compatibility adapters', 'low',
'''
Calls <code>requestAdapter()</code> with different options (<code>powerPreference</code>, <code>forceFallbackAdapter</code>, <code>featureLevel</code>, <code>xrCompatible</code>) and compares the adapters. Laptops with two GPUs return different adapters for low-power and high-performance.
''',
'''
If the options give different GPUs, the page learns the machine has dual GPUs, or a software (fallback) GPU. On the Mate60 all options return the same adapter and the fallback adapter is <code>null</code>.
''',
r'''
runTest('A05', async function () {
  const variants = {
    default: undefined,
    lowPower: { powerPreference: 'low-power' },
    highPerf: { powerPreference: 'high-performance' },
    fallback: { forceFallbackAdapter: true },
    compat: { featureLevel: 'compatibility' },
    core: { featureLevel: 'core' },
    xr: { xrCompatible: true },
  };
  const result = {};
  const rows = [];
  let defaultFeatures = [];
  for (const name of Object.keys(variants)) {
    const adapter = await navigator.gpu.requestAdapter(variants[name]);
    if (!adapter) { result[name] = null; rows.push({ option: name, adapter: 'null (none)' }); continue; }
    const info = {};
    for (const k of Object.getOwnPropertyNames(GPUAdapterInfo.prototype))
      if (Object.getOwnPropertyDescriptor(GPUAdapterInfo.prototype, k).get) info[k] = adapter.info[k];
    const features = Array.from(adapter.features).sort();
    const limits = {};
    for (const k in adapter.limits) limits[k] = adapter.limits[k];
    if (name === 'default') defaultFeatures = features;
    const entry = {
      info,
      featuresHash: await sha256(stableStringify(features)),
      featureCount: features.length,
      limitsHash: await sha256(stableStringify(limits)),
      featuresNotInDefault: features.filter(f => !defaultFeatures.includes(f)),
      featuresMissingVsDefault: defaultFeatures.filter(f => !features.includes(f)),
    };
    if (adapter.featureLevel !== undefined) entry.featureLevel = adapter.featureLevel;
    result[name] = entry;
    rows.push({ option: name, adapter: info.vendor + ' / ' + info.architecture, features: entry.featureCount,
                featuresHash: entry.featuresHash, limitsHash: entry.limitsHash });
  }
  show('One row per requestAdapter() option', rows, ['option', 'adapter', 'features', 'featuresHash', 'limitsHash']);
  note('Same hashes in every row = the same GPU is returned whatever the page asks for.');
  return result;
});
''')

page('A06', 'device_max', 'Device with all features and max limits', 'What a GPUDevice reports when a page asks for everything', 'low',
'''
Creates a <code>GPUDevice</code> that asks for every feature and every limit at its maximum, and reads back <code>device.features</code>, <code>device.limits</code> and <code>device.adapterInfo</code>. Also creates a default device for comparison.
''',
'''
Mostly the same information as A03/A04, from a different object. It confirms the device does not expose more than the adapter does.
''',
r'''
runTest('A06', async function () {
  const adapter = await navigator.gpu.requestAdapter();
  const requiredFeatures = Array.from(adapter.features);          // ask for every feature
  const requiredLimits = {};
  for (const k in adapter.limits) requiredLimits[k] = adapter.limits[k];   // and every limit at max
  const device = await adapter.requestDevice({ requiredFeatures, requiredLimits });

  const limits = {};
  for (const k in device.limits) limits[k] = device.limits[k];
  const adapterInfo = {};
  if ('adapterInfo' in device) {
    for (const k of Object.getOwnPropertyNames(GPUAdapterInfo.prototype))
      if (Object.getOwnPropertyDescriptor(GPUAdapterInfo.prototype, k).get) adapterInfo[k] = device.adapterInfo[k];
  }
  const result = {
    features: Array.from(device.features).sort(),
    limits,
    adapterInfo: 'adapterInfo' in device ? adapterInfo : '__absent__',
    deviceGetters: Object.getOwnPropertyNames(GPUDevice.prototype).sort(),
  };
  // A default device (no features requested) for comparison
  const plain = await (await navigator.gpu.requestAdapter()).requestDevice();
  result.defaultDeviceFeatures = Array.from(plain.features).sort();
  result.defaultDeviceLimits = {};
  for (const k in plain.limits) result.defaultDeviceLimits[k] = plain.limits[k];

  show('device.features (max device)', result.features.map(f => ({ feature: f })));
  show('device.adapterInfo', adapterInfo);
  show('Limits: max device vs default device', Object.keys(limits).sort().map(k => ({
    limit: k, max: limits[k], default: result.defaultDeviceLimits[k] })), ['limit', 'max', 'default'],
    { highlight: r => r.max !== r.default });
  device.destroy();
  plain.destroy();
  return result;
});
''')

page('A07', 'subgroups', 'Subgroup sizes', 'subgroupMinSize / subgroupMaxSize and subgroup features', 'low',
'''
Reads the subgroup (SIMD width) information from <code>adapter.info</code>. A subgroup is the group of GPU threads that run in lock-step; its size is a hardware property.
''',
'''
On GPUs that support the <code>subgroups</code> feature the sizes (for example 16 or 32-64) reveal the GPU vendor family. On the Mate60 the feature is missing and both sizes are reported as 0.
''',
r'''
runTest('A07', async function () {
  const adapter = await navigator.gpu.requestAdapter();
  const info = adapter.info;
  const result = {
    subgroupMinSize: info.subgroupMinSize,
    subgroupMaxSize: info.subgroupMaxSize,
    subgroupMatrixConfigs: 'subgroupMatrixConfigs' in info ? Array.from(info.subgroupMatrixConfigs, c => JSON.parse(JSON.stringify(c))) : '__absent__',
    hasSubgroupsFeature: adapter.features.has('subgroups'),
    subgroupFeatures: Array.from(adapter.features).filter(f => f.includes('subgroup')).sort(),
  };
  show('Subgroup information', result);
  return result;
});
''')

page('A08', 'format_caps', 'Texture format capability matrix', 'Which of 82 texture formats work for sampling / rendering / storage / MSAA / blending', 'med',
'''
For each of 82 texture formats the page tries to create a texture with different usages (sample, render, storage, 4x MSAA, copy) and checks whether WebGPU reports a validation error. It also tests storage access modes, blending, MSAA resolve and filtering. This takes a few seconds.
''',
'''
The pattern of supported formats depends on the GPU and driver, and is more detailed than the feature list. It is not rounded, so it adds identifying detail.
''',
r'''
const FORMATS = [
  'r8unorm','r8snorm','r8uint','r8sint','r16uint','r16sint','r16float','r16unorm','r16snorm',
  'rg8unorm','rg8snorm','rg8uint','rg8sint','r32uint','r32sint','r32float','rg16uint','rg16sint',
  'rg16float','rg16unorm','rg16snorm','rgba8unorm','rgba8unorm-srgb','rgba8snorm','rgba8uint',
  'rgba8sint','bgra8unorm','bgra8unorm-srgb','rgb9e5ufloat','rgb10a2uint','rgb10a2unorm',
  'rg11b10ufloat','rg32uint','rg32sint','rg32float','rgba16uint','rgba16sint','rgba16float',
  'rgba16unorm','rgba16snorm','rgba32uint','rgba32sint','rgba32float',
  'stencil8','depth16unorm','depth24plus','depth24plus-stencil8','depth32float','depth32float-stencil8',
  'bc1-rgba-unorm','bc2-rgba-unorm','bc3-rgba-unorm','bc4-r-unorm','bc5-rg-unorm','bc6h-rgb-ufloat',
  'bc7-rgba-unorm',
  'etc2-rgb8unorm','etc2-rgb8a1unorm','etc2-rgba8unorm','eac-r11unorm','eac-r11snorm','eac-rg11unorm',
  'eac-rg11snorm',
  'astc-4x4-unorm','astc-5x4-unorm','astc-5x5-unorm','astc-6x5-unorm','astc-6x6-unorm','astc-8x5-unorm',
  'astc-8x6-unorm','astc-8x8-unorm','astc-10x5-unorm','astc-10x6-unorm','astc-10x8-unorm',
  'astc-10x10-unorm','astc-12x10-unorm','astc-12x12-unorm','astc-4x4-unorm-srgb',
  'r8unorm-srgb', 'r10x6bg10x6Biplanar420Unorm', 'r8bg8Biplanar420Unorm', 'rgba16norm-invalid',
];
const isFloatType = (f) => !/uint$|sint$/.test(f);

runTest('A08', async function () {
  const adapter = await navigator.gpu.requestAdapter();
  const device = await adapter.requestDevice({ requiredFeatures: Array.from(adapter.features) });
  const U = GPUTextureUsage;
  const S = 120;   // size divisible by every compressed block size

  // true if createTexture() works without a validation error
  async function canCreate(format, usage, extra) {
    const err = await catchGpuError(device, () => {
      device.createTexture(Object.assign({ size: [S, S], format, usage }, extra || {})).destroy();
    });
    return !err;
  }
  const blendShader = device.createShaderModule({ code: `
    @vertex fn vs() -> @builtin(position) vec4f { return vec4f(0.0); }
    @fragment fn fs() -> @location(0) vec4f { return vec4f(1.0); }` });

  const matrix = {};
  for (const format of FORMATS) {
    const r = {};
    r.sampled = await canCreate(format, U.TEXTURE_BINDING | U.COPY_DST);
    if (!r.sampled) { matrix[format] = { supported: false }; continue; }
    r.render = await canCreate(format, U.RENDER_ATTACHMENT);
    r.storage = await canCreate(format, U.STORAGE_BINDING);
    r.msaa4 = r.render ? await canCreate(format, U.RENDER_ATTACHMENT, { sampleCount: 4 }) : false;
    r.copySrc = await canCreate(format, U.COPY_SRC);
    for (const access of ['read-only', 'read-write']) {
      const err = await catchGpuError(device, () => device.createBindGroupLayout({ entries: [
        { binding: 0, visibility: GPUShaderStage.COMPUTE, storageTexture: { format, access } }] }));
      r['storage_' + access] = !err;
    }
    if (r.render && !/depth|stencil/.test(format) && isFloatType(format)) {
      const err = await catchGpuError(device, () => device.createRenderPipeline({ layout: 'auto',
        vertex: { module: blendShader }, fragment: { module: blendShader, targets: [{ format, blend: {
          color: { srcFactor: 'src-alpha', dstFactor: 'one-minus-src-alpha' },
          alpha: { srcFactor: 'one', dstFactor: 'zero' } } }] } }));
      r.blendable = !err;
      r.resolve = false;
      if (r.msaa4) {
        const err2 = await catchGpuError(device, () => {
          const ms = device.createTexture({ size: [4, 4], format, usage: U.RENDER_ATTACHMENT, sampleCount: 4 });
          const rs = device.createTexture({ size: [4, 4], format, usage: U.RENDER_ATTACHMENT });
          const enc = device.createCommandEncoder();
          enc.beginRenderPass({ colorAttachments: [{ view: ms.createView(), resolveTarget: rs.createView(),
                                                     loadOp: 'clear', storeOp: 'discard' }] }).end();
          enc.finish();
        });
        r.resolve = !err2;
      }
    }
    if (isFloatType(format) && !/depth|stencil/.test(format)) {
      const err = await catchGpuError(device, () => {
        const t = device.createTexture({ size: [S, S], format, usage: U.TEXTURE_BINDING });
        const bgl = device.createBindGroupLayout({ entries: [
          { binding: 0, visibility: GPUShaderStage.FRAGMENT, texture: { sampleType: 'float' } }] });
        device.createBindGroup({ layout: bgl, entries: [{ binding: 0, resource: t.createView() }] });
      });
      r.filterable = !err;
    }
    matrix[format] = Object.assign({ supported: true }, r);
  }
  device.destroy();

  const yn = (v) => v === undefined ? '' : (v ? 'yes' : '-');
  show('Format support (yes = works, - = not supported)', FORMATS.map(f => {
    const m = matrix[f];
    return { format: f, supported: yn(m.supported), sampled: yn(m.sampled), render: yn(m.render), storage: yn(m.storage),
             'rw storage': yn(m['storage_read-write']), msaa4: yn(m.msaa4), resolve: yn(m.resolve),
             blend: yn(m.blendable), filter: yn(m.filterable) };
  }), null, { highlight: r => r.supported === '-' });
  note('Yellow = format not usable on this GPU/browser.');
  return { matrix };
});
''')

page('A09', 'canvas_config', 'Canvas configuration options', 'Which canvas formats / alpha modes / color spaces / HDR modes are accepted', 'low',
'''
Tries <code>context.configure()</code> on a WebGPU canvas with 40 combinations of format, alpha mode, color space (sRGB / Display-P3) and tone mapping (standard / extended HDR). Also reads the display's color-gamut and HDR media queries.
''',
'''
The accepted combinations and the media queries reveal the display type (P3 / HDR screen) and browser version.
''',
r'''
runTest('A09', async function () {
  const { device } = await getDevice();
  const canvas = document.createElement('canvas');
  canvas.width = canvas.height = 16;
  output().appendChild(canvas);
  const ctx = canvas.getContext('webgpu');

  const configs = {};
  const rows = [];
  for (const format of ['bgra8unorm', 'rgba8unorm', 'rgba16float', 'rgba8unorm-srgb', 'rgb10a2unorm']) {
    for (const alphaMode of ['opaque', 'premultiplied']) {
      for (const colorSpace of ['srgb', 'display-p3']) {
        for (const mode of ['standard', 'extended']) {
          const key = format + '|' + alphaMode + '|' + colorSpace + '|' + mode;
          try {
            device.pushErrorScope('validation');
            ctx.configure({ device, format, alphaMode, colorSpace, toneMapping: { mode } });
            const tex = ctx.getCurrentTexture();
            const err = await device.popErrorScope();
            const cfg = typeof ctx.getConfiguration === 'function' ? ctx.getConfiguration() : null;
            configs[key] = { ok: !err, err: err && err.message.slice(0, 120), texFormat: tex.format, texUsage: tex.usage,
              cfg: cfg && { format: cfg.format, alphaMode: cfg.alphaMode, colorSpace: cfg.colorSpace,
                            toneMapping: cfg.toneMapping && cfg.toneMapping.mode, usage: cfg.usage } };
            ctx.unconfigure();
          } catch (e) {
            configs[key] = { ok: false, thrown: e.name + ': ' + e.message.slice(0, 160) };
          }
          rows.push({ format, alphaMode, colorSpace, toneMapping: mode, accepted: configs[key].ok ? 'yes' : 'NO' });
        }
      }
    }
  }
  show('context.configure() combinations', rows, null, { highlight: r => r.accepted === 'NO' });
  const media = {
    p3: matchMedia('(color-gamut: p3)').matches, rec2020: matchMedia('(color-gamut: rec2020)').matches,
    hdr: matchMedia('(dynamic-range: high)').matches, videoHdr: matchMedia('(video-dynamic-range: high)').matches,
  };
  show('Display media queries', media);
  return { configs, hasGetConfiguration: typeof ctx.getConfiguration === 'function', media };
});
''')
