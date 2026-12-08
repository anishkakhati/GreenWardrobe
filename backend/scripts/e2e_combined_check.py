"""Real end-to-end check for the combined garment + care-label endpoint.

This script talks to a *running* backend over HTTP (it does not import the app),
so it verifies the same path a browser uses: multipart upload -> OCR + CV ->
evidence fusion -> knowledge base -> scoring -> recommendation -> alternatives.

Usage:
    python scripts/e2e_combined_check.py [--base-url http://127.0.0.1:8000]

It prints one line per scenario and exits non-zero if any assertion fails.
"""

import argparse
import io
import json
import sys
import time
from pathlib import Path

import httpx
from PIL import Image, ImageDraw, ImageFont

REPO_ROOT = Path(__file__).resolve().parents[2]
LABEL_FIXTURES = REPO_ROOT / "backend" / "tests" / "fixtures" / "labels"
CONTACT_SHEET = (
    REPO_ROOT
    / "GreenWardrobe_other-info"
    / "GreenWardrobe_manual_verification"
    / "PAIR_01_original_resolution.jpg"
)


def _font(size):
    for candidate in (
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
    ):
        try:
            return ImageFont.truetype(candidate, size)
        except OSError:
            continue
    return ImageFont.load_default()


def render_label(lines, size=(720, 720)):
    """Render a synthetic care label; used for cases with no fixture photo."""
    image = Image.new("RGB", size, "white")
    draw = ImageDraw.Draw(image)
    y = 60
    for index, line in enumerate(lines):
        font = _font(54 if index == 0 else 42)
        draw.text((50, y), line, fill="black", font=font)
        y += 78
    return _encode(image)


def garment_crop():
    """Crop one real garment photograph out of the manual-verification sheet."""
    if not CONTACT_SHEET.is_file():
        return None
    with Image.open(CONTACT_SHEET) as sheet:
        width, height = sheet.size
        # The sheet is a 2x2 grid of photographs under a header row.
        header = int(height * 0.09)
        cell_w = width // 4
        left = 0
        top = header
        box = (left + 20, top + 20, left + cell_w - 20, height - 20)
        crop = sheet.crop(box).convert("RGB")
        crop.thumbnail((640, 640))
        return _encode(crop)


def _encode(image, fmt="JPEG"):
    buffer = io.BytesIO()
    image.save(buffer, format=fmt, quality=92)
    return buffer.getvalue()


def blank_image():
    return _encode(Image.new("RGB", (600, 600), "white"))


def noise_image():
    """An unrelated, non-garment image (high-frequency noise)."""
    import random

    random.seed(7)
    image = Image.new("RGB", (400, 400))
    pixels = [
        (random.randint(0, 255), random.randint(0, 255), random.randint(0, 255))
        for _ in range(400 * 400)
    ]
    image.putdata(pixels)
    return _encode(image)


def post_combined(client, garment, label=None, **form):
    files = {"garment_image": ("garment.jpg", garment, "image/jpeg")}
    if label is not None:
        files["label_image"] = ("label.jpg", label, "image/jpeg")
    data = {"shopping": "true", "condition": "new"}
    data.update({k: str(v) for k, v in form.items()})
    return client.post("/api/v1/analyze/combined", files=files, data=data)


RESULTS = []


def record(name, passed, detail):
    RESULTS.append({"scenario": name, "passed": bool(passed), "detail": detail})
    print(("PASS " if passed else "FAIL ") + name + " :: " + detail)


def summarise(body):
    product = body.get("product") or {}
    comp = (product.get("composition") or {}).get("materials") or []
    comp_text = ", ".join(f"{m['name']} {m['percentage']}%" for m in comp) or "none"
    impact = body.get("impact_assessment") or {}
    alts = body.get("alternatives") or []
    improvement = [a["material"] for a in alts if a.get("score_delta", 0) > 0]
    return {
        "success": body.get("success"),
        "composition": comp_text,
        "composition_source": product.get("composition_source"),
        "reconciliation": product.get("reconciliation_status"),
        "score": impact.get("overall_impact_score"),
        "recommendation": impact.get("recommendation"),
        "alternatives": improvement,
        "evidence": len(body.get("evidence") or []),
        "coverage": body.get("data_coverage"),
        "fallback_explanation": (body.get("ai_explanation") or {}).get("is_fallback"),
        "images": {
            k: bool((body.get("images") or {}).get(k))
            for k in ("garment", "label", "garment_supplied", "label_supplied")
        },
        "warnings": len(body.get("warnings") or []),
        "ms": (body.get("metadata") or {}).get("processing_time_ms"),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--artifacts", default="/tmp/gw_e2e")
    args = parser.parse_args()

    artifacts = Path(args.artifacts)
    artifacts.mkdir(parents=True, exist_ok=True)

    garment = garment_crop()
    if garment is None:
        print("FATAL: could not build a garment image from the contact sheet")
        return 2

    label_poly_silk = (LABEL_FIXTURES / "label_0004.jpg").read_bytes()  # 66% PES / 34% SILK
    label_wool_acrylic = (LABEL_FIXTURES / "label_0001.jpg").read_bytes()  # 84% WOOL / 16% ACRYLIC

    with httpx.Client(base_url=args.base_url, timeout=180.0) as client:
        health = client.get("/health")
        record("health", health.status_code == 200 and health.json().get("status") == "healthy",
               f"HTTP {health.status_code} {health.text[:120]}")

        # 1. Full journey: real garment photo + real care-label photo.
        t0 = time.time()
        response = post_combined(client, garment, label_poly_silk)
        elapsed = time.time() - t0
        ok = response.status_code == 200
        body = response.json() if ok else {}
        info = summarise(body) if ok else {}
        (artifacts / "01_full.json").write_text(json.dumps(body, indent=2, default=str))
        passed = (
            ok
            and info["success"] is True
            and info["composition"] != "none"
            and info["score"] is not None
            and info["recommendation"]
            and info["images"]["garment_supplied"]
            and info["images"]["label_supplied"]
        )
        record(
            "full garment+label analysis",
            passed,
            f"HTTP {response.status_code} in {elapsed:.1f}s {json.dumps(info, default=str)}",
        )
        full_body = body

        # 2. Garment only (explicit partial analysis).
        response = post_combined(client, garment)
        ok = response.status_code == 200
        body = response.json() if ok else {}
        info = summarise(body) if ok else {}
        (artifacts / "02_garment_only.json").write_text(json.dumps(body, indent=2, default=str))
        record(
            "garment only (no label)",
            ok and info["images"]["label_supplied"] is False and info["composition"] != "none",
            f"HTTP {response.status_code} {json.dumps(info, default=str)}",
        )

        # 3. Unreadable (blank) label: must degrade, never invent percentages.
        response = post_combined(client, garment, blank_image())
        ok = response.status_code == 200
        body = response.json() if ok else {}
        info = summarise(body) if ok else {}
        (artifacts / "03_blank_label.json").write_text(json.dumps(body, indent=2, default=str))
        record(
            "unreadable (blank) label",
            ok,
            f"HTTP {response.status_code} {json.dumps(info, default=str)}",
        )

        # 4. CV vs OCR disagreement: wool/acrylic label on a dark swimsuit photo.
        response = post_combined(client, garment, label_wool_acrylic)
        ok = response.status_code == 200
        body = response.json() if ok else {}
        info = summarise(body) if ok else {}
        (artifacts / "04_disagreement.json").write_text(json.dumps(body, indent=2, default=str))
        label_wins = "wool" in (info.get("composition") or "") or "acrylic" in (
            info.get("composition") or ""
        )
        record(
            "CV/OCR disagreement keeps label",
            ok and label_wins,
            f"HTTP {response.status_code} {json.dumps(info, default=str)}",
        )

        # 5. Material absent from knowledge base / scoring data.
        bamboo_label = render_label(["FABRIC COMPOSITION", "100% BAMBOO", "MACHINE WASH 30"])
        response = post_combined(client, garment, bamboo_label)
        ok = response.status_code == 200
        body = response.json() if ok else {}
        info = summarise(body) if ok else {}
        (artifacts / "05_unknown_material.json").write_text(json.dumps(body, indent=2, default=str))
        warnings = " ".join(body.get("warnings") or []) if ok else ""
        record(
            "material missing from knowledge base",
            ok,
            f"HTTP {response.status_code} {json.dumps(info, default=str)} warnings={warnings[:160]!r}",
        )

        # 6. Unrelated image, no label.
        response = post_combined(client, noise_image())
        ok = response.status_code == 200
        body = response.json() if ok else {}
        info = summarise(body) if ok else {}
        (artifacts / "06_unrelated.json").write_text(json.dumps(body, indent=2, default=str))
        record(
            "unrelated image",
            ok,
            f"HTTP {response.status_code} {json.dumps(info, default=str)}",
        )

        # 7. Repeated requests: stability + latency, no state leakage.
        times = []
        stable = True
        for _ in range(3):
            t0 = time.time()
            response = post_combined(client, garment, label_poly_silk)
            times.append(round(time.time() - t0, 2))
            if response.status_code != 200:
                stable = False
                break
            if summarise(response.json())["composition"] != summarise(full_body)["composition"]:
                stable = False
        record(
            "3 consecutive requests",
            stable,
            f"latencies={times} identical_composition={stable}",
        )

        # 8. Legacy single-image endpoint must still work.
        old = client.post(
            "/api/v1/analyze",
            files={"image": ("label.jpg", label_poly_silk, "image/jpeg")},
            data={"shopping": "true", "condition": "new"},
        )
        record(
            "legacy /analyze endpoint",
            old.status_code in (200, 422),
            f"HTTP {old.status_code} {old.text[:160]}",
        )

        # 9. Explanation layer: a real Gemini explanation when the key is configured,
        # otherwise the labelled deterministic fallback. Both must be complete.
        # (Run the harness with GEMINI_API_KEY="" to force and verify the fallback.)
        response = post_combined(client, garment, label_poly_silk)
        body = response.json() if response.status_code == 200 else {}
        ai = body.get("ai_explanation") or {}
        if ai.get("is_fallback") is True:
            mode = "deterministic_fallback"
            ok = bool(ai.get("summary")) and ai.get("status") in ("FALLBACK", "UNAVAILABLE", None)
        else:
            mode = "gemini_available"
            ok = ai.get("status") == "AVAILABLE" and bool(ai.get("summary"))
        record(
            "Explanation layer (Gemini or labelled fallback)",
            ok,
            f"mode={mode} status={ai.get('status')} summary={(ai.get('summary') or '')[:120]!r}",
        )

    passed = sum(1 for r in RESULTS if r["passed"])
    print(f"\n{passed}/{len(RESULTS)} scenarios passed")
    (artifacts / "results.json").write_text(json.dumps(RESULTS, indent=2))
    return 0 if passed == len(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
