"""Evidence fusion helpers: per-material attribution and alternative scoring.

This layer does not replace the scoring engine or invent numbers. It:
  1. Attributes every percentage in the final composition to its evidence
     source (care-label OCR, computer vision, or an explicit estimate).
  2. Re-runs the *same* environmental scoring engine on hypothetical
     substitutions (one detected fiber replaced by a candidate fiber at the
     same percentage) and ranks the results.

Alternatives are only reported when the scoring engine can score the
substituted blend; otherwise they are omitted rather than guessed.
"""

from typing import Any, Dict, Iterable, List, Optional

from app.core.logging import logger
from app.integrations.teammate_modules.knowledge.material_database import (
    get_material_profile,
)
from app.schemas.common import AnalysisSource
from app.schemas.response import (
    Composition,
    MaterialAlternative,
    MaterialEvidenceItem,
    OCRResult,
    ScoringResult,
    VisionPrediction,
)
from app.services.normalization_service import NormalizationService


# Candidate substitution pools. Only candidates present in the scoring
# dataset are ever evaluated; the rest are silently skipped.
_ALTERNATIVE_CANDIDATES: Dict[str, List[str]] = {
    "cotton": ["organic_cotton", "linen", "hemp", "lyocell", "modal"],
    "organic_cotton": ["linen", "hemp", "lyocell"],
    "polyester": ["lyocell", "modal", "organic_cotton", "linen"],
    "nylon": ["lyocell", "organic_cotton", "modal"],
    "acrylic": ["wool", "organic_cotton", "lyocell"],
    "wool": ["organic_cotton", "lyocell", "hemp"],
    "cashmere": ["wool", "organic_cotton"],
    "silk": ["organic_cotton", "lyocell"],
    "viscose": ["lyocell", "modal", "organic_cotton"],
    "modal": ["lyocell", "organic_cotton"],
    "lyocell": ["organic_cotton", "linen", "hemp"],
    "linen": ["organic_cotton", "hemp"],
    "hemp": ["linen", "organic_cotton"],
    "elastane": ["lyocell", "nylon"],
    "leather": ["organic_cotton", "hemp", "linen"],
}

_CATEGORY_LABELS = {
    "water": "water consumption",
    "carbon": "carbon emissions",
    "energy": "energy demand",
    "chemicals": "chemical intensity",
    "microfibres": "microfibre shedding",
    "waste": "end-of-life waste",
}


def _canonical(name: str) -> str:
    return NormalizationService.canonicalize_material_name(name)


def build_evidence(
    composition: Optional[Composition],
    ocr_result: Optional[OCRResult],
    vision_result: Optional[VisionPrediction],
    source: AnalysisSource,
) -> List[MaterialEvidenceItem]:
    """Attribute each composition percentage to its supporting evidence."""
    if composition is None or not composition.materials:
        return []

    ocr_materials = set()
    if ocr_result is not None and ocr_result.composition:
        ocr_materials = {_canonical(item.material) for item in ocr_result.composition}

    cv_material = None
    if vision_result is not None and vision_result.predicted_material:
        cv_material = _canonical(vision_result.predicted_material)

    evidence: List[MaterialEvidenceItem] = []
    for material in composition.materials:
        key = _canonical(material.name)
        ocr_supported = key in ocr_materials
        vision_supported = cv_material is not None and cv_material == key

        if ocr_supported:
            evidence_source = "care_label_ocr"
            note = "Percentage read from the care/composition label."
        elif source == AnalysisSource.COMPUTER_VISION:
            evidence_source = "computer_vision"
            note = (
                "Estimated from the surface image only; no label percentage was "
                "available for this fiber."
            )
        else:
            evidence_source = "estimated"
            note = "Derived during evidence reconciliation; treat as uncertain."

        if ocr_supported and cv_material is not None and not vision_supported:
            note = (
                note
                + " Visual identification did not confirm this fiber; label data is authoritative."
            )

        evidence.append(
            MaterialEvidenceItem(
                material=key,
                percentage=round(float(material.percentage), 2),
                evidence_source=evidence_source,
                ocr_supported=ocr_supported,
                vision_supported=vision_supported,
                note=note,
            )
        )

    return evidence


def _improved_dimensions(
    baseline: Optional[ScoringResult], alternative_scores: Dict[str, Optional[float]]
) -> List[str]:
    """Name impact dimensions that improve by at least 5 points vs. the baseline."""
    if baseline is None or baseline.breakdown is None:
        return []

    improved: List[str] = []
    for category, label in _CATEGORY_LABELS.items():
        base_indicator = getattr(baseline.breakdown, category, None)
        alt_value = alternative_scores.get(category)
        if base_indicator is None or alt_value is None:
            continue
        if base_indicator.score - float(alt_value) >= 5.0:
            improved.append(label)
    return improved


def find_alternatives(
    composition: Optional[Composition],
    baseline: ScoringResult,
    scorer_adapter: Any,
    knowledge_adapter: Any,
    max_results: int = 4,
) -> List[MaterialAlternative]:
    """Score fiber substitutions with the existing engine and rank them.

    A substitution keeps every other fiber and every percentage unchanged, so
    the comparison is apples-to-apples within the same model.
    """
    if composition is None or not composition.materials:
        return []
    if baseline.overall_impact_score is None:
        return []

    score_raw = getattr(scorer_adapter, "score_raw", None)
    if score_raw is None:
        return []

    baseline_score = float(baseline.overall_impact_score)
    existing = {_canonical(m.name) for m in composition.materials}
    candidates: List[MaterialAlternative] = []

    for material in composition.materials:
        key = _canonical(material.name)
        for candidate in _ALTERNATIVE_CANDIDATES.get(key, []):
            if candidate in existing or candidate == key:
                continue

            swapped = {
                _canonical(m.name): float(m.percentage) for m in composition.materials
            }
            swapped.pop(key, None)
            swapped[candidate] = swapped.get(candidate, 0.0) + float(material.percentage)

            result = score_raw(swapped)
            if result is None:
                continue

            alt_score = float(result["overall_score"])
            if alt_score >= baseline_score - 1.0:
                # Not meaningfully better under this model.
                continue

            profile = get_material_profile(candidate)
            tradeoffs: List[str] = []
            display_name = candidate.replace("_", " ").title()
            source_reference = None
            if profile is not None:
                custom = profile.custom_indicators or {}
                display_name = custom.get("display_name") or display_name
                cons = custom.get("cons")
                if cons:
                    tradeoffs.append(cons)
                if profile.microplastic_shedding_risk:
                    tradeoffs.append(
                        f"Microfibre shedding risk: {profile.microplastic_shedding_risk}."
                    )
                source_reference = profile.source_reference
            else:
                tradeoffs.append(
                    "No knowledge-base profile is available for this fiber; only the "
                    "scoring dataset was used."
                )

            candidates.append(
                MaterialAlternative(
                    material=candidate,
                    display_name=display_name,
                    replaces=key,
                    reason=(
                        f"Substituting {display_name} for "
                        f"{key.replace('_', ' ')} lowers the modelled impact score "
                        f"from {baseline_score:.1f} to {alt_score:.1f}."
                    ),
                    improved_dimensions=_improved_dimensions(
                        baseline, result.get("category_scores") or {}
                    ),
                    tradeoffs=tradeoffs,
                    reference_score=round(alt_score, 2),
                    baseline_score=round(baseline_score, 2),
                    score_delta=round(baseline_score - alt_score, 2),
                    data_coverage=result.get("data_coverage"),
                    source_reference=source_reference,
                    is_comparable=True,
                )
            )

    # Deduplicate by candidate material, keep the best-performing substitution.
    best: Dict[str, MaterialAlternative] = {}
    for alt in candidates:
        current = best.get(alt.material)
        if current is None or (alt.reference_score or 100.0) < (current.reference_score or 100.0):
            best[alt.material] = alt

    ranked = sorted(
        best.values(), key=lambda a: a.reference_score if a.reference_score is not None else 100.0
    )[:max_results]

    return ranked
