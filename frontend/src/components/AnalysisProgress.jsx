// src/components/AnalysisProgress.jsx
// Honest progress: no invented percentages. Stage statuses come from the
// backend result once it arrives; while waiting we only say work is running.

import React from "react";
import { Loader2, CheckCircle2, XCircle, SkipForward, Circle } from "lucide-react";

const STAGES = [
  { key: "validation", label: "Image validation" },
  { key: "vision", label: "Material identification (computer vision)" },
  { key: "ocr", label: "Label text extraction (OCR)" },
  { key: "fusion", label: "Evidence combination" },
  { key: "scoring", label: "Environmental scoring" },
  { key: "explanation", label: "Recommendation & explanation" },
];

function stageStates(result) {
  if (!result) return null;
  const vision = result.visualPrediction;
  const hasVision = Boolean(vision?.predicted_material);
  const hasComposition = (result.fabricComposition || []).length > 0;
  const scored = result.scoringStatus === "SCORED";
  const explanation = result.aiExplanation || {};

  return {
    validation: "done",
    vision: hasVision ? "done" : "failed",
    ocr: result.ocrRawText ? (hasComposition ? "done" : "failed") : "skipped",
    fusion: hasComposition ? "done" : "failed",
    scoring: scored ? "done" : "skipped",
    explanation: explanation.summary ? "done" : "failed",
  };
}

function StageIcon({ state }) {
  if (state === "done") return <CheckCircle2 className="w-4 h-4 text-emerald-600" />;
  if (state === "failed") return <XCircle className="w-4 h-4 text-red-500" />;
  if (state === "skipped") return <SkipForward className="w-4 h-4 text-gray-400" />;
  if (state === "running") return <Loader2 className="w-4 h-4 text-emerald-600 animate-spin" />;
  return <Circle className="w-4 h-4 text-gray-300" />;
}

export default function AnalysisProgress({ result = null, isLoading }) {
  if (!isLoading && !result) return null;

  const states = stageStates(result);

  return (
    <section
      aria-live="polite"
      className="bg-white rounded-2xl border border-emerald-100 shadow-sm p-6 space-y-4"
    >
      <div className="flex items-center justify-between gap-3">
        <h3 className="text-sm font-bold text-gray-900">
          {isLoading ? "Analysis in progress" : "Pipeline stages"}
        </h3>
        {isLoading && (
          <span className="text-xs text-gray-500">
            OCR + vision + scoring can take a few seconds
          </span>
        )}
      </div>

      {isLoading && (
        <div className="h-1.5 w-full rounded-full bg-emerald-50 overflow-hidden">
          <div className="h-full w-1/3 bg-emerald-500 animate-pulse rounded-full" />
        </div>
      )}

      <ul className="space-y-2">
        {STAGES.map((stage) => {
          let state = states?.[stage.key];
          if (!state) state = isLoading && stage.key === "validation" ? "running" : "pending";
          return (
            <li key={stage.key} className="flex items-center gap-2 text-sm">
              <StageIcon state={state} />
              <span
                className={
                  state === "failed"
                    ? "text-red-700"
                    : state === "skipped"
                      ? "text-gray-400"
                      : state === "pending"
                        ? "text-gray-400"
                        : "text-gray-800"
                }
              >
                {stage.label}
              </span>
              {state === "skipped" && (
                <span className="text-[11px] text-gray-400">(not applicable)</span>
              )}
              {state === "failed" && (
                <span className="text-[11px] text-red-500">(did not complete)</span>
              )}
            </li>
          );
        })}
      </ul>
    </section>
  );
}
