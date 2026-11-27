import os, html
OUT = '/home/sarath/WORK/2026-ArkWeb/WebGPU/fingerprinting/manual'
PAGES = []  # (id, file, title, short, risk)

TEMPLATE = '''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{id} · {title}</title>
<link rel="stylesheet" href="{lib}style.css">
<script src="{lib}helpers.js"></script>
<script src="{lib}{refs}"></script>
</head>
<body>
<p><a href="index.html">← All tests</a></p>
<h1>{id} · {title}</h1>

<section>
<h2>What this test does</h2>
{what}
</section>

<section class="leak">
<h2>What leaks / why it matters</h2>
{leak}
</section>

{extra}<button id="run">▶ Run test</button>
<div id="output"></div>

<details>
<summary>{refTitle}</summary>
<div id="mate60"></div>
</details>

<details>
<summary>Key code (the test script of this page)</summary>
<pre id="code"></pre>
</details>

<script class="test">
{script}
</script>
</body>
</html>
'''

def page(id, slug, title, short, risk, what, leak, script, extra='', lib='lib/', refs='mate60_results.js',
         refTitle='Result on Mate60 (automated run, 2026-11-19)', out=None):
    fn = '%s_%s.html' % (id, slug)
    p = lambda t: '\n'.join('<p>%s</p>' % '<br>\n'.join(x.strip().split('\n')) for x in t.strip().split('\n\n'))
    with open(os.path.join(out or OUT, fn), 'w') as f:
        f.write(TEMPLATE.format(id=id, title=html.escape(title), what=p(what), leak=p(leak),
                                script=script.strip('\n'), extra=extra, lib=lib, refs=refs, refTitle=refTitle))
    PAGES.append((id, fn, title, short, risk))
