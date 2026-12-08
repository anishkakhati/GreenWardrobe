# GreenWardrobe — Deployment Guide

GitHub: `https://github.com/anishkakhati/GreenWardrobe`
Integration branch: `integration/greenwardrobe-mvp`
Latest audited commit: `25e308d` (deployment config is added on top of it)

Target architecture: **frontend on Vercel**, **backend on Render**.
No deployment URL is invented in this document; replace `<render-url>` and `<vercel-url>` with the
values the two platforms give you.

---

## 1. Clone

```bash
git clone https://github.com/anishkakhati/GreenWardrobe.git
cd GreenWardrobe
git checkout integration/greenwardrobe-mvp
```

The 8-class demo vision checkpoint (`computer-vision/checkpoints/demo_initialized.pth`, 44.8 MB)
is a normal Git blob in this branch — `git clone` retrieves it, and `git lfs install` is **not**
required. A `.gitattributes` entry marks the path as LFS for future large-file replacement; the
committed object is the real binary, not a pointer (verified by cloning the branch and inspecting
the 44.8 MB file).

## 2. Backend — local setup

```bash
cd backend
python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
cp .env.example .env                      # then fill in GEMINI_API_KEY (optional)
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Check: `curl http://127.0.0.1:8000/health` → `{"status":"healthy",...}` and
interactive docs at `http://127.0.0.1:8000/docs`.

## 3. Frontend — local setup

```bash
cd frontend
npm install
npm run dev -- --host 127.0.0.1            # http://127.0.0.1:5173
```

The API base URL comes from `VITE_API_BASE_URL` and falls back to `http://127.0.0.1:8000`
(`frontend/src/services/api.js`). Vite inlines this value at **build time**, so it must be set
before `npm run build`.

```bash
cd frontend
VITE_API_BASE_URL=https://<render-url> npm run build   # output: dist/
```

## 4. Environment variables

### Backend (Render)

| Variable | Required | Default | Notes |
| --- | --- | --- | --- |
| `GEMINI_API_KEY` | No | empty | Empty ⇒ labelled deterministic explanation. Never contributes a score. |
| `GEMINI_MODEL` | No | `gemini-3.5-flash-lite` | |
| `GEMINI_TIMEOUT_SECONDS` | No | `12` (config) / `30` (example) | |
| `ALLOWED_ORIGINS` | **Yes in production** | localhost origins | Comma-separated exact frontend origins, e.g. `https://<vercel-url>`. |
| `ENVIRONMENT` | No | `development` | Set `production`. |
| `DEBUG` | No | `True` | Set `false` in production. |
| `OCR_ALLOW_MODEL_DOWNLOAD` | **Yes on first boot** | `false` | `true` lets the first OCR init download `craft_mlt_25k.pth` + `english_g2.pth`. |
| `OCR_INIT_TIMEOUT_SECONDS` | No | `25` | Raise to `120` on Render (model download + torch import on a cold container). |
| `OCR_TIMEOUT_SECONDS` | No | `45` | Per-request OCR budget. |
| `VISION_TIMEOUT_SECONDS` | No | `30` | Per-request vision budget. |
| `MAX_UPLOAD_SIZE_BYTES` | No | `10485760` | 10 MB per image. |
| `PORT` | Injected by Render | — | Do not set manually. |

### Frontend (Vercel)

| Variable | Required | Notes |
| --- | --- | --- |
| `VITE_API_BASE_URL` | **Yes** | `https://<render-url>` — no trailing slash. Inlined at build time. |

Never place any backend secret in a Vercel variable; `VITE_*` values are public in the bundle.

## 5. Render — backend deployment

1. New → **Blueprint** → connect `anishkakhati/GreenWardrobe` (the repo already contains
   `render.yaml`), or create a Web Service manually with:
   - Branch: `integration/greenwardrobe-mvp`
   - Build command: `pip install --upgrade pip && pip install -r backend/requirements.txt`
   - Start command: `cd backend && python -m uvicorn app.main:app --host 0.0.0.0 --port $PORT`
   - Health check path: `/health`
   - `PYTHON_VERSION=3.13.9`
2. Add `GEMINI_API_KEY` (optional) and `ALLOWED_ORIGINS=<vercel-url>` as secrets in the dashboard.
3. Deploy, then watch the first boot log: EasyOCR downloads its two weights on first OCR request
   (≈90 MB). The request that triggers it may take 1–3 minutes; later requests are fast.

### Resource level — required, not optional

| Resource | Why |
| --- | --- |
| **≥ 2 GB RAM (Standard)** | `torch` CPU import plus the EasyOCR reader and the ResNet-18 demo model peak around 1.0–1.5 GB RSS. The free 512 MB instance will be OOM-killed while loading, so the label leg would fail. |
| **≥ 2 GB disk** | torch + torchvision + opencv + easyocr wheels expand to roughly 1.5 GB installed. |
| **CPU-only** | `torch` CPU wheels are used (`gpu=False`); no CUDA required. |
| **Outbound network** | Needed for the EasyOCR weight download on first boot and for Gemini. |

Any request that exceeds the OCR/vision budget still answers 200 with an explicit warning instead
of hanging; the UI surfaces those warnings.

## 6. Vercel — frontend deployment

1. New Project → import `anishkakhati/GreenWardrobe`.
2. **Root Directory:** `frontend`
3. Framework preset: Vite. Build command `npm run build`, output directory `dist`.
4. Environment variable: `VITE_API_BASE_URL=https://<render-url>` (Production and Preview).
5. Deploy. No `vercel.json` is required: the app is a single page with no client-side router, so
   every route is `/` and no SPA rewrite is needed.
6. After the first deploy, copy the Vercel URL into Render's `ALLOWED_ORIGINS` and redeploy the
   backend so CORS accepts it.

## 7. Model checkpoints

| File | Status | Notes |
| --- | --- | --- |
| `computer-vision/checkpoints/demo_initialized.pth` | **Active**, 44.8 MB, in Git | 8 classes: Leather, Wool, Cotton, Polyester, Camel, Nylon, Silk, Fur. |
| `computer-vision/data/demo/demo_labels.txt` | In Git | Class-id map for the demo model. |
| `res18_ckpt.pth` (33-class TextileNet) | **Not available** | The adapter reports `MODEL_CHECKPOINT_MISSING` and falls back to the demo model with a warning. |
| EasyOCR `craft_mlt_25k.pth` + `english_g2.pth` | Downloaded at runtime | Not in Git; fetched on first boot when `OCR_ALLOW_MODEL_DOWNLOAD=true`. |

The checkpoint is located relative to the repository root (`Path(__file__).parents[3]`), so the
whole repository must be present at runtime; only `backend/` is the working directory.

## 8. Health check

```bash
curl https://<render-url>/health
# {"status":"healthy","service":"GreenWardrobe Backend","environment":"production","version":"1.0.0"}
curl -o /dev/null -w "%{http_code}\n" https://<render-url>/docs
```

## 9. Public end-to-end test

1. Open `https://<vercel-url>`.
2. Click **Launch Clothing Analyzer**.
3. Put a garment photograph in slot 1 and its care-label photograph in slot 2.
4. Click **Analyse both images**.
5. Confirm the result page shows: both images, extracted label text, composition with
   `Care label (OCR)` tags, the computer-vision finding, evidence status, knowledge-base coverage,
   the environmental score with its six-category breakdown, the recommendation, the alternatives
   with modelled scores, and the explanation/warnings block.

First request after a cold start can take 1–3 minutes if EasyOCR weights are still downloading.

## 10. Known limitations

- **Production vision model is not deployed.** The 33-class TextileNet weights are absent; the
  8-class demo checkpoint produces surface-texture predictions and every response says so.
- **CV is advisory.** The care label is authoritative for composition; the CV result is a
  cross-check and can disagree (e.g. nylon vs. polyester/silk), which the UI explains.
- **Gemini is optional.** Without a key the explanation is a labelled rule-based fallback; the
  score is identical either way because Gemini never produces numbers.
- **Hosting needs headroom.** The free Render tier is not sufficient for PyTorch + EasyOCR.
- **OCR cold start.** The first OCR initialisation on a fresh instance downloads weights; raise
  `OCR_INIT_TIMEOUT_SECONDS` if the boot is slow.
- Cumulative dashboard figures on the landing page are explicitly labelled sample data.
