"""Tests for the combined garment + care-label pipeline and evidence fusion.

These tests exercise real OCR parsing, real scoring, and real evidence fusion.
Perception models are replaced by injected fakes so the tests never download
weights or depend on PyTorch being available on the test machine.
"""

import io
import pytest
from PIL import Image
from fastapi.testclient import TestClient

from app.integrations.ocr_adapter import ocr_adapter
from app.integrations.teammate_modules.ocr.text_parser import parse_composition
from app.integrations.vision_adapter import vision_adapter
from app.main import app
from app.schemas.response import OCRCompositionItem, OCRResult, VisionPrediction
from app.services.gemini_service import gemini_service
from app.services.normalization_service import NormalizationService, normalization_service


def _jpeg_bytes(color="white", size=(320, 240)) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", size, color=color).save(buffer, format="JPEG")
    return buffer.getvalue()


# ---------------------------------------------------------------------------
# OCR text parsing
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "text,expected",
    [
        ("100% COTTON", {"COTTON": [100.0]}),
        ("65% POLYESTER 35% COTTON", {"POLYESTER": [65.0], "COTTON": [35.0]}),
        ("50% WOOL 50% ACRYLIC", {"WOOL": [50.0], "ACRYLIC": [50.0]}),
        ("100% LINEN", {"LINEN": [100.0]}),
        ("100% POLYESTER", {"POLYESTER": [100.0]}),
        ("COTTON 80% ELASTANE 20%", {"COTTON": [80.0], "ELASTANE": [20.0]}),
        ("MACHINE WASH 30°\n65% POLYESTER\n35% COTTON", {"POLYESTER": [65.0], "COTTON": [35.0]}),
    ],
)
def test_parse_composition_variants(text, expected):
    assert parse_composition(text) == expected


def test_parse_composition_ignores_washing_instructions_only():
    assert parse_composition("MACHINE WASH COLD - DO NOT BLEACH - TUMBLE DRY LOW") == {}


# ---------------------------------------------------------------------------
# Evidence fusion scenarios
# ---------------------------------------------------------------------------

def test_reconcile_agreement_is_hybrid():
    ocr = OCRResult(
        composition=[OCRCompositionItem(material="Cotton", percentage=100.0)],
        confidence=0.9,
        raw_text="100% COTTON",
    )
    vision = VisionPrediction(predicted_material="cotton", confidence=0.81)
    composition, source, status, warnings = NormalizationService.reconcile_findings(
        ocr_result=ocr, vision_result=vision
    )
    assert composition is not None
    assert source.value == "hybrid"
    assert status == "AGREED"
    assert composition.materials[0].percentage == 100.0


def test_reconcile_disagreement_keeps_label_and_flags():
    ocr = OCRResult(
        composition=[OCRCompositionItem(material="Cotton", percentage=100.0)],
        confidence=0.9,
        raw_text="100% COTTON",
    )
    vision = VisionPrediction(predicted_material="polyester", confidence=0.78)
    composition, source, status, warnings = NormalizationService.reconcile_findings(
        ocr_result=ocr, vision_result=vision
    )
    assert composition.materials[0].name == "cotton"
    assert source.value == "ocr_label"
    assert status == "DISCREPANCY_FLAGGED"
    assert any("Discrepancy" in w for w in warnings)


def test_reconcile_ocr_only_and_vision_only_and_both_failed():
    ocr = OCRResult(
        composition=[OCRCompositionItem(material="Wool", percentage=100.0)],
        confidence=0.7,
    )
    _, source, status, _ = NormalizationService.reconcile_findings(ocr_result=ocr)
    assert (source.value, status) == ("ocr_label", "OCR_ONLY")

    vision = VisionPrediction(predicted_material="linen", confidence=0.6)
    comp, source, status, warnings = NormalizationService.reconcile_findings(
        vision_result=vision
    )
    assert comp.materials[0].name == "linen"
    assert (source.value, status) == ("computer_vision", "VISION_FALLBACK")
    assert any("Label unreadable" in w for w in warnings)

    comp, source, status, _ = NormalizationService.reconcile_findings(
        ocr_result=OCRResult(unreadable=True), vision_result=None
    )
    assert comp is None
    assert (source.value, status) == ("unknown", "BOTH_FAILED")


def test_evidence_attribution_marks_label_vs_visual():
    ocr = OCRResult(
        composition=[
            OCRCompositionItem(material="Polyester", percentage=65.0),
            OCRCompositionItem(material="Cotton", percentage=35.0),
        ],
        confidence=0.88,
        raw_text="65% POLYESTER 35% COTTON",
    )
    vision = VisionPrediction(predicted_material="polyester", confidence=0.7)
    composition, source, _, _ = NormalizationService.reconcile_findings(
        ocr_result=ocr, vision_result=vision
    )

    from app.services.evidence_service import build_evidence

    evidence = {e.material: e for e in build_evidence(composition, ocr, vision, source)}
    assert evidence["polyester"].evidence_source == "care_label_ocr"
    assert evidence["polyester"].vision_supported is True
    assert evidence["cotton"].evidence_source == "care_label_ocr"
    assert evidence["cotton"].vision_supported is False


# ---------------------------------------------------------------------------
# Environmental scoring + alternatives
# ---------------------------------------------------------------------------

def test_scoring_accepts_blend_and_reports_coverage():
    from app.integrations.scoring_adapter import scoring_adapter

    result = scoring_adapter.calculate_impact(
        {"polyester": 65.0, "cotton": 35.0}, shopping=True
    )
    assert result.overall_impact_score is not None
    assert 0 <= result.overall_impact_score <= 100
    assert result.breakdown is not None
    assert result.data_coverage is not None


def test_scoring_rejects_incomplete_composition():
    from app.core.exceptions import ScoringError
    from app.integrations.scoring_adapter import scoring_adapter

    with pytest.raises(ScoringError):
        scoring_adapter.calculate_impact({"cotton": 65.0})


def test_alternatives_are_scored_with_same_engine():
    from app.integrations.knowledge_adapter import knowledge_adapter
    from app.integrations.scoring_adapter import scoring_adapter
    from app.schemas.response import Composition, Material
    from app.services.evidence_service import find_alternatives

    composition = Composition(
        materials=[Material(name="cotton", percentage=100.0)], confidence=0.9
    )
    baseline = scoring_adapter.calculate_impact({"cotton": 100.0}, shopping=True)
    alternatives = find_alternatives(
        composition, baseline, scoring_adapter, knowledge_adapter
    )
    assert alternatives, "Expected at least one scored alternative for cotton"
    for alt in alternatives:
        assert alt.is_comparable is True
        assert alt.reference_score is not None
        assert alt.score_delta is not None and alt.score_delta > 0
    scores = [a.reference_score for a in alternatives]
    assert scores == sorted(scores)


# ---------------------------------------------------------------------------
# Combined API endpoint
# ---------------------------------------------------------------------------

@pytest.fixture
def fake_perception():
    """Install deterministic OCR and vision fakes on the global adapters."""
    old_ocr = ocr_adapter._custom_extractor
    old_vision = vision_adapter._custom_predictor

    ocr_adapter._custom_extractor = lambda image: OCRResult(
        composition=[
            OCRCompositionItem(material="Polyester", percentage=65.0),
            OCRCompositionItem(material="Cotton", percentage=35.0),
        ],
        confidence=0.91,
        raw_text="65% POLYESTER 35% COTTON",
        unreadable=False,
    )
    vision_adapter._custom_predictor = lambda image: VisionPrediction(
        predicted_material="polyester",
        confidence=0.72,
        alternatives=["cotton"],
        probabilities={"polyester": 0.72, "cotton": 0.21},
    )
    try:
        yield
    finally:
        ocr_adapter._custom_extractor = old_ocr
        vision_adapter._custom_predictor = old_vision


def test_combined_endpoint_returns_fused_analysis(fake_perception, monkeypatch):
    monkeypatch.setattr(gemini_service.adapter, "_api_key", "")
    client = TestClient(app)

    response = client.post(
        "/api/v1/analyze/combined",
        files={
            "garment_image": ("garment.jpg", _jpeg_bytes("blue"), "image/jpeg"),
            "label_image": ("label.jpg", _jpeg_bytes("white"), "image/jpeg"),
        },
        data={"shopping": "true", "condition": "new"},
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["success"] is True
    assert body["images"]["garment_supplied"] is True
    assert body["images"]["label_supplied"] is True
    assert body["product"]["extracted_label_text"] == "65% POLYESTER 35% COTTON"

    materials = {m["name"]: m["percentage"] for m in body["product"]["composition"]["materials"]}
    assert materials == {"polyester": 65.0, "cotton": 35.0}

    assert body["impact_assessment"]["overall_impact_score"] is not None
    assert 0 <= body["impact_assessment"]["overall_impact_score"] <= 100
    assert body["impact_assessment"]["recommendation"]

    evidence = {item["material"]: item for item in body["evidence"]}
    assert evidence["polyester"]["evidence_source"] == "care_label_ocr"
    assert evidence["polyester"]["vision_supported"] is True

    assert isinstance(body["alternatives"], list)
    assert body["ai_explanation"]["is_fallback"] is True  # no Gemini key


def test_combined_endpoint_requires_garment_image(fake_perception):
    client = TestClient(app)
    response = client.post(
        "/api/v1/analyze/combined",
        files={"label_image": ("label.jpg", _jpeg_bytes(), "image/jpeg")},
    )
    assert response.status_code == 422


def test_combined_endpoint_rejects_corrupt_label(fake_perception):
    client = TestClient(app)
    response = client.post(
        "/api/v1/analyze/combined",
        files={
            "garment_image": ("garment.jpg", _jpeg_bytes(), "image/jpeg"),
            "label_image": ("label.jpg", b"not an image", "image/jpeg"),
        },
    )
    assert response.status_code == 400
    assert "invalid" in response.text.lower() or "corrupted" in response.text.lower()


def test_combined_endpoint_garment_only_partial(fake_perception, monkeypatch):
    monkeypatch.setattr(gemini_service.adapter, "_api_key", "")
    client = TestClient(app)
    response = client.post(
        "/api/v1/analyze/combined",
        files={"garment_image": ("garment.jpg", _jpeg_bytes("red"), "image/jpeg")},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["images"]["label_supplied"] is False
    assert any("No care-label" in w for w in body["warnings"])
    assert body["product"]["composition"]["materials"][0]["name"] == "polyester"
