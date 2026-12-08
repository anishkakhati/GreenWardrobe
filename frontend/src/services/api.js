import { adaptBackendResponse } from "./responseAdapter.js";

const configuredBaseUrl = import.meta.env?.VITE_API_BASE_URL || "http://127.0.0.1:8000";
export const API_BASE_URL = configuredBaseUrl.replace(/\/$/, "");

export async function analyzeClothingImage(imageFile, { signal, timeoutMs = 45000 } = {}) {
  if (!(typeof File !== "undefined" && imageFile instanceof File) && !(typeof Blob !== "undefined" && imageFile instanceof Blob)) {
    throw new Error("Choose an image file to analyze.");
  }

  const formData = new FormData();
  formData.append("image", imageFile);

  const controller = new AbortController();
  const abortFromCaller = () => controller.abort();
  let timedOut = false;

  if (signal?.aborted) controller.abort();
  else signal?.addEventListener("abort", abortFromCaller, { once: true });

  const timeoutId = setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, timeoutMs);

  let response;
  try {
    response = await fetch(`${API_BASE_URL}/api/v1/analyze`, {
      method: "POST",
      body: formData,
      signal: controller.signal,
    });
  } catch (err) {
    if (err.name === "AbortError" || controller.signal.aborted) {
      if (timedOut) {
        throw new Error(`Analysis request timed out after ${Math.round(timeoutMs / 1000)} seconds. Please try again or upload a smaller image.`);
      }
      throw new Error("Analysis request was cancelled.");
    }
    throw new Error(`Cannot reach the GreenWardrobe backend at ${API_BASE_URL}. Start the API and try again.`);
  } finally {
    clearTimeout(timeoutId);
    signal?.removeEventListener("abort", abortFromCaller);
  }

  const payload = await response.json().catch(() => null);
  if (!response.ok) {
    const backendMessage = payload?.error?.message || payload?.detail || payload?.message;
    const message = Array.isArray(backendMessage)
      ? backendMessage.map((item) => item.msg || JSON.stringify(item)).join("; ")
      : backendMessage;
    if (response.status === 413) throw new Error(message || "Image is too large. Choose an image under 10 MB.");
    if (response.status === 415 || response.status === 400) throw new Error(message || "Unsupported image. Choose a JPEG, PNG, or WEBP file.");
    if (response.status === 422) throw new Error(message || "The image could not be classified. Upload a clear garment photo or readable care label.");
    throw new Error(message || `Analysis failed (HTTP ${response.status}).`);
  }
  if (!payload) throw new Error("The backend returned an invalid analysis response.");
  if (payload.success === false) {
    const status = payload?.impact_assessment?.key_indicators?.status;
    const completedWithoutReliableScore = Boolean(payload?.analysis_id)
      && ["NO_COMPOSITION_DATA", "INSUFFICIENT_DATA", "ENGINE_ERROR"].includes(status);
    if (!completedWithoutReliableScore) {
      throw new Error(payload?.error?.message || "The backend returned an invalid analysis response.");
    }
  }
  return adaptBackendResponse(payload);
}

export async function analyzeGarmentAndLabel(
  garmentFile,
  labelFile = null,
  { signal, timeoutMs = 90000 } = {}
) {
  const isFile = (value) =>
    (typeof File !== "undefined" && value instanceof File) ||
    (typeof Blob !== "undefined" && value instanceof Blob);

  if (!isFile(garmentFile)) {
    throw new Error("Choose a garment photograph before analysing.");
  }
  if (labelFile != null && !isFile(labelFile)) {
    throw new Error("The care-label upload is not a valid file.");
  }

  const formData = new FormData();
  formData.append("garment_image", garmentFile);
  if (labelFile != null) formData.append("label_image", labelFile);

  const controller = new AbortController();
  const abortFromCaller = () => controller.abort();
  let timedOut = false;

  if (signal?.aborted) controller.abort();
  else signal?.addEventListener("abort", abortFromCaller, { once: true });

  const timeoutId = setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, timeoutMs);

  let response;
  try {
    response = await fetch(`${API_BASE_URL}/api/v1/analyze/combined`, {
      method: "POST",
      body: formData,
      signal: controller.signal,
    });
  } catch (err) {
    if (err.name === "AbortError" || controller.signal.aborted) {
      if (timedOut) {
        throw new Error(
          `Analysis timed out after ${Math.round(
            timeoutMs / 1000
          )} seconds. Check that the backend is running, then retry with a smaller image.`
        );
      }
      throw new Error("Analysis request was cancelled.");
    }
    throw new Error(
      `Cannot reach the GreenWardrobe backend at ${API_BASE_URL}. Start the API and try again.`
    );
  } finally {
    clearTimeout(timeoutId);
    signal?.removeEventListener("abort", abortFromCaller);
  }

  const payload = await response.json().catch(() => null);
  if (!response.ok) {
    const backendMessage =
      payload?.error?.message || payload?.detail || payload?.message;
    const message = Array.isArray(backendMessage)
      ? backendMessage.map((item) => item.msg || JSON.stringify(item)).join("; ")
      : backendMessage;
    if (response.status === 413)
      throw new Error(message || "An image is too large. Choose images under 10 MB each.");
    if (response.status === 415 || response.status === 400)
      throw new Error(message || "Unsupported image. Choose JPEG, PNG, or WEBP files.");
    if (response.status === 422)
      throw new Error(message || "The images could not be analysed. Check that both photos are clear.");
    throw new Error(message || `Analysis failed (HTTP ${response.status}).`);
  }
  if (!payload) throw new Error("The backend returned an invalid analysis response.");
  if (payload.success === false) {
    const status = payload?.impact_assessment?.key_indicators?.status;
    const completedWithoutReliableScore =
      Boolean(payload?.analysis_id) &&
      ["NO_COMPOSITION_DATA", "INSUFFICIENT_DATA", "ENGINE_ERROR"].includes(status);
    if (!completedWithoutReliableScore) {
      throw new Error(
        payload?.error?.message || "The backend returned an invalid analysis response."
      );
    }
  }
  return adaptBackendResponse(payload);
}

export async function checkBackendHealth({ signal, timeoutMs = 3000 } = {}) {
  const controller = new AbortController();
  const abortFromCaller = () => controller.abort();
  if (signal?.aborted) controller.abort();
  else signal?.addEventListener("abort", abortFromCaller, { once: true });
  const timeoutId = setTimeout(() => controller.abort(), timeoutMs);

  try {
    const response = await fetch(`${API_BASE_URL}/health`, { signal: controller.signal });
    if (!response.ok) return false;
    const payload = await response.json();
    return payload?.status === "healthy";
  } catch {
    return false;
  } finally {
    clearTimeout(timeoutId);
    signal?.removeEventListener("abort", abortFromCaller);
  }
}
