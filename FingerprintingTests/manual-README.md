# Manual WebGPU fingerprinting test pages

You run these by hand in a browser. One page per test case (A01–D05) from the automated audit. Open
`index.html`, pick a test, and press **Run test**. Each page shows:

- **What this test does** and **What leaks / why it matters**, in plain language
- the WebGPU results as tables, plus images or bar charts where useful (B01, B03, B08, B09, B11, C01, C04)
- **Compared with the Mate60 automated run**: whether this browser gives the *same* answer as the Mate60 did
  on 2026-11-19 (YES/NO per value). On the Mate60 itself, everything except timing should say YES.
- **Raw result JSON** (with a copy button), **Result on Mate60**, and **Key code**: the page's own test script.

## Open on the phone (Mate60, Huawei Browser / ArkWeb)

```bash
cd ~/WORK/2026-ArkWeb/WebGPU/fingerprinting
python3 harness/server.py                   # serves this folder on http://127.0.0.1:8791 (keep it running)
hdc rport tcp:8791 tcp:8791                 # phone's 127.0.0.1:8791 -> host
hdc shell aa start -b com.huawei.hmos.browser -a MainAbility -m entry \
    -A ohos.want.action.viewData -U http://127.0.0.1:8791/manual/index.html
```
Alternatively, type `http://127.0.0.1:8791/manual/index.html` into the browser yourself.
WebGPU only works in a *secure context*. `127.0.0.1` and `localhost` count as secure; a plain LAN IP over http does not.
When finished: `hdc fport rm tcp:8791 tcp:8791`.

## Open on desktop Chrome / another device

- Desktop: open `manual/index.html` directly (file://) or via the server above.
- Android over adb: `adb reverse tcp:8791 tcp:8791`, then open the same URL.

## Baseline pages: fingerprinting WITHOUT WebGPU

`manual/baseline/index.html` (N01–N15) has 15 more pages that use no WebGPU at all (navigator, screen, Canvas 2D,
WebGL, audio, fonts, media/DRM, WebRTC, storage, permissions, injected globals, text metrics). Use them to compare what a
site can already learn today with what WebGPU adds. The WebGPU index page links to them.

## Run all pages automatically and save the results

```bash
python3 harness/run_manual.py --platform ohos    --label mate60-arkweb     # Huawei Browser over hdc
python3 harness/run_manual.py --platform android --label pixel10-chrome    # Google Chrome over adb
python3 harness/run_manual.py --platform ohos --set baseline --label baseline-mate60-run1   # no-WebGPU pages
python3 harness/make_baseline_reference.py                                 # baseline Mate60 reference for the pages
python3 harness/analyze.py                                                 # adds them to the report (sections 11-12)
```
Results land in `results/manual/<label>/<ID>.json`.

## Things to try

- **C04**: press Run several times, or reload. The bar chart keeps the same shape, and
  "correlation with previous run" stays close to 1.0. That stable shape is the timing signature.
- **C07**: follow the 4 steps on the page (run → reload → restart browser → open via `localhost`) to see the
  shader cache recognise you, survive a restart, and stay separate per site.
- **D04** and **D05**: compare Huawei Browser with desktop Chrome. On Chrome, D05 should list no injected globals.
- Compare any page across two phones. A **NO** in the comparison table means that value tells the devices apart.

## Files

- `index.html`: landing page with a browser check and links to all tests
- `A01_*.html … D05_*.html`: one self-contained test page each (plain `<script>`, no build step)
- `lib/helpers.js`: shared plumbing (tables, hashing, GPU buffer readback, Run button)
- `lib/style.css`: styling (works in light/dark mode, phone width)
- `lib/mate60_results.js`: generated from `../results/default/run1/*.json`, the reference values

The pages use the same shaders, inputs and random seeds as `tests/cases/*`, so hashes are directly comparable.
