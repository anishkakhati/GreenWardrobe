# GreenWardrobe — Final Test Report

Branch: `integration/greenwardrobe-mvp`
Working copy used for verification: `/Users/Shared/GreenWardrobeFINAL`
Original workspace preserved untouched as backup: `/Users/anshikathakur/Desktop/GreenWardrobeFINAL`
Date: 2026-12-08

---

## 1. Why the verification ran from `/Users/Shared`

The Desktop workspace is stored on a location that evicts file contents: every source file
carries the `compressed,dataless` attribute and lives only as an APFS placeholder. Reading such
a file with a normal `read()` works (it rehydrates, slowly), but `mmap()` — which `rsync` and
`rolldown`/`vite` use — fails with `Operation timed out (os error 60)`. Python's import loader
also blocked in `_Py_read` for minutes at a time.

That is an environment fault, not a code fault. Copying the tree with a plain-`read()` script
(no mmap) produced a healthy working copy:

- Source tree copied: **281 files**, 0 failures (`/tmp/gw_copy.py`).
- Datasets/fixtures copied afterwards: `computer-vision/data`, `computer-vision/evaluation`,
  `GreenWardrobe_other-info` (37 files, 0 failures), including
  `computer-vision/checkpoints/demo_initialized.pth` (44.8 MB).
- Git metadata (`/.git`) copied: branch and every uncommitted change preserved, nothing reset,
  stashed or cleaned.

Python and Node environments were **rebuilt** in the new location rather than copied, because a
virtualenv contains absolute paths:

```bash
# backend
cd /Users/Shared/GreenWardrobeFINAL/backend
/opt/anaconda3/bin/python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt      # from the local pip cache

# frontend
cd /Users/Shared/GreenWardrobeFINAL/frontend
npm install --prefer-offline --no-audit --no-fund        # from the local npm cache
```

The original Desktop installation was not modified.

---

## 2. Backend test suite

```bash
cd /Users/Shared/GreenWardrobeFINAL/backend
.venv/bin/python -m pytest tests -q
```

```
237 passed, 1 skipped, 115 warnings in 123.52s
```

| Result | Count |
| --- | --- |
| Passed | 237 |
| Failed | 0 |
| Skipped | 1 (`test_adapters.py:350` — real 33-class `res18_ckpt.pth` not present; demo checkpoint used) |

### Failures found and fixed

The first run produced `3 failed, 233 passed`. Root cause for all three: the vision layer already
falls back to the shipped 8-class demo checkpoint when the production TextileNet weights are
absent (committed behaviour in `vision_adapter._sync_predict`). Two tests still asserted the old
"no weights ⇒ no prediction" contract, which only held while the demo checkpoint was missing from
the checkout.

Fixes (no assertions skipped or weakened):

1. `test_vision_adapter_missing_checkpoint_safety` and
   `test_pipeline_scenario2_ocr_success_vision_failure` now *simulate* both checkpoints missing
   (monkeypatched demo adapter reported as unavailable), so the degradation path they describe is
   really exercised: no crash, composition still comes from OCR, checkpoint warning preserved.
2. Added `test_vision_adapter_falls_back_to_demo_model`, which asserts the fallback produces a
   real prediction with a confidence in `[0, 1]` and a demo-model warning — covering the path the
   two old tests were silently missing.

The third failure (`integration/test_analyze_api.py::test_analyze_api_valid_multipart_request`)
appeared once, during the first cold run, and passed in every later full run. It is a
first-request timing effect (EasyOCR model initialization competes with the 45 s bounded OCR
stage); the stage degrades with a warning instead of hanging, and the suite is clean on warm runs.
Not observed again in three consecutive full-suite runs.

---

## 3. Frontend production build

```bash
cd /Users/Shared/GreenWardrobeFINAL/frontend
npm run build
```

```
vite v8.3.8 building client environment for production...
✓ 2099 modules transformed.
dist/index.html                   0.48 kB │ gzip:  0.31 kB
dist/assets/index-DANxYuMs.css   33.22 kB │ gzip:  6.46 kB
dist/assets/index-C0u5bHzv.js   311.44 kB │ gzip: 93.25 kB
✓ built in 1.55s
```

Exit code 0. No source or dependency errors.

---

## 4. Combined-image end-to-end harness

```bash
# server
cd /Users/Shared/GreenWardrobeFINAL/backend
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# harness (talks HTTP only)
.venv/bin/python scripts/e2e_combined_check.py --base-url http://127.0.0.1:8000
```

### Run A — with `GEMINI_API_KEY` configured: **10/10**

| Scenario | Result | Observation |
| --- | --- | --- |
| health | PASS | HTTP 200 |
| full garment + label | PASS | polyester 66% / silk 34%, `ocr_label`, OCR_PRIMARY, score 65.03, Think Twice, 4 alternatives, coverage 1.0 |
| garment only (no label) | PASS | CV-only nylon 100%, VISION_FALLBACK, score 76.5, warnings 3 |
| unreadable (blank) label | PASS | falls back to CV, warning "no recognized percentages" |
| CV/OCR disagreement | PASS | label kept: wool 84% / acrylic 16%, OCR_PRIMARY |
| material missing from knowledge base | PASS | degrades to CV-only with warning |
| unrelated image | PASS | 200, CV composition, warnings present |
| 3 consecutive requests | PASS | 5.22 / 5.32 / 5.12 s, identical composition |
| legacy `/analyze` | PASS | 200, unchanged contract |
| explanation layer | PASS | Gemini `AVAILABLE`, complete summary |

### Run B — `GEMINI_API_KEY=""` (forced deterministic fallback): **10/10**

Same scenarios, all pass; the explanation layer reports
`mode=deterministic_fallback status=UNAVAILABLE` with a complete rule-based summary
("This garment is composed of 66% Polyester, 34% Silk, receiving an overall comparative
environmental impact score of 65.0"). The product therefore works with no API key, and Gemini
never contributes a score — the score is identical (65.03) in both runs.

---

## 5. Live application check (browser)

Frontend `vite dev` on `http://127.0.0.1:5173`, backend on `http://127.0.0.1:8000`, driven through
the real UI: a garment crop from `GreenWardrobe_other-info/GreenWardrobe_manual_verification/PAIR_01_original_resolution.jpg`
plus the care-label photograph `tests/fixtures/labels/label_0004.jpg`.

The rendered result page showed, in this order:

- both uploaded photographs with their file names and pixel dimensions;
- pipeline stage checklist, all stages completed;
- extracted label text (expandable) and detected composition
  **Polyester 66% / Silk 34%**, each tagged *Care label (OCR)* with the authority note;
- composition source `ocr_label`, extraction confidence 86%, evidence status `OCR_PRIMARY`,
  knowledge-base coverage 100%;
- computer-vision finding: dominant visual texture **Nylon (68 % model confidence)** plus
  polyester 21 %, cotton 8 %, with the "surface texture only" caveat;
- environmental assessment: backend score **65.03/100**, basis `rule_based_lca_weighted_average`,
  per-material reference values and sources for polyester and silk;
- score breakdown across Water 71.6, Carbon 71.88, Energy 69.62, Chemicals 49.9,
  Microfibres 66.1, Waste 54.7, each with an explanation; classification "High Impact";
- recommendation **THINK TWICE** with the 5-tier selector and the action checklist;
- four re-scored eco-friendly alternatives: Lyocell −29.7 pts (35.3), Linen −26.1 (38.93),
  Modal −21.1 (43.88), Organic Cotton −19.5 (45.53), each stating what it replaces and what it improves;
- Gemini explanation with highlights, practical recommendations and care tips;
- warnings and limitations, including the demo-predictor notice and the "visual texture only" caveat;
- session scan history entry.

Browser console: only Vite connect messages and the React DevTools notice — no errors, no failed
requests.

---

## 6. Known limitations

- Production 33-class TextileNet weights (`res18_ckpt.pth`) are absent; vision uses the shipped
  8-class demo checkpoint and says so in every response. The one skipped test is the real-weight
  inference test.
- The demo CV model is a surface-texture classifier; it can disagree with the label (as in the run
  above: nylon vs. polyester/silk). Label data is always authoritative.
- The Azure/Desktop workspace remains dataless, so all run commands above should be executed from
  `/Users/Shared/GreenWardrobeFINAL`.
- Cumulative dashboard figures on the landing page are explicitly labelled illustrative sample data.

## 7. Startup commands

```bash
# backend
cd /Users/Shared/GreenWardrobeFINAL/backend
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# frontend (separate terminal)
cd /Users/Shared/GreenWardrobeFINAL/frontend
npm run dev -- --host 127.0.0.1        # http://127.0.0.1:5173

# tests
cd /Users/Shared/GreenWardrobeFINAL/backend && .venv/bin/python -m pytest tests -q

# production build
cd /Users/Shared/GreenWardrobeFINAL/frontend && npm run build

# end-to-end (backend must be running)
cd /Users/Shared/GreenWardrobeFINAL/backend && .venv/bin/python scripts/e2e_combined_check.py
```

## 8. Syncing back to the backup workspace

The backup at `/Users/anshikathakur/Desktop/GreenWardrobeFINAL` holds every original file. The
verification copy adds one file that also exists there (`backend/tests/unit/test_adapters.py` edit)
plus this report. To bring the backup up to date once its I/O is healthy:

```bash
rsync -a --exclude='.venv' --exclude='node_modules' --exclude='dist' \
  /Users/Shared/GreenWardrobeFINAL/ /Users/anshikathakur/Desktop/GreenWardrobeFINAL/
```
