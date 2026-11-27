from gen_common import page

page('C01', 'timestamp_query', 'GPU timestamp resolution', 'timestamp-query: are GPU timers rounded (quantized)?', 'ok',
'''
Uses the <code>timestamp-query</code> feature to record GPU timestamps at the start and end of 48 compute passes, then looks at the raw numbers. If Chromium's protection is active, every timestamp is a multiple of 65 536 ns (the lowest 16 bits are always 0), so durations come in steps of about 65 µs.
''',
'''
Precise GPU timers enable timing attacks and microarchitecture fingerprinting (see C04). <b>PASS</b> here means the timers are rounded. The histogram shows the durations that were actually measured: only multiples of 65 536 ns.
''',
r'''
const WORK = `
@group(0) @binding(0) var<storage, read_write> o: array<f32>;
@compute @workgroup_size(64) fn main(@builtin(global_invocation_id) g: vec3u) {
  var x = f32(g.x);
  for (var k = 0u; k < 512u; k++) { x = fma(x, 1.00001, 0.5); }
  o[g.x % 4096u] = x;
}`;

runTest('C01', async function () {
  const { adapter, device, features } = await getDevice(['timestamp-query']);
  const result = { adapterHasTimestampQuery: adapter.features.has('timestamp-query'),
                   insidePasses: adapter.features.has('chromium-experimental-timestamp-query-inside-passes') };
  if (!features.includes('timestamp-query')) {
    note('timestamp-query is not available.');
    device.destroy();
    return Object.assign(result, { supported: false });
  }
  const K = 48;   // number of compute passes
  const querySet = device.createQuerySet({ type: 'timestamp', count: 2 * K });
  const resolveBuf = device.createBuffer({ size: 16 * K, usage: GPUBufferUsage.QUERY_RESOLVE | GPUBufferUsage.COPY_SRC });
  const workBuf = device.createBuffer({ size: 4096 * 4, usage: GPUBufferUsage.STORAGE });
  const pipeline = device.createComputePipeline({ layout: 'auto', compute: { module: device.createShaderModule({ code: WORK }), entryPoint: 'main' } });
  const bindGroup = device.createBindGroup({ layout: pipeline.getBindGroupLayout(0), entries: [{ binding: 0, resource: { buffer: workBuf } }] });

  const enc = device.createCommandEncoder();
  for (let k = 0; k < K; k++) {
    // GPU writes a timestamp at the beginning and the end of this pass
    const pass = enc.beginComputePass({ timestampWrites: { querySet, beginningOfPassWriteIndex: 2 * k, endOfPassWriteIndex: 2 * k + 1 } });
    pass.setPipeline(pipeline); pass.setBindGroup(0, bindGroup);
    pass.dispatchWorkgroups(1 + (k % 12) * 8);    // different amounts of work
    pass.end();
  }
  enc.resolveQuerySet(querySet, 0, 2 * K, resolveBuf, 0);
  device.queue.submit([enc.finish()]);
  const ts = new BigUint64Array(await readBuffer(device, resolveBuf, 16 * K));   // nanoseconds, 64-bit

  // How many low bits are always zero? (16 => rounded to 65536 ns)
  const trailingZeros = (v) => { if (v === 0n) return 64; let n = 0; while ((v & 1n) === 0n) { v >>= 1n; n++; } return n; };
  let minTz = 64, allZero = true, monotonic = true;
  const deltas = [];
  for (let k = 0; k < K; k++) {
    const begin = ts[2 * k], end = ts[2 * k + 1];
    if (begin !== 0n || end !== 0n) allZero = false;
    if (begin !== 0n) minTz = Math.min(minTz, trailingZeros(begin));
    if (end !== 0n) minTz = Math.min(minTz, trailingZeros(end));
    if (k && begin < ts[2 * k - 2]) monotonic = false;
    deltas.push(Number(end - begin));
  }
  Object.assign(result, { supported: true, allZero, monotonic, minTrailingZeroBits: minTz,
                          quantizedTo65536ns: minTz >= 16, effectiveResolutionNs: minTz < 64 ? 2 ** minTz : null });
  show('Timestamp resolution', result);
  // Histogram of measured pass durations
  const counts = {};
  for (const d of deltas) counts[d] = (counts[d] || 0) + 1;
  const keys = Object.keys(counts).map(Number).sort((a, b) => a - b);
  showBars('Measured pass durations (ns) -> how often', keys, keys.map(k => counts[k]));
  show('First 3 raw timestamps (ns)', Array.from(ts.subarray(0, 6), (v, i) => ({ index: i, value: v.toString(), 'low 16 bits': Number(v & 0xFFFFn) })));
  device.destroy();
  return result;
});
''')

page('C02', 'timer_resolution', 'performance.now() and onSubmittedWorkDone timing', 'JavaScript timer resolution and GPU round-trip latency', 'ok',
'''
Measures the smallest step of <code>performance.now()</code> and how long <code>queue.onSubmittedWorkDone()</code> takes for empty and busy GPU submissions. Pages use this as a fallback timer when GPU timestamps are rounded.
''',
'''
If the browser allowed microsecond <code>performance.now()</code>, pages could time GPU work precisely. On the Mate60 the step is 100 µs (protected), because the page is not cross-origin isolated.
''',
r'''
const WORK = `
@group(0) @binding(0) var<storage, read_write> o: array<f32>;
@compute @workgroup_size(64) fn main(@builtin(global_invocation_id) g: vec3u) {
  var x = f32(g.x);
  for (var k = 0u; k < 2048u; k++) { x = fma(x, 1.00001, 0.5); }
  o[g.x] = x;
}`;

runTest('C02', async function () {
  // 1. Smallest observable step of performance.now()
  const steps = [];
  let last = performance.now();
  const end = last + 200;
  while (steps.length < 5000 && performance.now() < end) {
    const t = performance.now();
    if (t !== last) { steps.push(t - last); last = t; }
  }
  const minStep = Math.min(...steps);
  const result = { crossOriginIsolated: self.crossOriginIsolated, perfNowMinStepUs: +(minStep * 1000).toFixed(1),
                   perfNowJittered: new Set(steps.map(d => d.toFixed(4))).size > 3 };
  show('performance.now()', result);

  // 2. Round-trip time of an empty submit
  const { device } = await getDevice();
  const empty = [];
  for (let i = 0; i < 40; i++) {
    const t0 = performance.now();
    device.queue.submit([]);
    await device.queue.onSubmittedWorkDone();
    empty.push(performance.now() - t0);
  }
  // 3. Round-trip time of a busy submit
  const buf = device.createBuffer({ size: 64 * 1024 * 4, usage: GPUBufferUsage.STORAGE });
  const pipeline = device.createComputePipeline({ layout: 'auto', compute: { module: device.createShaderModule({ code: WORK }), entryPoint: 'main' } });
  const bindGroup = device.createBindGroup({ layout: pipeline.getBindGroupLayout(0), entries: [{ binding: 0, resource: { buffer: buf } }] });
  const busy = [];
  for (let i = 0; i < 30; i++) {
    const enc = device.createCommandEncoder();
    const p = enc.beginComputePass(); p.setPipeline(pipeline); p.setBindGroup(0, bindGroup); p.dispatchWorkgroups(1024); p.end();
    const t0 = performance.now();
    device.queue.submit([enc.finish()]);
    await device.queue.onSubmittedWorkDone();
    busy.push(performance.now() - t0);
  }
  show('GPU round-trip times (ms)', [Object.assign({ what: 'empty submit' }, stats(empty)), Object.assign({ what: '1024 workgroups' }, stats(busy))]);
  device.destroy();
  return result;
});
''')

page('C03', 'wg_scheduling', 'Workgroup scheduling and GPU size', 'How many workgroups run at the same time, and in what order', 'med',
'''
Dispatches 1024 workgroups. Each workgroup takes a "ticket" from an atomic counter when it starts (dispatch order) and increments an "active" counter while it runs. The maximum of the active counter is how many workgroups the GPU runs <b>at the same time</b>. This is repeated 5 times for 3 workgroup sizes.
''',
'''
The number of simultaneously running workgroups depends on the number of GPU cores and their size, so it reveals the hardware configuration even though the GPU name is hidden. On the Mate60: 128 workgroups of 32/64 threads, or 64 of 256 threads.
''',
r'''
const CODE = (wg, iter) => `
@group(0) @binding(0) var<storage, read_write> C: array<atomic<u32>, 4>;   // 0 = ticket, 1 = active, 2 = max active
@group(0) @binding(1) var<storage, read_write> T: array<u32>;              // ticket of each workgroup
@group(0) @binding(2) var<storage, read_write> D: array<f32>;              // dummy output
var<workgroup> wt: u32;
@compute @workgroup_size(${wg}) fn main(@builtin(workgroup_id) w: vec3u, @builtin(local_invocation_index) li: u32) {
  if (li == 0u) {
    wt = atomicAdd(&C[0], 1u);
    let a = atomicAdd(&C[1], 1u) + 1u;
    atomicMax(&C[2], a);
  }
  workgroupBarrier();
  var x = f32(li) * 0.001;
  for (var k = 0u; k < ${iter}u; k++) { x = fma(x, 1.0001, 0.0001); }   // keep the core busy
  workgroupBarrier();
  if (li == 0u) { atomicSub(&C[1], 1u); T[w.x] = wt; }
  D[w.x * ${wg}u + li] = x;
}`;

runTest('C03', async function () {
  const { device } = await getDevice();
  const NWG = 1024;
  const result = {};
  const rows = [];
  for (const wg of [32, 64, 256]) {
    const maxes = [], inOrder = [];
    for (let trial = 0; trial < 5; trial++) {
      const C = storageBuffer(device, 16), T = storageBuffer(device, NWG * 4), D = storageBuffer(device, NWG * wg * 4);
      await runCompute(device, CODE(wg, 4000), [C, T, D], NWG);
      const c = new Uint32Array(await readBuffer(device, C, 16));
      const t = new Uint32Array(await readBuffer(device, T, NWG * 4));
      maxes.push(c[2]);
      let same = 0;
      for (let i = 0; i < NWG; i++) if (t[i] === i) same++;
      inOrder.push(same / NWG);
      if (trial === 0) note('Workgroup size ' + wg + ': first 24 tickets (start order) = ' + Array.from(t.subarray(0, 24)).join(','));
    }
    const median = maxes.slice().sort((a, b) => a - b)[2];
    const inOrderMedian = inOrder.slice().sort((a, b) => a - b)[2];
    result['wg' + wg] = { maxConcurrentMedian: median, inOrderFractionRounded: +inOrderMedian.toFixed(2) };
    rows.push({ 'workgroup size': wg, 'max at the same time (5 trials)': maxes.join(', '), median,
                'threads at once': median * wg, 'in dispatch order': inOrderMedian.toFixed(2) });
  }
  show('Concurrently running workgroups', rows);
  device.destroy();
  return result;
});
''')

page('C04', 'drawnapart_lite', 'GPU core timing signature (DrawnApart-style)', 'Per-workgroup timing pattern measured with an atomic-counter clock', 'high',
'''
Workgroup 0 acts as a <b>clock</b>: it keeps incrementing an atomic counter. 63 other workgroups do the same amount of work and record the clock value when they start and finish. Their durations should all be equal; on real hardware some GPU cores are slightly faster or slower. The bar chart shows each workgroup's duration relative to the average. Run the test several times, or reload: the shape stays the same.
''',
'''
This per-core speed pattern is the timing <b>signature</b>. It works although Chrome rounds its timers, because the clock is built inside the GPU. The DrawnApart research (2022) showed such patterns can differ between two units of the same phone model. On the Mate60 the pattern repeats with correlation r ≈ 0.98–0.999 across runs and browser restarts.
''',
r'''
const NW = 64;
const CODE = `
@group(0) @binding(0) var<storage, read_write> C: array<atomic<u32>, 4>;
@group(0) @binding(1) var<storage, read_write> R: array<u32>;
@group(0) @binding(2) var<storage, read_write> D: array<f32>;
@compute @workgroup_size(64) fn main(@builtin(workgroup_id) w: vec3u, @builtin(local_invocation_index) li: u32) {
  if (w.x == 0u) {                               // workgroup 0 = the clock
    for (var k = 0u; k < 6000u; k++) { atomicAdd(&C[0], 1u); }
    return;
  }
  var t0 = 0u;
  if (li == 0u) { t0 = atomicLoad(&C[0]); }       // start time
  var x = f32(li + w.x);
  for (var k = 0u; k < 3000u; k++) { x = sin(x) * 1.0001 + 0.37; }   // fixed amount of work
  D[w.x * 64u + li] = x;
  workgroupBarrier();
  if (li == 0u) { let t1 = atomicLoad(&C[0]); R[w.x * 2u] = t0; R[w.x * 2u + 1u] = t1; }   // end time
}`;

function correlation(a, b) {
  const ma = a.reduce((s, v) => s + v, 0) / a.length, mb = b.reduce((s, v) => s + v, 0) / b.length;
  let n = 0, da = 0, db = 0;
  for (let i = 0; i < a.length; i++) { n += (a[i] - ma) * (b[i] - mb); da += (a[i] - ma) ** 2; db += (b[i] - mb) ** 2; }
  return da && db ? n / Math.sqrt(da * db) : 0;
}

runTest('C04', async function () {
  const { device } = await getDevice();
  const trials = 10, profiles = [];
  let advancing = 0;
  for (let t = 0; t < trials; t++) {
    const C = storageBuffer(device, 16), R = storageBuffer(device, NW * 8), D = storageBuffer(device, NW * 64 * 4);
    await runCompute(device, CODE, [C, R, D], NW);
    const r = new Uint32Array(await readBuffer(device, R, NW * 8));
    const durations = [];
    for (let w = 1; w < NW; w++) { const d = r[w * 2 + 1] - r[w * 2]; durations.push(d); if (d > 0) advancing++; }
    profiles.push(durations);
  }
  // average profile over the trials, divided by its mean (1.00 = average speed)
  const mean = profiles[0].map((_, i) => profiles.reduce((s, p) => s + p[i], 0) / trials);
  const mu = mean.reduce((s, v) => s + v, 0) / mean.length || 1;
  const normalized = mean.map(v => +(v / mu).toFixed(3));
  showBars('Duration of each workgroup relative to average (the "signature")', normalized.map((_, i) => i + 1), normalized, true);
  note('Bars are zoomed: the shortest bar is the fastest workgroup, the longest the slowest. The numbers are the real ratios (1.00 = average).');

  // Compare this run with the previous run in this browser (saved in localStorage)
  let previous = null;
  try { previous = JSON.parse(localStorage.getItem('C04_profile') || 'null'); } catch (e) {}
  const half1 = profiles[0].map((_, i) => profiles.slice(0, 5).reduce((s, p) => s + p[i], 0));
  const half2 = profiles[0].map((_, i) => profiles.slice(5).reduce((s, p) => s + p[i], 0));
  const summary = { 'clock advanced during work': advancing > trials * (NW - 1) * 0.5,
                    'split-half correlation (this run)': +correlation(half1, half2).toFixed(3) };
  if (previous && previous.length === normalized.length) summary['correlation with previous run'] = +correlation(previous, normalized).toFixed(3);
  else summary['correlation with previous run'] = 'run the test again (or reload) to compare';
  try { localStorage.setItem('C04_profile', JSON.stringify(normalized)); } catch (e) {}
  show('Is the pattern repeatable? (1.0 = identical shape)', summary);
  device.destroy();
  return { clockAdvancesDuringWork: summary['clock advanced during work'], normalizedProfile: normalized };
});
''')

page('C05', 'pipeline_timing', 'Shader compile timing (cache)', 'A shader compiled before compiles much faster', 'med',
'''
Compiles one FIXED shader (the same text every time) and several NOVEL shaders (with a random number inside, so never compiled before) and measures how long <code>createComputePipelineAsync()</code> takes. If the fixed shader is much faster on its first compile in this page, it came from a <b>persistent shader cache</b> filled by an earlier visit.
''',
'''
The first time you open this page the fixed shader is slow; on later visits (even after restarting the browser) it is fast. A site can use this to recognise a returning visitor without cookies. See C07 for the full experiment.
''',
r'''
const body = (c) => `
@group(0) @binding(0) var<storage, read_write> o: array<f32>;
@compute @workgroup_size(64) fn main(@builtin(global_invocation_id) g: vec3u) {
  var x = f32(g.x) * ${c};
  for (var k = 0u; k < 64u; k++) { x = sin(x) * cos(x + ${c}) + exp2(-abs(x)); }
  o[g.x] = x;
}`;

async function timeCompile(device, code) {
  const t0 = performance.now();
  const module = device.createShaderModule({ code });
  await device.createComputePipelineAsync({ layout: 'auto', compute: { module, entryPoint: 'main' } });
  return performance.now() - t0;
}

runTest('C05', async function () {
  const { device } = await getDevice();
  const FIXED = body('1.2345678');   // same text on every visit
  const fixedFirst = await timeCompile(device, FIXED);
  const fixedRepeat = [];
  for (let i = 0; i < 5; i++) fixedRepeat.push(await timeCompile(device, FIXED));
  const novel = [];
  for (let i = 0; i < 5; i++) novel.push(await timeCompile(device, body((Math.random() * 1000 + 1).toFixed(7))));
  const novelMedian = stats(novel).median;
  const info = { 'fixed shader, first compile (ms)': +fixedFirst.toFixed(1),
                 'fixed shader, repeated (median ms)': stats(fixedRepeat).median,
                 'novel shaders (median ms)': novelMedian,
                 'ratio first/novel': +(fixedFirst / novelMedian).toFixed(2),
                 'came from persistent cache?': fixedFirst < 0.5 * novelMedian ? 'YES (seen before)' : 'no (cold)' };
  show('Compile times', info);
  note('Reload the page or restart the browser and run again: the first compile of the fixed shader becomes fast.');
  device.destroy();
  return {};
});
''')

page('C06', 'throughput', 'GPU performance class', 'Buffer copy bandwidth and FMA compute throughput', 'low',
'''
Copies a 32 MB buffer 8 times and runs a heavy multiply-add compute shader 6 times, timing both with <code>performance.now()</code> and <code>onSubmittedWorkDone()</code>. The results are rounded to the nearest power of two (a "class").
''',
'''
Performance numbers vary from run to run, but the rough class (GB/s, GFLOPS) separates low-end, mid-range and flagship GPUs.
''',
r'''
const FMA = `
@group(0) @binding(0) var<storage, read_write> o: array<vec4f>;
@compute @workgroup_size(64) fn main(@builtin(global_invocation_id) g: vec3u) {
  var a = vec4f(f32(g.x) * 1e-6); let b = vec4f(1.000001); let c = vec4f(1e-7);
  for (var k = 0u; k < 1024u; k++) { a = fma(a, b, c); a = fma(a, b, c); a = fma(a, b, c); a = fma(a, b, c); }
  o[g.x] = a;
}`;

runTest('C06', async function () {
  const { device } = await getDevice();
  const SIZE = 32 * 1024 * 1024;
  const src = device.createBuffer({ size: SIZE, usage: GPUBufferUsage.COPY_SRC });
  const dst = device.createBuffer({ size: SIZE, usage: GPUBufferUsage.COPY_DST });
  const bandwidth = [];
  for (let i = 0; i < 8; i++) {
    const enc = device.createCommandEncoder();
    enc.copyBufferToBuffer(src, 0, dst, 0, SIZE);
    const t0 = performance.now();
    device.queue.submit([enc.finish()]);
    await device.queue.onSubmittedWorkDone();
    bandwidth.push(SIZE / ((performance.now() - t0) / 1000) / 1e9);   // GB/s
  }
  const WG = 2048;
  const out = device.createBuffer({ size: WG * 64 * 16, usage: GPUBufferUsage.STORAGE });
  const pipeline = device.createComputePipeline({ layout: 'auto', compute: { module: device.createShaderModule({ code: FMA }), entryPoint: 'main' } });
  const bindGroup = device.createBindGroup({ layout: pipeline.getBindGroupLayout(0), entries: [{ binding: 0, resource: { buffer: out } }] });
  const gflops = [];
  for (let i = 0; i < 6; i++) {
    const enc = device.createCommandEncoder();
    const p = enc.beginComputePass(); p.setPipeline(pipeline); p.setBindGroup(0, bindGroup); p.dispatchWorkgroups(WG); p.end();
    const t0 = performance.now();
    device.queue.submit([enc.finish()]);
    await device.queue.onSubmittedWorkDone();
    gflops.push(WG * 64 * 1024 * 4 * 4 * 2 / ((performance.now() - t0) / 1000) / 1e9);
  }
  device.destroy();
  const bw = stats(bandwidth).median, gf = stats(gflops.slice(1)).median;
  const result = { bandwidthClassGBs: 2 ** Math.round(Math.log2(bw)), gflopsClass: 2 ** Math.round(Math.log2(gf)) };
  show('Measured', [Object.assign({ what: 'copy bandwidth GB/s' }, stats(bandwidth)), Object.assign({ what: 'FMA GFLOPS' }, stats(gflops))]);
  show('Rounded performance class', result);
  return result;
});
''')

page('C07', 'cache_partition', 'Shader cache: returning-visitor test (interactive)', 'Compile a "salted" shader, then reload / restart / change site and compare', 'med',
'''
This is the full "recognise returning visitors" experiment, done by hand. The page compiles a shader whose text depends on the <b>salt</b> in the box, and compares the compile time with brand-new shaders. A ratio well below 0.5 means "cache hit": this browser compiled exactly this shader before.
''',
'''
Steps:
1) Press <b>New salt</b>, then <b>Run test</b>: expect "cold" (ratio around 1).
2) Run it again, or reload the page: expect "HIT".
3) Close and restart the browser, open this page, run: still "HIT", so the cache survives a restart.
4) Open the same page from another origin (for example <code>http://localhost:8791/manual/C07_cache_partition.html</code> instead of <code>127.0.0.1</code>) with the same salt typed into the box: "cold", so each site has its own cache.
''',
r'''
const body = (c) => `
@group(0) @binding(0) var<storage, read_write> o: array<f32>;
@compute @workgroup_size(64) fn main(@builtin(global_invocation_id) g: vec3u) {
  var x = f32(g.x) * ${c};
  for (var k = 0u; k < 64u; k++) { x = sin(x) * cos(x + ${c}) + exp2(-abs(x)) * tanh(x * ${c}); }
  o[g.x] = x;
}`;

async function timeCompile(device, code) {
  const t0 = performance.now();
  await device.createComputePipelineAsync({ layout: 'auto', compute: { module: device.createShaderModule({ code }), entryPoint: 'main' } });
  return performance.now() - t0;
}

// The salt box: remembered in localStorage so a reload/restart keeps it.
const saltBox = document.getElementById('salt');
try { saltBox.value = localStorage.getItem('C07_salt') || saltBox.value; } catch (e) {}
saltBox.addEventListener('change', () => { try { localStorage.setItem('C07_salt', saltBox.value); } catch (e) {} });
document.getElementById('newsalt').addEventListener('click', () => {
  saltBox.value = Math.random().toString(36).slice(2, 10);
  try { localStorage.setItem('C07_salt', saltBox.value); } catch (e) {}
});

runTest('C07', async function () {
  const salt = saltBox.value || '0';
  const constant = (1 + (parseInt(salt, 36) % 100000) / 7919).toFixed(9);   // the salt becomes a number in the shader
  const { device } = await getDevice();
  await timeCompile(device, body((Math.random() * 10 + 3).toFixed(9)));     // warm up the compiler first
  const probe = await timeCompile(device, body(constant));
  const novel = [];
  for (let i = 0; i < 4; i++) novel.push(await timeCompile(device, body((Math.random() * 10 + 3).toFixed(9))));
  const novelMedian = stats(novel).median;
  const ratio = probe / novelMedian;
  const result = { origin: location.origin, salt, probeMs: +probe.toFixed(2), novelMedianMs: novelMedian,
                   ratio: +ratio.toFixed(3), verdict: ratio < 0.5 ? 'HIT - compiled here before' : 'cold - never compiled on this origin' };
  show('Result', result, null, { highlight: r => r.name === 'verdict' });
  device.destroy();
  return result;
});
''',
extra='''<section>
<h2>Salt</h2>
<p><label>Salt: <input id="salt" value="demo1234" size="12"></label> <button id="newsalt" class="small">New salt</button></p>
</section>
''')
