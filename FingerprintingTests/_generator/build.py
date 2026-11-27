import html, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen_common
from gen_common import PAGES, OUT
import pages_A, pages_B1, pages_B2, pages_B3, pages_C, pages_D  # noqa: F401  (each writes its pages)

RISK = {'high': ('high', 'High leak'), 'med': ('med', 'Medium'), 'low': ('low', 'Low'), 'ok': ('ok', 'Protected')}
GROUPS = [('A', 'A · Direct API reads', 'Values a page simply reads from WebGPU: GPU vendor, features, limits.'),
          ('B', 'B · Draw / compute and read back', 'The page makes the GPU draw or calculate, reads the result bytes and hashes them. The hash is a GPU/driver signature.'),
          ('C', 'C · Timing', 'How long GPU work takes. Reveals hardware size, per-core speed patterns and a shader cache.'),
          ('D', 'D · Side information', 'Error messages, WebGL, User-Agent and objects the browser adds to pages.')]

rows = []
for key, title, desc in GROUPS:
    rows.append('<h2>%s</h2>\n<p class="note">%s</p>\n<div class="scroll"><table>\n<tr><th>Test</th><th>What it checks</th><th>Leak level on Mate60</th></tr>' % (title, desc))
    for (id, fn, t, short, risk) in sorted(p for p in PAGES if p[0].startswith(key)):
        cls, label = RISK[risk]
        rows.append('<tr><td><a href="%s"><b>%s</b> %s</a></td><td>%s</td><td><span class="tag %s">%s</span></td></tr>' % (
            fn, id, html.escape(t), html.escape(short), cls, label))
    rows.append('</table></div>')

INDEX = '''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>WebGPU Fingerprint Tests</title>
<link rel="stylesheet" href="lib/style.css">
</head>
<body>
<h1>WebGPU fingerprinting: manual test pages</h1>
<section>
<p><b>What is fingerprinting?</b> A website can recognise a device without cookies by asking the browser many harmless-looking questions
("which GPU?", "draw this and give me the pixels", "how long did that take?") and combining the answers. If the answers are rare and never change,
they work like an ID card you cannot delete.</p>
<p>Each page below asks one group of those questions and shows the answers. Press <b>Run test</b> on a page; the page also shows what the
automated run got on the Mate60 Pro (ArkWeb, 2026-11-19) and marks whether this browser gives the <b>same</b> answer.
Full explanation: <code>results/fingerprint-Result-REPORT.md</code>.</p>
</section>

<section>
<p><b>Compare with fingerprinting that does NOT need WebGPU:</b> <a href="baseline/index.html">baseline test pages (N01-N15)</a>.</p>
</section>

<h2>Browser check</h2>
<div id="check"></div>

%s

<section>
<h2>Leak levels</h2>
<p><span class="tag high">High leak</span> identifies the exact device/browser or a permanent ID &nbsp;
<span class="tag med">Medium</span> a strong GPU/driver signature &nbsp;
<span class="tag low">Low</span> little extra information &nbsp;
<span class="tag ok">Protected</span> Chromium's protection works here</p>
</section>

<script>
// Quick check that WebGPU can run on this page at all.
(async function () {
  const rows = [
    ['Page URL', location.href],
    ['Secure context (required by WebGPU)', String(isSecureContext)],
    ['navigator.gpu exists', String(!!navigator.gpu)],
  ];
  let adapterText = '-';
  if (navigator.gpu) {
    try {
      const a = await navigator.gpu.requestAdapter();
      adapterText = a ? (a.info.vendor + ' / ' + a.info.architecture) : 'null (no GPU adapter)';
    } catch (e) { adapterText = 'error: ' + e.message; }
  }
  rows.push(['GPU adapter (vendor / architecture)', adapterText]);
  rows.push(['User-Agent', navigator.userAgent]);
  const t = document.createElement('table');
  for (const [k, v] of rows) {
    const tr = t.insertRow();
    tr.insertCell().textContent = k;
    tr.insertCell().textContent = v;
  }
  document.getElementById('check').appendChild(t);
})();
</script>
</body>
</html>
''' % '\n'.join(rows)
open(os.path.join(OUT, 'index.html'), 'w').write(INDEX)
print('pages:', len(PAGES))

# ---------------------------------------------------------------------------
# Baseline (no WebGPU) pages: manual/baseline/
# ---------------------------------------------------------------------------
import pages_N1, pages_N2, pages_N3  # noqa: E402,F401
from pages_N1 import NPAGES, NOUT  # noqa: E402

ref = os.path.join(OUT, 'lib', 'mate60_baseline.js')
if not os.path.exists(ref):
    open(ref, 'w').write('// Filled after the first Mate60 baseline run (harness/make_baseline_reference.py).\n'
                         'window.MATE60 = window.MATE60 || {};\n')

brows = ['<div class="scroll"><table>\n<tr><th>Test</th><th>What it checks</th><th>Leak level</th></tr>']
for (id, fn, t, short, risk) in sorted(NPAGES):
    cls, label = RISK[risk]
    brows.append('<tr><td><a href="%s"><b>%s</b> %s</a></td><td>%s</td><td><span class="tag %s">%s</span></td></tr>' % (
        fn, id, html.escape(t), html.escape(short), cls, label))
brows.append('</table></div>')
BINDEX = '''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Baseline Fingerprint Tests</title>
<link rel="stylesheet" href="../lib/style.css">
</head>
<body>
<p><a href="../index.html">← WebGPU tests</a></p>
<h1>Fingerprinting WITHOUT WebGPU: baseline test pages</h1>
<section>
<p>These pages use only Web APIs that already ship in ArkWeb today: navigator, screen, Canvas 2D, WebGL, audio, fonts, media,
WebRTC, storage and so on. <b>None of them uses WebGPU.</b> They show how much a website can already learn about the device and
browser before WebGPU is enabled. Compare them with the <a href="../index.html">WebGPU test pages</a> to see what WebGPU adds.</p>
<p>Press <b>Run test</b> on each page. Where a Mate60 reference run exists, the page marks whether this browser gives the same answer.</p>
</section>
%s
<section>
<h2>Leak levels</h2>
<p><span class="tag high">High leak</span> identifies the exact device/browser or a strong ID &nbsp;
<span class="tag med">Medium</span> a strong device/OS signature &nbsp;
<span class="tag low">Low</span> little extra information</p>
</section>
</body>
</html>
''' % '\n'.join(brows)
open(os.path.join(NOUT, 'index.html'), 'w').write(BINDEX)
print('baseline pages:', len(NPAGES))
