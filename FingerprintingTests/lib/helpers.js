// helpers.js - small shared helpers for the manual WebGPU fingerprinting pages.
//
// This is a plain (classic) script, not an ES module, so the pages also work when
// opened straight from disk (file://). Everything here is "plumbing": showing
// tables, hashing, reading GPU buffers back. The interesting WebGPU calls are
// in each test page itself.
//
// Page contract (see any test page):
//   <button id="run">, <div id="output">, <div id="mate60">
//   <script class="test"> runTest('A01', async function () { ...; return result; }); </script>

'use strict';

// ---------------------------------------------------------------------------
// 1. Showing things on the page
// ---------------------------------------------------------------------------

// Turns any value into short readable text for a table cell.
function toText(v) {
  if (v === undefined) return 'undefined';
  if (v === null) return 'null';
  if (typeof v === 'number') {
    if (Number.isNaN(v)) return 'NaN';
    if (Object.is(v, -0)) return '-0';
    return String(v);
  }
  if (typeof v === 'string') return v === '' ? '"" (empty string)' : v;
  if (typeof v === 'boolean' || typeof v === 'bigint') return String(v);
  return JSON.stringify(v, (k, x) => (typeof x === 'bigint' ? x.toString() : x));
}

function el(tag, attrs, text) {
  const e = document.createElement(tag);
  if (attrs) for (const k in attrs) e.setAttribute(k, attrs[k]);
  if (text !== undefined) e.textContent = text;
  return e;
}

function output() { return document.getElementById('output'); }

// Adds a heading + paragraph to the output area.
function note(text, cls) {
  output().appendChild(el('p', { class: cls || 'note' }, text));
}

// show('Adapter info', {vendor: 'huawei', ...})            -> 2-column table
// show('Limits', [{name:'a', value:1}, ...], ['name','value']) -> table with given columns
// Options: {highlight: (row) => true/false} marks rows in yellow.
function show(title, data, columns, options) {
  const box = el('div', { class: 'block' });
  if (title) box.appendChild(el('h3', null, title));
  const table = el('table');
  let rows;
  if (Array.isArray(data)) {
    rows = data;
    columns = columns || Object.keys(rows[0] || {});
  } else {
    rows = Object.keys(data).map((k) => ({ name: k, value: data[k] }));
    columns = columns || ['name', 'value'];
  }
  const head = el('tr');
  columns.forEach((c) => head.appendChild(el('th', null, c)));
  table.appendChild(head);
  for (const r of rows) {
    const tr = el('tr');
    if (options && options.highlight && options.highlight(r)) tr.className = 'hl';
    columns.forEach((c) => tr.appendChild(el('td', null, toText(r[c]))));
    table.appendChild(tr);
  }
  const wrap = el('div', { class: 'scroll' });
  wrap.appendChild(table);
  box.appendChild(wrap);
  output().appendChild(box);
}

// Shows RGBA8 pixel bytes as a visible (enlarged) image.
function showImage(title, rgbaBytes, width, height, scale) {
  scale = scale || 4;
  const box = el('div', { class: 'block' });
  box.appendChild(el('h3', null, title));
  const c = el('canvas');
  c.width = width; c.height = height;
  c.style.width = width * scale + 'px';
  c.style.height = height * scale + 'px';
  c.style.imageRendering = 'pixelated';
  const ctx = c.getContext('2d');
  const img = ctx.createImageData(width, height);
  img.data.set(new Uint8Array(rgbaBytes).subarray(0, width * height * 4));
  ctx.putImageData(img, 0, 0);
  box.appendChild(c);
  output().appendChild(box);
}

// Simple horizontal bar chart: values -> rows of bars.
// zoom = true: the bars span min..max of the values, so small differences become visible.
function showBars(title, labels, values, zoom) {
  const box = el('div', { class: 'block' });
  box.appendChild(el('h3', null, title));
  const max = Math.max(...values.map(Math.abs)) || 1;
  const lo = Math.min(...values), hi = Math.max(...values);
  const chart = el('div', { class: 'bars' });
  values.forEach((v, i) => {
    const row = el('div', { class: 'bar-row' });
    row.appendChild(el('span', { class: 'bar-label' }, String(labels[i])));
    const bar = el('span', { class: 'bar' });
    const frac = zoom ? (hi > lo ? (v - lo) / (hi - lo) : 1) * 0.95 + 0.05 : Math.abs(v) / max;
    bar.style.width = Math.max(1, frac * 100) + '%';
    row.appendChild(bar);
    row.appendChild(el('span', { class: 'bar-value' }, toText(v)));
    chart.appendChild(row);
  });
  box.appendChild(chart);
  output().appendChild(box);
}

function showError(e) {
  output().appendChild(el('pre', { class: 'error' }, 'ERROR: ' + (e && e.stack ? e.stack : e)));
}

// ---------------------------------------------------------------------------
// 2. Hashing and comparing
// ---------------------------------------------------------------------------

// Same JSON normalisation as the automated suite (tests/lib/common.js), so a
// hash computed here equals the hash in results/default/run1/<ID>.json.
function stableStringify(v) {
  const norm = (x) => {
    if (x === undefined) return '__undefined__';
    if (typeof x === 'bigint') return x.toString() + 'n';
    if (typeof x === 'number') {
      if (Number.isNaN(x)) return '__NaN__';
      if (!Number.isFinite(x)) return x > 0 ? '__Inf__' : '__-Inf__';
      if (Object.is(x, -0)) return '__-0__';
      return x;
    }
    if (x === null || typeof x !== 'object') return x;
    if (Array.isArray(x) || ArrayBuffer.isView(x)) return Array.from(x, norm);
    const o = {};
    for (const k of Object.keys(x).sort()) o[k] = norm(x[k]);
    return o;
  };
  return JSON.stringify(norm(v));
}

// SHA-256 of a string / ArrayBuffer / typed array. Returns the first 16 hex chars
// (this is what the report calls "the hash").
async function sha256(data) {
  let bytes;
  if (typeof data === 'string') bytes = new TextEncoder().encode(data);
  else if (data instanceof ArrayBuffer) bytes = new Uint8Array(data);
  else bytes = new Uint8Array(data.buffer, data.byteOffset, data.byteLength);
  const digest = await crypto.subtle.digest('SHA-256', bytes);
  return Array.from(new Uint8Array(digest)).map((b) => b.toString(16).padStart(2, '0')).join('').slice(0, 16);
}

// Deterministic random numbers (same seed -> same numbers on every device).
function rng(seed) {
  let a = seed >>> 0;
  return function () {
    a = (a + 0x6D2B79F5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

// ---------------------------------------------------------------------------
// 3. WebGPU plumbing
// ---------------------------------------------------------------------------

// Gets an adapter and a device. `features` = list of optional features wanted;
// only the ones the adapter supports are requested.
async function getDevice(features) {
  if (!navigator.gpu) throw new Error('navigator.gpu is missing: WebGPU is not available in this browser/page');
  const adapter = await navigator.gpu.requestAdapter();
  if (!adapter) throw new Error('requestAdapter() returned null: no usable GPU');
  const wanted = (features || []).filter((f) => adapter.features.has(f));
  const device = await adapter.requestDevice({ requiredFeatures: wanted });
  return { adapter, device, features: wanted };
}

// Copies a GPU buffer into a mappable buffer and returns its bytes (ArrayBuffer).
async function readBuffer(device, srcBuffer, size) {
  const staging = device.createBuffer({ size, usage: GPUBufferUsage.MAP_READ | GPUBufferUsage.COPY_DST });
  const enc = device.createCommandEncoder();
  enc.copyBufferToBuffer(srcBuffer, 0, staging, 0, size);
  device.queue.submit([enc.finish()]);
  await staging.mapAsync(GPUMapMode.READ);           // wait until the GPU is done
  const bytes = staging.getMappedRange().slice(0);  // copy out before unmap
  staging.unmap();
  staging.destroy();
  return bytes;
}

// Copies a 2D texture into a buffer and returns tightly packed pixel bytes.
// (WebGPU requires each row in the buffer to be a multiple of 256 bytes,
// so we copy with padding and then strip it.)
async function readTexture(device, texture, width, height, bytesPerPixel) {
  const rowBytes = width * bytesPerPixel;
  const paddedRow = Math.ceil(rowBytes / 256) * 256;
  const buf = device.createBuffer({ size: paddedRow * height,
                                    usage: GPUBufferUsage.MAP_READ | GPUBufferUsage.COPY_DST });
  const enc = device.createCommandEncoder();
  enc.copyTextureToBuffer({ texture }, { buffer: buf, bytesPerRow: paddedRow }, [width, height]);
  device.queue.submit([enc.finish()]);
  await buf.mapAsync(GPUMapMode.READ);
  const padded = new Uint8Array(buf.getMappedRange());
  const out = new Uint8Array(rowBytes * height);
  for (let y = 0; y < height; y++) out.set(padded.subarray(y * paddedRow, y * paddedRow + rowBytes), y * rowBytes);
  buf.unmap();
  buf.destroy();
  return out.buffer;
}

// Creates a storage buffer, optionally filled with `data` (a typed array).
function storageBuffer(device, sizeOrData) {
  const size = typeof sizeOrData === 'number' ? sizeOrData : sizeOrData.byteLength;
  const b = device.createBuffer({ size: Math.max(16, Math.ceil(size / 4) * 4),
    usage: GPUBufferUsage.STORAGE | GPUBufferUsage.COPY_SRC | GPUBufferUsage.COPY_DST });
  if (typeof sizeOrData !== 'number') device.queue.writeBuffer(b, 0, sizeOrData);
  return b;
}

// Compiles WGSL and throws a readable error if it does not compile.
async function compileWGSL(device, code) {
  const module = device.createShaderModule({ code });
  const info = await module.getCompilationInfo();
  const errors = info.messages.filter((m) => m.type === 'error');
  if (errors.length) throw new Error('WGSL error: ' + errors.map((m) => m.lineNum + ':' + m.linePos + ' ' + m.message).join('; '));
  return module;
}

// Runs a compute shader: buffers[i] is bound at @group(0) @binding(i).
async function runCompute(device, code, buffers, workgroups) {
  const module = await compileWGSL(device, code);
  const pipeline = device.createComputePipeline({ layout: 'auto', compute: { module, entryPoint: 'main' } });
  const bindGroup = device.createBindGroup({
    layout: pipeline.getBindGroupLayout(0),
    entries: buffers.map((b, i) => ({ binding: i, resource: { buffer: b } })),
  });
  const enc = device.createCommandEncoder();
  const pass = enc.beginComputePass();
  pass.setPipeline(pipeline);
  pass.setBindGroup(0, bindGroup);
  pass.dispatchWorkgroups(...(Array.isArray(workgroups) ? workgroups : [workgroups]));
  pass.end();
  device.queue.submit([enc.finish()]);
  await device.queue.onSubmittedWorkDone();
}

// Runs fn() inside a WebGPU error scope; returns the error message or null.
async function catchGpuError(device, fn) {
  device.pushErrorScope('validation');
  let thrown = null;
  try { await fn(); } catch (e) { thrown = e.name + ': ' + e.message; }
  const err = await device.popErrorScope();
  return err ? err.message : thrown;
}

function stats(arr) {
  if (!arr.length) return null;
  const s = arr.slice().sort((a, b) => a - b);
  const pick = (p) => s[Math.min(s.length - 1, Math.floor(p * s.length))];
  return { count: s.length, min: +s[0].toFixed(3), median: +pick(0.5).toFixed(3), max: +s[s.length - 1].toFixed(3) };
}

// ---------------------------------------------------------------------------
// 4. Page wiring: Run button, Mate60 comparison, raw JSON, code viewer
// ---------------------------------------------------------------------------

// Shows the automated Mate60 result for this test (from lib/mate60_results.js).
function showMate60(id) {
  const box = document.getElementById('mate60');
  const ref = window.MATE60 && window.MATE60[id];
  if (!box) return;
  if (!ref) { box.textContent = 'No automated result recorded for ' + id + '.'; return; }
  const t = el('table');
  t.appendChild(el('tr')).append(el('th', null, 'key'), el('th', null, 'Mate60 value'));
  const fp = ref.fp || {};
  for (const k of Object.keys(fp).sort()) {
    let txt = toText(fp[k]);
    if (txt.length > 300) txt = txt.slice(0, 300) + ' …';
    t.appendChild(el('tr')).append(el('td', null, k), el('td', null, txt));
  }
  const wrap = el('div', { class: 'scroll' });
  wrap.appendChild(t);
  box.appendChild(wrap);
}

// Compares this run's result with the Mate60 values (same key names).
function compareWithMate60(id, result) {
  const ref = window.MATE60 && window.MATE60[id] && window.MATE60[id].fp;
  if (!ref || !result || typeof result !== 'object') return;
  const rows = [];
  for (const k of Object.keys(result)) {
    if (!(k in ref)) continue;
    const same = stableStringify(result[k]) === stableStringify(ref[k]);
    let mine = toText(result[k]);
    if (mine.length > 120) mine = mine.slice(0, 120) + ' …';
    rows.push({ key: k, 'this browser': mine, 'same as Mate60?': same ? 'YES (same)' : 'NO (different)' });
  }
  if (rows.length) {
    show('Compared with the Mate60 automated run', rows, ['key', 'this browser', 'same as Mate60?'],
         { highlight: (r) => r['same as Mate60?'].startsWith('NO') });
    note('On the Mate60 itself every row should say YES; timing values may differ a little. ' +
         'On another device or browser, a NO means this value differs, so it can tell the two devices apart.');
  }
}

// Wires the Run button. testFn must return a plain object with the results.
function runTest(id, testFn) {
  window.__manualDone = false;
  const button = document.getElementById('run');
  showMate60(id);
  // Show this page's own test code in the "Key code" box.
  const codeBox = document.getElementById('code');
  const testScript = document.querySelector('script.test');
  if (codeBox && testScript) codeBox.textContent = testScript.textContent.trim();

  button.addEventListener('click', async () => {
    output().innerHTML = '';
    button.disabled = true;
    button.textContent = 'Running…';
    const t0 = performance.now();
    let result = null;
    try {
      result = await testFn();
      note('Finished in ' + (performance.now() - t0).toFixed(0) + ' ms.', 'ok');
      compareWithMate60(id, result);
    } catch (e) {
      showError(e);
      result = { error: String(e && e.message || e) };
    }
    window.__manualResult = result;
    window.__manualDone = true;
    // Raw JSON + copy button
    const det = el('details');
    det.appendChild(el('summary', null, 'Raw result JSON'));
    const pre = el('pre', { class: 'json' }, JSON.stringify(result, (k, x) => (typeof x === 'bigint' ? x.toString() : x), 2));
    det.appendChild(pre);
    const copy = el('button', { class: 'small' }, 'Copy result JSON');
    copy.addEventListener('click', () => {
      navigator.clipboard.writeText(pre.textContent).then(() => { copy.textContent = 'Copied'; },
                                                           () => { copy.textContent = 'Copy failed (select the text manually)'; });
    });
    det.appendChild(copy);
    output().appendChild(det);
    button.disabled = false;
    button.textContent = 'Run test again';
  });
  if (new URLSearchParams(location.search).has('autorun')) button.click();
}
