// src/components/ImageUpload.jsx
// Two-slot uploader: garment photograph + care/composition label photograph.
// Both images are submitted together in a single analysis request.

import React, { useRef, useState } from "react";
import {
  UploadCloud,
  Camera,
  Trash2,
  AlertCircle,
  Loader2,
  Sparkles,
  Shirt,
  Tag,
  CheckCircle2,
} from "lucide-react";

const MAX_FILE_SIZE_BYTES = 10 * 1024 * 1024;
const ALLOWED_MIME_TYPES = ["image/jpeg", "image/png", "image/webp", "image/jpg"];

function validateFile(file) {
  if (!file) return "Choose an image file.";
  if (!ALLOWED_MIME_TYPES.includes(file.type)) {
    return "Invalid file format. Please upload a JPEG, PNG, or WEBP image.";
  }
  if (file.size > MAX_FILE_SIZE_BYTES) {
    return "File is too large. Maximum allowed image size is 10 MB.";
  }
  return "";
}

function UploadSlot({
  slot,
  title,
  description,
  icon: Icon,
  image,
  onImageSelected,
  onImageRemoved,
  onOpenLiveCamera,
  isLoading,
  required,
  error,
}) {
  const fileInputRef = useRef(null);
  const [dragOver, setDragOver] = useState(false);
  const [localError, setLocalError] = useState("");

  const handleFile = (file) => {
    setLocalError("");
    const problem = validateFile(file);
    if (problem) {
      setLocalError(problem);
      return;
    }
    onImageSelected(slot, file, URL.createObjectURL(file));
  };

  const inputId = `upload-${slot}`;
  const shownError = localError || error;

  return (
    <div className="rounded-2xl border border-gray-200 bg-white p-4 space-y-3">
      <div className="flex items-start justify-between gap-2">
        <div className="flex items-start gap-2">
          <span className="mt-0.5 w-8 h-8 rounded-lg bg-emerald-50 text-emerald-700 flex items-center justify-center shrink-0">
            <Icon className="w-4 h-4" />
          </span>
          <div>
            <h3 className="text-sm font-bold text-gray-900">
              {title}
              {required ? (
                <span className="ml-1 text-red-500" aria-hidden="true">
                  *
                </span>
              ) : (
                <span className="ml-2 text-[10px] font-semibold uppercase tracking-wide text-gray-400">
                  Optional
                </span>
              )}
            </h3>
            <p className="text-xs text-gray-500 mt-0.5">{description}</p>
          </div>
        </div>
        {image?.previewUrl && (
          <CheckCircle2 className="w-5 h-5 text-emerald-600 shrink-0" aria-label="Ready" />
        )}
      </div>

      {shownError && (
        <p className="text-xs text-red-700 bg-red-50 border border-red-200 rounded-lg px-2.5 py-1.5">
          {shownError}
        </p>
      )}

      <input
        ref={fileInputRef}
        id={inputId}
        type="file"
        accept="image/jpeg,image/png,image/webp"
        className="hidden"
        onChange={(e) => {
          const file = e.target.files?.[0];
          if (file) handleFile(file);
          e.target.value = "";
        }}
      />

      {!image?.previewUrl ? (
        <div className="space-y-2">
          <div
            onClick={() => fileInputRef.current?.click()}
            onDragOver={(e) => {
              e.preventDefault();
              setDragOver(true);
            }}
            onDragLeave={(e) => {
              e.preventDefault();
              setDragOver(false);
            }}
            onDrop={(e) => {
              e.preventDefault();
              setDragOver(false);
              const file = e.dataTransfer.files?.[0];
              if (file) handleFile(file);
            }}
            role="button"
            tabIndex={0}
            onKeyDown={(e) => {
              if (e.key === "Enter" || e.key === " ") fileInputRef.current?.click();
            }}
            className={`border-2 border-dashed rounded-xl p-6 text-center cursor-pointer transition-all ${
              dragOver
                ? "border-emerald-600 bg-emerald-50"
                : "border-gray-300 hover:border-emerald-500 hover:bg-emerald-50/40"
            }`}
          >
            <UploadCloud className="w-7 h-7 text-emerald-600 mx-auto mb-2" />
            <p className="text-xs font-semibold text-gray-700">
              Drop a photo here or <span className="text-emerald-600 underline">browse</span>
            </p>
            <p className="text-[11px] text-gray-400 mt-0.5">JPEG, PNG or WEBP · max 10 MB</p>
          </div>
          <button
            type="button"
            onClick={() => onOpenLiveCamera(slot)}
            className="w-full py-2 rounded-lg bg-emerald-50 hover:bg-emerald-100 text-emerald-800 font-semibold text-xs border border-emerald-200 flex items-center justify-center gap-1.5 transition-colors cursor-pointer"
          >
            <Camera className="w-3.5 h-3.5" />
            Use device camera
          </button>
        </div>
      ) : (
        <div className="space-y-2">
          <div className="relative rounded-xl overflow-hidden border border-emerald-100 bg-gray-900/5 flex items-center justify-center">
            <img
              src={image.previewUrl}
              alt={title}
              className="max-h-52 w-full object-contain"
            />
            <button
              type="button"
              onClick={() => onImageRemoved(slot)}
              disabled={isLoading}
              className="absolute top-2 right-2 bg-red-600/90 hover:bg-red-700 text-white p-1.5 rounded-lg shadow-sm transition-colors cursor-pointer disabled:opacity-50"
              title={`Remove ${title.toLowerCase()}`}
              aria-label={`Remove ${title.toLowerCase()}`}
            >
              <Trash2 className="w-3.5 h-3.5" />
            </button>
          </div>
          <div className="flex items-center justify-between text-[11px] text-gray-500">
            <span className="truncate max-w-[60%]">{image.file?.name || "Captured image"}</span>
            <div className="flex items-center gap-2">
              {image.file?.size != null && (
                <span>{(image.file.size / 1024).toFixed(0)} KB</span>
              )}
              <button
                type="button"
                onClick={() => fileInputRef.current?.click()}
                disabled={isLoading}
                className="text-emerald-700 font-semibold underline cursor-pointer disabled:opacity-50"
              >
                Replace
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

export default function ImageUpload({
  garment,
  label,
  onImageSelected,
  onImageRemoved,
  onTriggerAnalysis,
  onOpenLiveCamera,
  isLoading,
  apiError,
}) {
  const hasGarment = Boolean(garment?.file);
  const hasLabel = Boolean(label?.file);
  const canAnalyseBoth = hasGarment && hasLabel;

  return (
    <div className="bg-white rounded-2xl border border-emerald-100 shadow-sm p-6 sm:p-8 space-y-6">
      <div>
        <h2 className="text-xl sm:text-2xl font-bold text-gray-900 tracking-tight">
          Upload the garment and its care label
        </h2>
        <p className="text-sm text-gray-500 mt-1">
          One analysis combines both photographs: the garment photo drives visual
          material identification, the label photo is read for the exact fiber
          composition.
        </p>
      </div>

      {apiError && (
        <div
          role="alert"
          className="p-4 rounded-xl bg-red-50 border border-red-200 text-red-800 text-sm flex items-start gap-3"
        >
          <AlertCircle className="w-5 h-5 text-red-600 shrink-0 mt-0.5" />
          <div>
            <p className="font-semibold">Analysis message</p>
            <p className="text-xs text-red-700 mt-0.5">{apiError}</p>
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <UploadSlot
          slot="garment"
          title="Garment photograph"
          description="The complete garment or a clear fabric surface."
          icon={Shirt}
          image={garment}
          onImageSelected={onImageSelected}
          onImageRemoved={onImageRemoved}
          onOpenLiveCamera={onOpenLiveCamera}
          isLoading={isLoading}
          required
        />
        <UploadSlot
          slot="label"
          title="Care label photograph"
          description="The inner label showing fiber percentages."
          icon={Tag}
          image={label}
          onImageSelected={onImageSelected}
          onImageRemoved={onImageRemoved}
          onOpenLiveCamera={onOpenLiveCamera}
          isLoading={isLoading}
          required
        />
      </div>

      <div className="pt-1 space-y-2">
        <button
          type="button"
          onClick={() => onTriggerAnalysis(false)}
          disabled={!canAnalyseBoth || isLoading}
          className="w-full py-3.5 px-6 rounded-xl bg-emerald-600 hover:bg-emerald-700 disabled:bg-emerald-300 disabled:cursor-not-allowed text-white font-bold text-base shadow-md shadow-emerald-600/25 flex items-center justify-center gap-2.5 transition-all cursor-pointer"
        >
          {isLoading ? (
            <>
              <Loader2 className="w-5 h-5 animate-spin" />
              <span>Analysing garment and label…</span>
            </>
          ) : (
            <>
              <Sparkles className="w-5 h-5" />
              <span>Analyse both images</span>
            </>
          )}
        </button>

        {!canAnalyseBoth && (
          <p className="text-xs text-gray-500 text-center">
            Add both photographs to run the full evidence-based analysis.
          </p>
        )}

        {hasGarment && !hasLabel && !isLoading && (
          <button
            type="button"
            onClick={() => onTriggerAnalysis(true)}
            className="w-full py-2.5 rounded-xl border border-amber-300 bg-amber-50 text-amber-900 font-semibold text-sm hover:bg-amber-100 transition-colors cursor-pointer"
          >
            Continue with garment photo only (partial analysis, no exact percentages)
          </button>
        )}
      </div>
    </div>
  );
}
