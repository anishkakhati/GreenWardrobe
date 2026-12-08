// src/components/AnalysisResults.jsx
// Full combined result: garment + label evidence, composition, computer vision,
// environmental score, recommendation, eco-friendly alternatives and explanation.

import React, { useState } from "react";
import {
  Shirt,
  Tag,
  Sprout,
  AlertTriangle,
  ArrowRight,
  Microscope,
  Leaf,
  ShieldCheck,
  ScanText,
} from "lucide-react";
import EnvironmentalImpact from "./EnvironmentalImpact.jsx";
import Recommendations from "./Recommendations.jsx";

const SOURCE_LABEL = {
  care_label_ocr: "Care label (OCR)",
  computer_vision: "Visual estimate",
  estimated: "Estimated",
};

function EvidenceBadge({ item }) {
  const source = SOURCE_LABEL[item.evidence_source] || item.evidence_source;
  const tone =
    item.evidence_source === "care_label_ocr"
      ? "bg-emerald-50 text-emerald-800 border-emerald-200"
      : item.evidence_source === "computer_vision"
        ? "bg-sky-50 text-sky-800 border-sky-200"
        : "bg-amber-50 text-amber-900 border-amber-200";
  return (
    <span className={`px-2 py-0.5 rounded-md border text-[10px] font-semibold ${tone}`}>
      {source}
    </span>
  );
}

function CompositionPanel({ result }) {
  const composition = result.fabricComposition || [];
  const evidence = result.evidence || [];
  const isOcr = String(result.compositionSource || "").includes("ocr");

  return (
    <section className="bg-white rounded-2xl border border-emerald-100 shadow-sm p-6 space-y-4">
      <div className="flex items-center gap-2">
        <Microscope className="w-4 h-4 text-emerald-600" />
        <h3 className="text-lg font-bold text-gray-900">Detected composition</h3>
      </div>

      {composition.length ? (
        <div className="space-y-2">
          {composition.map((item, index) => {
            const key = String(item.material);
            const evidenceItem = evidence.find((e) => e.material === key);
            return (
              <div
                key={`${key}-${index}`}
                className="p-3 rounded-xl bg-gray-50 border border-gray-100"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-gray-900 capitalize">
                    {key.replaceAll("_", " ")}
                  </span>
                  <span className="text-sm font-bold text-gray-900">{item.percentage}%</span>
                </div>
                <div className="flex flex-wrap items-center gap-2 mt-1.5">
                  {evidenceItem ? (
                    <EvidenceBadge item={evidenceItem} />
                  ) : (
                    <span className="text-[10px] text-gray-500">No evidence attribution</span>
                  )}
                  {evidenceItem?.vision_supported && (
                    <span className="text-[10px] text-sky-700 font-medium">
                      visual prediction agrees
                    </span>
                  )}
                  {evidenceItem?.note && (
                    <span className="text-[11px] text-gray-500">{evidenceItem.note}</span>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      ) : (
        <p className="text-sm text-amber-800 bg-amber-50 border border-amber-200 rounded-xl p-3">
          No composition could be established from the supplied images. Add a legible
          care-label photo to extract fiber percentages.
        </p>
      )}

      <dl className="grid grid-cols-2 gap-2 text-xs text-gray-600">
        <div>
          <dt className="text-gray-500">Composition source</dt>
          <dd className="font-semibold text-gray-900">
            {result.compositionSource || "unknown"}
          </dd>
        </div>
        <div>
          <dt className="text-gray-500">Extraction confidence</dt>
          <dd className="font-semibold text-gray-900">
            {result.compositionConfidence != null
              ? `${Math.round(result.compositionConfidence * 100)}%`
              : "Not available"}
          </dd>
        </div>
        <div>
          <dt className="text-gray-500">Evidence status</dt>
          <dd className="font-semibold text-gray-900">
            {result.reconciliationStatus || "Not reported"}
          </dd>
        </div>
        <div>
          <dt className="text-gray-500">Knowledge-base coverage</dt>
          <dd className="font-semibold text-gray-900">
            {result.dataCoverage != null
              ? `${Math.round(result.dataCoverage * 100)}%`
              : "Not reported"}
          </dd>
        </div>
      </dl>

      {isOcr && (
        <p className="text-[11px] text-emerald-800 bg-emerald-50 border border-emerald-200 rounded-lg px-3 py-2 flex items-start gap-2">
          <ShieldCheck className="w-3.5 h-3.5 mt-0.5 shrink-0" />
          Percentages come from the care label, which is the authoritative source for
          exact fiber composition.
        </p>
      )}
    </section>
  );
}

function VisionPanel({ result }) {
  const vision = result.visualPrediction;
  if (!vision) return null;
  const probabilities = Object.entries(vision.probabilities || {});

  return (
    <section className="bg-white rounded-2xl border border-emerald-100 shadow-sm p-6 space-y-3">
      <div className="flex items-center gap-2">
        <ScanText className="w-4 h-4 text-emerald-600" />
        <h3 className="text-lg font-bold text-gray-900">Computer vision finding</h3>
      </div>
      {vision.predicted_material ? (
        <>
          <p className="text-sm text-gray-700">
            Dominant visual texture:{" "}
            <strong className="capitalize">
              {String(vision.predicted_material).replaceAll("_", " ")}
            </strong>{" "}
            {vision.confidence != null && (
              <span className="text-gray-500">
                ({Math.round(vision.confidence * 100)}% model confidence)
              </span>
            )}
          </p>
          {probabilities.length > 0 && (
            <div className="space-y-1">
              {probabilities.slice(0, 4).map(([label, prob]) => (
                <div key={label} className="flex items-center gap-2 text-xs">
                  <span className="w-24 capitalize text-gray-600 truncate">
                    {String(label).replaceAll("_", " ")}
                  </span>
                  <div className="flex-1 h-1.5 bg-gray-100 rounded-full overflow-hidden">
                    <div
                      className="h-full bg-sky-400 rounded-full"
                      style={{ width: `${Math.round(prob * 100)}%` }}
                    />
                  </div>
                  <span className="w-9 text-right text-gray-500">
                    {Math.round(prob * 100)}%
                  </span>
                </div>
              ))}
            </div>
          )}
        </>
      ) : (
        <p className="text-sm text-amber-800">
          Visual material identification was unavailable for this image
          {vision.warnings?.length ? `: ${vision.warnings[0]}` : "."}
        </p>
      )}
      <p className="text-[11px] text-gray-500">
        Visual identification describes surface texture only. Visually similar fibers
        (e.g. cotton and polyester blends) cannot be separated by a photograph, so label
        data takes precedence.
      </p>
    </section>
  );
}

function AlternativesPanel({ result }) {
  const alternatives = result.alternatives || [];
  if (!alternatives.length) return null;

  return (
    <section className="bg-white rounded-2xl border border-emerald-100 shadow-sm p-6 space-y-4">
      <div className="flex items-center gap-2">
        <Leaf className="w-4 h-4 text-emerald-600" />
        <h3 className="text-lg font-bold text-gray-900">Eco-friendly material alternatives</h3>
      </div>
      <p className="text-xs text-gray-500">
        Each alternative keeps the rest of the blend unchanged and is re-scored with the
        same environmental model. A positive number means a lower modelled impact.
      </p>

      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
        {alternatives.map((alt) => (
          <div
            key={`${alt.material}-${alt.replaces}`}
            className="p-4 rounded-xl border border-emerald-100 bg-emerald-50/40 space-y-2"
          >
            <div className="flex items-center justify-between gap-2">
              <h4 className="font-bold text-gray-900 capitalize">
                {alt.display_name || alt.material}
              </h4>
              {alt.score_delta != null && (
                <span className="text-xs font-bold text-emerald-800 bg-emerald-100 border border-emerald-200 px-2 py-0.5 rounded-full">
                  {alt.score_delta > 0 ? "−" : "+"}
                  {Math.abs(alt.score_delta).toFixed(1)} pts
                </span>
              )}
            </div>
            <p className="text-xs text-gray-600 flex items-center gap-1">
              replaces <span className="capitalize font-medium">{alt.replaces}</span>
              <ArrowRight className="w-3 h-3" />
            </p>
            {alt.reference_score != null && (
              <p className="text-xs text-gray-700">
                Modelled score: <strong>{alt.reference_score}</strong>
                {alt.baseline_score != null && (
                  <span className="text-gray-500"> (garment: {alt.baseline_score})</span>
                )}
              </p>
            )}
            {alt.improved_dimensions?.length > 0 && (
              <p className="text-xs text-emerald-900">
                Improves: {alt.improved_dimensions.join(", ")}
              </p>
            )}
            {alt.tradeoffs?.length > 0 && (
              <ul className="text-[11px] text-amber-900 list-disc pl-4 space-y-0.5">
                {alt.tradeoffs.filter(Boolean).map((tradeoff, i) => (
                  <li key={i}>{tradeoff}</li>
                ))}
              </ul>
            )}
            {alt.source_reference && (
              <p className="text-[10px] text-gray-500">Source: {alt.source_reference}</p>
            )}
          </div>
        ))}
      </div>
    </section>
  );
}

function ExplanationPanel({ result }) {
  const ai = result.aiExplanation || {};
  const groups = [
    ["Environmental highlights", ai.environmental_highlights],
    ["Practical recommendations", ai.practical_recommendations],
    ["Care and repair tips", ai.care_and_repair_tips],
  ].filter(([, items]) => items?.length);

  return (
    <section className="bg-white rounded-2xl border border-emerald-100 shadow-sm p-6 space-y-4">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Sprout className="w-4 h-4 text-emerald-600" />
          <h3 className="text-lg font-bold text-gray-900">What this means</h3>
        </div>
        <span
          className={`text-[10px] font-bold uppercase px-2 py-0.5 rounded-full ${
            ai.is_fallback
              ? "bg-amber-100 text-amber-900"
              : "bg-emerald-100 text-emerald-800"
          }`}
        >
          {ai.is_fallback ? "Rule-based explanation" : "Gemini explanation"}
        </span>
      </div>

      {ai.summary && <p className="text-sm text-gray-700 leading-relaxed">{ai.summary}</p>}
      {ai.material_explanation && (
        <p className="text-sm text-gray-700 leading-relaxed">{ai.material_explanation}</p>
      )}
      {ai.environmental_impact_explanation && (
        <p className="text-sm text-gray-700 leading-relaxed">
          {ai.environmental_impact_explanation}
        </p>
      )}

      {groups.map(([title, items]) => (
        <div key={title} className="text-sm text-gray-700">
          <h4 className="font-semibold text-gray-900">{title}</h4>
          <ul className="list-disc pl-5 mt-1 space-y-1">
            {items.map((item, i) => (
              <li key={i}>{item}</li>
            ))}
          </ul>
        </div>
      ))}

      {ai.data_quality_disclaimer && (
        <aside className="p-3 rounded-xl bg-slate-50 border border-slate-200 text-[11px] text-slate-700">
          <strong className="block text-slate-900 mb-1">Data quality disclaimer</strong>
          <p>{ai.data_quality_disclaimer}</p>
        </aside>
      )}
    </section>
  );
}

export default function AnalysisResults({
  result,
  garmentPreviewUrl,
  labelPreviewUrl,
}) {
  const [showRawText, setShowRawText] = useState(false);
  if (!result) return null;

  const warnings = [...new Set([...(result.warnings || [])])];
  const limitations = result.aiExplanation?.limitations_and_uncertainty || [];
  const images = result.images || {};

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-black text-gray-900">Analysis result</h2>
          <p className="text-xs text-gray-500">
            {result.analysisStatus === "complete"
              ? "Composition, score and recommendation are available."
              : "Partial result — see the limitations below."}
          </p>
        </div>
        {result.recommendation && (
          <span className="px-3 py-1.5 rounded-full bg-emerald-600 text-white text-xs font-bold">
            Recommended: {result.recommendation}
          </span>
        )}
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
        <div className="bg-white rounded-2xl border border-emerald-100 shadow-sm p-4">
          <p className="text-xs font-bold uppercase tracking-wide text-emerald-700 flex items-center gap-1.5">
            <Shirt className="w-3.5 h-3.5" /> Garment photograph
          </p>
          {garmentPreviewUrl ? (
            <img
              src={garmentPreviewUrl}
              alt="Garment"
              className="mt-2 w-full max-h-60 object-contain rounded-xl bg-gray-50 border border-gray-200"
            />
          ) : (
            <p className="mt-2 text-xs text-gray-500">Not supplied.</p>
          )}
          {images.garment && (
            <p className="mt-2 text-[11px] text-gray-500 truncate">
              {images.garment.filename} · {images.garment.width}×{images.garment.height}
            </p>
          )}
        </div>

        <div className="bg-white rounded-2xl border border-emerald-100 shadow-sm p-4">
          <p className="text-xs font-bold uppercase tracking-wide text-emerald-700 flex items-center gap-1.5">
            <Tag className="w-3.5 h-3.5" /> Care label photograph
          </p>
          {labelPreviewUrl ? (
            <img
              src={labelPreviewUrl}
              alt="Care label"
              className="mt-2 w-full max-h-60 object-contain rounded-xl bg-gray-50 border border-gray-200"
            />
          ) : (
            <p className="mt-2 text-xs text-gray-500">Not supplied.</p>
          )}
          {images.label && (
            <p className="mt-2 text-[11px] text-gray-500 truncate">
              {images.label.filename} · {images.label.width}×{images.label.height}
            </p>
          )}
        </div>
      </div>

      {result.ocrRawText && (
        <section className="bg-white rounded-2xl border border-emerald-100 shadow-sm p-5">
          <button
            type="button"
            onClick={() => setShowRawText((v) => !v)}
            className="text-sm font-bold text-gray-900 flex items-center gap-2 cursor-pointer"
          >
            Extracted label text
            <span className="text-xs font-normal text-emerald-700 underline">
              {showRawText ? "hide" : "show"}
            </span>
          </button>
          {showRawText && (
            <p className="mt-2 text-xs text-gray-700 bg-gray-50 border border-gray-200 rounded-lg p-3 whitespace-pre-wrap">
              {result.ocrRawText}
            </p>
          )}
        </section>
      )}

      <CompositionPanel result={result} />
      <VisionPanel result={result} />

      <EnvironmentalImpact
        impactData={result.environmentalImpact}
        environmentalProfiles={result.environmentalProfiles}
        aiExplanation={result.aiExplanation}
      />

      <Recommendations
        recommendedAction={result.recommendation}
        recommendationReason={result.recommendationReason}
      />

      <AlternativesPanel result={result} />

      <ExplanationPanel result={result} />

      {(warnings.length > 0 || limitations.length > 0) && (
        <section className="p-4 rounded-2xl bg-amber-50 border border-amber-200 text-xs text-amber-900 space-y-2">
          <h3 className="font-bold flex items-center gap-1.5">
            <AlertTriangle className="w-4 h-4" /> Warnings and limitations
          </h3>
          <ul className="list-disc pl-5 space-y-1">
            {[...warnings, ...limitations].map((item, i) => (
              <li key={i}>{item}</li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
