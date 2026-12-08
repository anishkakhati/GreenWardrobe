"""Main Analysis Orchestration Service for GreenWardrobe.

Phase 7 refactor: accepts ONE image, classifies it as GARMENT or LABEL,
routes it to the correct pipeline branch, then converges into the shared
analysis pipeline.

Pipeline flow
-------------
Single UploadFile
    ↓
ImageService.validate_and_process_upload()     ← validation, security
    ↓
ImageTypeClassifier.classify()                 ← GARMENT | LABEL | UNKNOWN
    ↓
  LABEL → OCR branch   │   GARMENT → Vision branch   │   UNKNOWN → reject
    ↓                   │       ↓                      │
normalization_service.execute_pipeline()       ← converges both paths
    ↓
GeminiService.explain_analysis()               ← optional explanation
    ↓
AnalysisResponse
"""

import asyncio
from typing import Any, Optional

from fastapi import UploadFile

from app.core.exceptions import ImageClassificationError, ImageValidationError
from app.core.logging import logger
from app.core.config import settings
from app.integrations.image_type_classifier import (
    IMAGE_TYPE_GARMENT,
    IMAGE_TYPE_LABEL,
    IMAGE_TYPE_UNKNOWN,
    BaseImageTypeClassifier,
    ClassificationResult,
    get_default_classifier,
)
from app.schemas.common import AnalysisSource
from app.schemas.response import (
    AnalysisImageInfo,
    AnalysisResponse,
    ImageClassificationMetadata,
    ImagePairMetadata,
)
from app.services.evidence_service import build_evidence, find_alternatives
from app.services.gemini_service import GeminiService, gemini_service
from app.services.image_service import ProcessedImage, image_service
from app.services.normalization_service import normalization_service


class AnalysisService:
    """Orchestrates single-image garment environmental analysis and AI explanation."""

    def __init__(
        self,
        gemini_svc: Optional[GeminiService] = None,
        classifier: Optional[BaseImageTypeClassifier] = None,
    ):
        self._gemini_svc = gemini_svc or gemini_service
        self._classifier = classifier or get_default_classifier()

    # ------------------------------------------------------------------
    # Public entry point (new single-image contract)
    # ------------------------------------------------------------------

    async def analyze_image(
        self,
        image_file: UploadFile,
        *,
        shopping: bool = True,
        second_hand_available: bool = False,
        condition: str = "new",
        # Optional adapter overrides for testing
        ocr_adapter_instance: Optional[Any] = None,
        vision_adapter_instance: Optional[Any] = None,
        knowledge_adapter_instance: Optional[Any] = None,
        scoring_adapter_instance: Optional[Any] = None,
        gemini_service_instance: Optional[Any] = None,
        classifier_instance: Optional[BaseImageTypeClassifier] = None,
    ) -> AnalysisResponse:
        """Validate, classify, route, and analyse a single uploaded image.

        Parameters
        ----------
        image_file:
            The single uploaded image (JPEG / PNG / WEBP, ≤ 10 MB).
        shopping:
            True if the user is evaluating the item before purchase.
        second_hand_available:
            True if second-hand alternatives are known to be available.
        condition:
            Garment condition: ``"new"``, ``"used"``, or ``"damaged"``.
        """
        if not image_file:
            raise ImageValidationError(
                "Missing required image field.", status_code=400
            )

        proc_image: Optional[ProcessedImage] = None

        try:
            # ── Step 1: Validate & process upload (CPU offloaded to thread) ──────
            contents = await image_file.read(settings.MAX_UPLOAD_SIZE_BYTES + 1)
            proc_image = await asyncio.to_thread(
                image_service.process_image,
                data=contents,
                filename=image_file.filename,
                content_type=image_file.content_type,
            )

            # ── Step 2: Classify image type (CPU offloaded to thread) ────────────
            classifier = classifier_instance or self._classifier
            classification: ClassificationResult = await asyncio.to_thread(
                classifier.classify, proc_image
            )

            logger.info(
                "Image '%s' classified as %s (confidence=%.3f, classifier=%s)",
                proc_image.metadata.filename,
                classification.image_type,
                classification.confidence,
                classification.classifier_name,
            )

            # ── Step 3: Reject UNKNOWN images ─────────────────────────────
            if classification.image_type == IMAGE_TYPE_UNKNOWN:
                raise ImageClassificationError(
                    message=(
                        "The uploaded image could not be confidently classified as a garment photograph "
                        "or a clothing label photograph (confidence="
                        f"{classification.confidence:.2f}, threshold="
                        f"{classifier.confidence_threshold:.2f}). "
                        "Please upload a clear, well-lit photograph of either the garment fabric surface "
                        "or the inner care/composition label."
                    ),
                    status_code=422,
                    details={
                        "image_type": IMAGE_TYPE_UNKNOWN,
                        "confidence": classification.confidence,
                        "threshold": classifier.confidence_threshold,
                        "classifier": classification.classifier_name,
                        "reasoning": classification.reasoning,
                    },
                )

            # ── Step 4: Route to the correct pipeline branch ───────────────
            image_bytes = proc_image.raw_bytes
            filename = proc_image.metadata.filename

            label_bytes: Optional[bytes] = None
            garment_bytes: Optional[bytes] = None
            label_filename: str = "label.jpg"
            garment_filename: str = "garment.jpg"

            if classification.image_type == IMAGE_TYPE_LABEL:
                label_bytes = image_bytes
                label_filename = filename
                analysis_source = "OCR"
            else:  # IMAGE_TYPE_GARMENT
                garment_bytes = image_bytes
                garment_filename = filename
                analysis_source = "VISION"

            # ── Step 5: Run shared analysis pipeline ───────────────────────
            pipeline_response: AnalysisResponse = (
                await normalization_service.execute_pipeline(
                    label_image_bytes=label_bytes,
                    label_filename=label_filename,
                    garment_image_bytes=garment_bytes,
                    garment_filename=garment_filename,
                    shopping=shopping,
                    second_hand_available=second_hand_available,
                    condition=condition,
                    ocr_adapter_instance=ocr_adapter_instance,
                    vision_adapter_instance=vision_adapter_instance,
                    knowledge_adapter_instance=knowledge_adapter_instance,
                    scoring_adapter_instance=scoring_adapter_instance,
                )
            )

        finally:
            # Guaranteed cleanup
            if proc_image is not None:
                try:
                    proc_image.cleanup()
                except Exception as e:
                    logger.debug("Error during image cleanup: %s", e)

        # ── Step 6: Attach image-classification metadata to response ───────
        pipeline_response.image_classification = ImageClassificationMetadata(
            image_type=classification.image_type,
            classification_confidence=classification.confidence,
            classifier_name=classification.classifier_name,
            analysis_source=analysis_source,
            classification_reasoning=classification.reasoning,
        )

        # ── Step 7: Gemini explanation layer ───────────────────────────────
        gem_svc = gemini_service_instance or self._gemini_svc
        try:
            explanation = await gem_svc.explain_analysis(
                product=pipeline_response.product,
                environmental_data=pipeline_response.environmental_data,
                impact_assessment=pipeline_response.impact_assessment,
                confidence=pipeline_response.confidence,
                warnings=pipeline_response.warnings,
                limitations=pipeline_response.limitations,
            )
        except Exception as e:
            logger.warning("Gemini explanation layer failed: %s", e)
            explanation = gem_svc.generate_fallback_explanation(
                analysis_data={
                    "product": pipeline_response.product.model_dump(mode="json"),
                    "environmental_data": {
                        k: v.model_dump(mode="json")
                        for k, v in pipeline_response.environmental_data.items()
                    },
                    "impact_assessment": pipeline_response.impact_assessment.model_dump(
                        mode="json"
                    ),
                    "warnings": pipeline_response.warnings,
                    "limitations": pipeline_response.limitations,
                },
                reason=f"Explanation layer error: {str(e)}",
                status="UNAVAILABLE",
            )

        # ── Step 8: Attach explanation & update metadata ───────────────────
        pipeline_response.ai_explanation = explanation
        pipeline_response.metadata.gemini_model = gem_svc.adapter.model_name
        pipeline_response.metadata.explanation_status = explanation.status

        return pipeline_response

    # ------------------------------------------------------------------
    # Combined garment + care-label entry point
    # ------------------------------------------------------------------

    async def analyze_combined(
        self,
        garment_file: UploadFile,
        label_file: Optional[UploadFile] = None,
        *,
        shopping: bool = True,
        second_hand_available: bool = False,
        condition: str = "new",
        ocr_adapter_instance: Optional[Any] = None,
        vision_adapter_instance: Optional[Any] = None,
        knowledge_adapter_instance: Optional[Any] = None,
        scoring_adapter_instance: Optional[Any] = None,
        gemini_service_instance: Optional[Any] = None,
        classifier_instance: Optional[BaseImageTypeClassifier] = None,
    ) -> AnalysisResponse:
        """Analyse a garment photograph together with its care-label photograph.

        The caller explicitly declares which image is which, so the heuristic
        image-type classifier is used only as an advisory signal (never as a
        gate). Both images are validated independently, processed by their own
        module, and combined by the evidence-fusion pipeline.
        """
        if garment_file is None:
            raise ImageValidationError(
                "Missing required garment_image file.", status_code=400
            )

        proc_garment: Optional[ProcessedImage] = None
        proc_label: Optional[ProcessedImage] = None
        advisory_warnings = []

        try:
            garment_bytes = await garment_file.read(settings.MAX_UPLOAD_SIZE_BYTES + 1)
            proc_garment = await asyncio.to_thread(
                image_service.process_image,
                data=garment_bytes,
                filename=garment_file.filename,
                content_type=garment_file.content_type,
            )

            if label_file is not None:
                label_bytes = await label_file.read(settings.MAX_UPLOAD_SIZE_BYTES + 1)
                proc_label = await asyncio.to_thread(
                    image_service.process_image,
                    data=label_bytes,
                    filename=label_file.filename,
                    content_type=label_file.content_type,
                )

            classifier = classifier_instance or self._classifier
            garment_class: Optional[ClassificationResult] = None
            label_class: Optional[ClassificationResult] = None
            try:
                garment_class = await asyncio.to_thread(
                    classifier.classify, proc_garment
                )
                if proc_label is not None:
                    label_class = await asyncio.to_thread(classifier.classify, proc_label)
            except Exception as e:  # advisory only
                logger.warning("Advisory image classification failed: %s", e)

            if (
                garment_class is not None
                and garment_class.image_type == IMAGE_TYPE_LABEL
                and garment_class.is_above_threshold
            ):
                advisory_warnings.append(
                    "The garment photograph looks like a care-label close-up. Visual "
                    "fabric identification may be inaccurate; the label composition is "
                    "still used as the authoritative source."
                )
            if (
                label_class is not None
                and label_class.image_type == IMAGE_TYPE_GARMENT
                and label_class.is_above_threshold
            ):
                advisory_warnings.append(
                    "The label photograph does not look like a printed care label. "
                    "Text extraction may fail; check that the composition text is sharp "
                    "and legible."
                )
            if proc_label is None:
                advisory_warnings.append(
                    "No care-label photograph was supplied. Material composition is "
                    "based on visual identification only, so exact fiber percentages "
                    "are unknown."
                )

            logger.info(
                "Combined analysis: garment='%s' (%s), label='%s' (%s)",
                proc_garment.metadata.filename,
                garment_class.image_type if garment_class else "n/a",
                proc_label.metadata.filename if proc_label else "none",
                label_class.image_type if label_class else "n/a",
            )

            pipeline_response: AnalysisResponse = (
                await normalization_service.execute_pipeline(
                    garment_image_bytes=proc_garment.raw_bytes,
                    garment_filename=proc_garment.metadata.filename,
                    label_image_bytes=(
                        proc_label.raw_bytes if proc_label is not None else None
                    ),
                    label_filename=(
                        proc_label.metadata.filename if proc_label else "label.jpg"
                    ),
                    shopping=shopping,
                    second_hand_available=second_hand_available,
                    condition=condition,
                    ocr_adapter_instance=ocr_adapter_instance,
                    vision_adapter_instance=vision_adapter_instance,
                    knowledge_adapter_instance=knowledge_adapter_instance,
                    scoring_adapter_instance=scoring_adapter_instance,
                )
            )

            response_images = ImagePairMetadata(
                garment=self._image_info("GARMENT", proc_garment, garment_class),
                label=(
                    self._image_info("LABEL", proc_label, label_class)
                    if proc_label is not None
                    else None
                ),
                garment_supplied=True,
                label_supplied=proc_label is not None,
            )
            pipeline_response.images = response_images
            pipeline_response.warnings = list(
                dict.fromkeys(pipeline_response.warnings + advisory_warnings)
            )

            if proc_label is None:
                pipeline_response.limitations.append(
                    "Without a care-label photograph, blend percentages cannot be "
                    "verified; visual identification only suggests a dominant fiber."
                )

            # Keep the legacy single-image metadata field meaningful for clients.
            analysis_source = (
                "OCR+VISION"
                if proc_label is not None and pipeline_response.product.visual_prediction
                else ("OCR" if proc_label is not None else "VISION")
            )
            if label_class is not None:
                pipeline_response.image_classification = ImageClassificationMetadata(
                    image_type=IMAGE_TYPE_LABEL,
                    classification_confidence=label_class.confidence,
                    classifier_name=label_class.classifier_name,
                    analysis_source=analysis_source,
                    classification_reasoning=label_class.reasoning,
                )
            elif garment_class is not None:
                pipeline_response.image_classification = ImageClassificationMetadata(
                    image_type=garment_class.image_type,
                    classification_confidence=garment_class.confidence,
                    classifier_name=garment_class.classifier_name,
                    analysis_source=analysis_source,
                    classification_reasoning=garment_class.reasoning,
                )

        finally:
            for proc in (proc_garment, proc_label):
                if proc is not None:
                    try:
                        proc.cleanup()
                    except Exception as e:  # pragma: no cover - defensive
                        logger.debug("Image cleanup error: %s", e)

        return await self._attach_explanation(
            pipeline_response, gemini_service_instance
        )

    @staticmethod
    def _image_info(
        role: str,
        proc: ProcessedImage,
        classification: Optional[ClassificationResult],
    ) -> AnalysisImageInfo:
        """Build response metadata for one submitted image."""
        return AnalysisImageInfo(
            role=role,
            filename=proc.metadata.filename,
            format=proc.metadata.format,
            width=proc.metadata.width,
            height=proc.metadata.height,
            size_bytes=proc.metadata.size_bytes,
            image_type=(classification.image_type if classification else None),
            image_type_confidence=(classification.confidence if classification else None),
        )

    async def _attach_explanation(
        self,
        pipeline_response: AnalysisResponse,
        gemini_service_instance: Optional[Any] = None,
    ) -> AnalysisResponse:
        """Attach the Gemini explanation, falling back to the deterministic text."""
        gem_svc = gemini_service_instance or self._gemini_svc
        try:
            explanation = await gem_svc.explain_analysis(
                product=pipeline_response.product,
                environmental_data=pipeline_response.environmental_data,
                impact_assessment=pipeline_response.impact_assessment,
                confidence=pipeline_response.confidence,
                warnings=pipeline_response.warnings,
                limitations=pipeline_response.limitations,
            )
        except Exception as e:
            logger.warning("Gemini explanation layer failed: %s", e)
            explanation = gem_svc.generate_fallback_explanation(
                analysis_data={
                    "product": pipeline_response.product.model_dump(mode="json"),
                    "environmental_data": {
                        k: v.model_dump(mode="json")
                        for k, v in pipeline_response.environmental_data.items()
                    },
                    "impact_assessment": pipeline_response.impact_assessment.model_dump(
                        mode="json"
                    ),
                    "warnings": pipeline_response.warnings,
                    "limitations": pipeline_response.limitations,
                },
                reason=f"Explanation layer error: {str(e)}",
                status="UNAVAILABLE",
            )

        pipeline_response.ai_explanation = explanation
        pipeline_response.metadata.gemini_model = gem_svc.adapter.model_name
        pipeline_response.metadata.explanation_status = explanation.status
        return pipeline_response

    # ------------------------------------------------------------------
    # Legacy two-image entry point (preserved for backward compatibility
    # and existing test coverage — delegates to the shared pipeline directly)
    # ------------------------------------------------------------------

    async def analyze_garment(
        self,
        label_file: UploadFile,
        garment_file: UploadFile,
        *,
        shopping: bool = True,
        second_hand_available: bool = False,
        condition: str = "new",
        ocr_adapter_instance: Optional[Any] = None,
        vision_adapter_instance: Optional[Any] = None,
        knowledge_adapter_instance: Optional[Any] = None,
        scoring_adapter_instance: Optional[Any] = None,
        gemini_service_instance: Optional[Any] = None,
    ) -> AnalysisResponse:
        """Legacy two-image entry point preserved for existing test coverage.

        .. deprecated::
            Use :meth:`analyze_image` for the new single-image workflow.
            This method is maintained so that all 122 existing tests continue
            to pass without modification.
        """
        if not label_file:
            raise ImageValidationError(
                "Missing required label_image file.", status_code=400
            )
        if not garment_file:
            raise ImageValidationError(
                "Missing required garment_image file.", status_code=400
            )

        proc_label: Optional[ProcessedImage] = None
        proc_garment: Optional[ProcessedImage] = None

        try:
            proc_label = await image_service.validate_and_process_upload(label_file)
            proc_garment = await image_service.validate_and_process_upload(garment_file)

            label_bytes = proc_label.raw_bytes
            garment_bytes = proc_garment.raw_bytes
            label_filename = proc_label.metadata.filename
            garment_filename = proc_garment.metadata.filename

            pipeline_response: AnalysisResponse = (
                await normalization_service.execute_pipeline(
                    label_image_bytes=label_bytes,
                    label_filename=label_filename,
                    garment_image_bytes=garment_bytes,
                    garment_filename=garment_filename,
                    shopping=shopping,
                    second_hand_available=second_hand_available,
                    condition=condition,
                    ocr_adapter_instance=ocr_adapter_instance,
                    vision_adapter_instance=vision_adapter_instance,
                    knowledge_adapter_instance=knowledge_adapter_instance,
                    scoring_adapter_instance=scoring_adapter_instance,
                )
            )
        finally:
            if proc_label is not None:
                try:
                    proc_label.cleanup()
                except Exception as e:
                    logger.debug("Error during proc_label cleanup: %s", e)
            if proc_garment is not None:
                try:
                    proc_garment.cleanup()
                except Exception as e:
                    logger.debug("Error during proc_garment cleanup: %s", e)

        gem_svc = gemini_service_instance or self._gemini_svc
        try:
            explanation = await gem_svc.explain_analysis(
                product=pipeline_response.product,
                environmental_data=pipeline_response.environmental_data,
                impact_assessment=pipeline_response.impact_assessment,
                confidence=pipeline_response.confidence,
                warnings=pipeline_response.warnings,
                limitations=pipeline_response.limitations,
            )
        except Exception as e:
            logger.warning("Gemini explanation layer failed: %s", e)
            explanation = gem_svc.generate_fallback_explanation(
                analysis_data={
                    "product": pipeline_response.product.model_dump(mode="json"),
                    "environmental_data": {
                        k: v.model_dump(mode="json")
                        for k, v in pipeline_response.environmental_data.items()
                    },
                    "impact_assessment": pipeline_response.impact_assessment.model_dump(
                        mode="json"
                    ),
                    "warnings": pipeline_response.warnings,
                    "limitations": pipeline_response.limitations,
                },
                reason=f"Explanation layer error: {str(e)}",
                status="UNAVAILABLE",
            )

        pipeline_response.ai_explanation = explanation
        pipeline_response.metadata.gemini_model = gem_svc.adapter.model_name
        pipeline_response.metadata.explanation_status = explanation.status

        return pipeline_response


# Global default analysis service instance
analysis_service = AnalysisService()
