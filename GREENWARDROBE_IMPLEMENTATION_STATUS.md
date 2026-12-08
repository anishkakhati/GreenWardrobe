# GreenWardrobe — Implementation Status

Branch: `integration/greenwardrobe-mvp`
Date: 2026-12-07

## 1. What the product does now

A user uploads a **garment photograph** and its **care-label photograph** together and
receives one combined, evidence-based analysis:

1. Both images are validated independently (format, magic bytes, MIME, size, dimensions).
2. The garment image is analysed by the Computer Vision material classifier.
3. The care label is read by OCR; fiber names and percentages are parsed.
4. An evidence-fusion layer reconciles the two sources.
5. The knowledge base supplies environmental reference data for every detected fiber.
6. The rule-based scoring engine computes a weighted impact score for the blend.
7. The recommendation engine returns a decision tier (Buy / Think Twice / Repair /
   Reuse / Second-hand) with a reason.
8. Alternative fibers are re-scored with the same engine and ranked.
9. Gemini explains the result, or a deterministic fallback does when no API key is set.

## 2. API endpoints

| Method | Path | Purpose |
|--------|------|---------|
| POST | `/api/v1/analyze/combined` | **New.** `garment_image` (required) + `label_image` (optional) in one request. |
| POST | `/api/v1/analyze` | Preserved single-image contract (auto image-type routing). |
| POST | `/api/v1/upload` | Preserved legacy multi-image validation endpoint. |
| GET | `/health`, `/api/v1/health` | Health check. |

The combined response adds: `images` (both image metadata), `evidence` (per-fiber
source attribution), `data_coverage`, `alternatives`, and
`product.extracted_label_text` / `product.reconciliation_status`.

## 3. Component status

| Component | File | Status |
|-----------|------|--------|
| Image validation | `backend/app/services/image_service.py` | Operational (magic bytes, MIME, decompression-bomb guard, EXIF). |
| Image-type classifier | `backend/app/integrations/image_type_classifier.py` | Advisory heuristic only; never gates the combined flow. |
| Computer Vision | `backend/app/integrations/vision_adapter.py` | 33-class TextileNet checkpoint **missing** → falls back to the 8-class demo model and says so. |
| Demo vision model | `backend/app/integrations/demo_vision_adapter.py` | Operational (`computer-vision/checkpoints/demo_initialized.pth`, 8 classes). |
| OCR | `backend/app/integrations/ocr_adapter.py` | EasyOCR reader initialised once, bounded wait (25 s default), downloads disabled. |
| OCR parsing | `backend/app/integrations/teammate_modules/ocr/text_parser.py` | Operational (forward, reversed, parenthetical, percentage-less forms). |
| Evidence fusion | `backend/app/services/evidence_service.py` | **New.** Attribution + alternative scoring. |
| Knowledge base | `backend/app/integrations/teammate_modules/knowledge/material_database.py` | 33 fiber profiles (comparative literature benchmarks). |
| Scoring | `backend/app/integrations/teammate_modules/scoring/scoring.py` | Weighted LCA-style engine, 60% minimum data coverage. |
| Recommendations | `backend/app/integrations/teammate_modules/scoring/recommendations.py` | Condition/shopping aware decision tiers. |
| Gemini | `backend/app/integrations/gemini_adapter.py` | Bounded retries + deterministic fallback. |
| Frontend | `frontend/src/App.jsx`, `ImageUpload.jsx`, `AnalysisProgress.jsx`, `AnalysisResults.jsx` | Dual upload, previews/replace/remove, progress, full results. |

## 4. Known limitations (by design, and stated in the UI)

- `res18_ckpt.pth` (33-class production checkpoint) is **not** in the repository. The
  8-class demo checkpoint is used and every result that depends on it is labelled.
- Computer Vision cannot determine exact fiber blend percentages from a photograph.
  Label OCR is authoritative for percentages.
- Knowledge-base values are comparative literature benchmarks, not certified
  garment-specific LCA measurements.
- EasyOCR must already have local weights (`~/.EasyOCR/model/`); requests never
  download models.
- Gemini is optional; without `GEMINI_API_KEY` the deterministic explanation is used.

## 5. Commands

```bash
# Backend
cd backend
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# Frontend
cd frontend
npm run dev        # http://127.0.0.1:5173
```

Environment: copy `.env.example` to `backend/.env`; only `GEMINI_API_KEY` is needed for
AI-written explanations.
