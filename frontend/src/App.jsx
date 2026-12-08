// src/App.jsx
// ============================================================================
// GreenWardrobe - Main Application Component
// ============================================================================
// Student B.Tech CSE (AIML) Frontend Project
// Tech Stack: React 19, Tailwind CSS, Lucide React, JavaScript Fetch API
// ============================================================================

import React, { useState, useEffect } from "react";

// Components
import Navbar from "./components/Navbar.jsx";
import Hero from "./components/Hero.jsx";
import StatsCards from "./components/StatsCards.jsx";
import Features from "./components/Features.jsx";
import HowItWorks from "./components/HowItWorks.jsx";
import ImageUpload from "./components/ImageUpload.jsx";
import CameraModal from "./components/CameraModal.jsx";
import AnalysisProgress from "./components/AnalysisProgress.jsx";
import AnalysisResults from "./components/AnalysisResults.jsx";
import FabricGuide from "./components/FabricGuide.jsx";
import Footer from "./components/Footer.jsx";

// API Service
import { analyzeGarmentAndLabel, checkBackendHealth } from "./services/api.js";

// Icons for status messages
import { History } from "lucide-react";

export default function App() {
  // --------------------------------------------------------------------------
  // APPLICATION STATE (useState)
  // --------------------------------------------------------------------------

  // 1. Navigation state: which tab/view is currently visible
  // Options: 'home' | 'analyze' | 'how-it-works' | 'fabric-guide'
  const [activeTab, setActiveTab] = useState("home");

  // 2. Image management state — garment photo and care-label photo
  const EMPTY_SLOT = { file: null, previewUrl: "" };
  const [garmentImage, setGarmentImage] = useState(EMPTY_SLOT);
  const [labelImage, setLabelImage] = useState(EMPTY_SLOT);
  const [cameraSlot, setCameraSlot] = useState(null); // null | 'garment' | 'label'

  // 3. Analysis state
  const [analysisResult, setAnalysisResult] = useState(null); // Result object
  const [isLoading, setIsLoading] = useState(false); // Loading indicator
  const [apiError, setApiError] = useState(""); // Error message string

  // Backend connectivity is informational; analysis always uses the live API.
  const [backendStatus, setBackendStatus] = useState("checking");

  // 5. Analysis History (stores past scans during this session)
  const [historyList, setHistoryList] = useState([]);

  // --------------------------------------------------------------------------
  // LIFECYCLE HOOK (useEffect)
  // --------------------------------------------------------------------------
  // Poll the health endpoint at a modest interval and stop pending work on unmount.
  useEffect(() => {
    let active = true;
    let timerId;
    let controller;

    const verifyBackend = async () => {
      controller = new AbortController();
      const isAlive = await checkBackendHealth({ signal: controller.signal });
      if (!active || controller.signal.aborted) return;
      setBackendStatus(isAlive ? "connected" : "disconnected");
      timerId = setTimeout(verifyBackend, 10000);
    };

    verifyBackend();
    return () => {
      active = false;
      clearTimeout(timerId);
      controller?.abort();
    };
  }, []);

  // --------------------------------------------------------------------------
  // HANDLERS: Image selection and removal
  // --------------------------------------------------------------------------

  const slotSetter = (slot) => (slot === "garment" ? setGarmentImage : setLabelImage);

  // Called when the user selects, drops or captures an image for either slot
  const handleImageSelected = (slot, file, previewUrl) => {
    const setter = slotSetter(slot);
    setter((previous) => {
      if (
        previous.previewUrl &&
        previous.previewUrl.startsWith("blob:") &&
        previous.previewUrl !== previewUrl
      ) {
        URL.revokeObjectURL(previous.previewUrl);
      }
      return { file, previewUrl };
    });
    setApiError("");
    setAnalysisResult(null);
  };

  // Called when the user removes either image
  const handleImageRemoved = (slot) => {
    const setter = slotSetter(slot);
    setter((previous) => {
      if (previous.previewUrl && previous.previewUrl.startsWith("blob:")) {
        URL.revokeObjectURL(previous.previewUrl);
      }
      return EMPTY_SLOT;
    });
    setAnalysisResult(null);
    setApiError("");
  };

  // Called when the camera modal hands back a captured photo
  const handlePhotoCaptured = (capturedFile, previewUrl) => {
    const slot = cameraSlot || "garment";
    handleImageSelected(slot, capturedFile, previewUrl);
    setCameraSlot(null);
  };

  // --------------------------------------------------------------------------
  // HANDLER: Run the combined analysis through the live backend
  // --------------------------------------------------------------------------
  const handleTriggerAnalysis = async (partial = false) => {
    if (isLoading) return; // never allow duplicate submissions

    const garment = garmentImage.file;
    const label = partial ? null : labelImage.file;

    if (!garment) {
      setApiError("Add a garment photograph before analysing.");
      return;
    }
    if (!partial && !label) {
      setApiError(
        "Add a care-label photograph for the full analysis, or choose the garment-only partial analysis."
      );
      return;
    }

    setIsLoading(true);
    setApiError("");

    try {
      const result = await analyzeGarmentAndLabel(garment, label);
      const withPreviews = {
        ...result,
        garmentPreviewUrl: garmentImage.previewUrl,
        labelPreviewUrl: labelImage.previewUrl,
      };
      setAnalysisResult(withPreviews);
      setBackendStatus("connected");
      setHistoryList((prev) => [withPreviews, ...prev.slice(0, 3)]);
    } catch (err) {
      console.error("Analysis execution error:", err);
      if (err.message?.startsWith("Cannot reach the GreenWardrobe backend")) {
        setBackendStatus("disconnected");
      }
      setApiError(err.message || "An unexpected error occurred during analysis.");
    } finally {
      setIsLoading(false);
    }
  };

  // Quick helper to jump straight into the analyzer from Hero or CTA
  const handleStartAnalysis = () => {
    setActiveTab("analyze");
    window.scrollTo({ top: 0, behavior: "smooth" });
  };

  // --------------------------------------------------------------------------
  // RENDER UI
  // --------------------------------------------------------------------------
  return (
    <div className="min-h-screen bg-slate-50/50 flex flex-col font-sans text-gray-800 antialiased selection:bg-emerald-100 selection:text-emerald-900">
      
      {/* 1. Global Navigation Bar */}
      <Navbar
        activeTab={activeTab}
        setActiveTab={setActiveTab}
      />

      {/* Main Content Area */}
      <main className="flex-1">
        
        {/* ================================================================== */}
        {/* TAB 1: HOME (Landing Page)                                         */}
        {/* ================================================================== */}
        {activeTab === "home" && (
          <div>
            {/* Hero Section */}
            <Hero
              onStartAnalysis={handleStartAnalysis}
              onLearnMore={() => setActiveTab("how-it-works")}
            />

            {/* Platform Statistics */}
            <section className="py-12 max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
              <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-2 mb-6">
                <div>
                  <span className="text-xs font-bold text-emerald-700 uppercase tracking-widest bg-emerald-100/70 px-3 py-1 rounded-full">
                    Impact Dashboard
                  </span>
                  <h2 className="text-2xl sm:text-3xl font-extrabold text-gray-900 mt-2">
                    Cumulative Environmental Metrics
                  </h2>
                </div>
                <span className="text-xs text-amber-800 bg-amber-50 border border-amber-200 px-2.5 py-1 rounded-lg font-medium self-start sm:self-auto">
                  Illustrative Sample Data
                </span>
              </div>
              <StatsCards />
            </section>

            {/* Features Section */}
            <Features />

            {/* How It Works Section */}
            <HowItWorks onStartAnalysis={handleStartAnalysis} />
          </div>
        )}

        {/* ================================================================== */}
        {/* TAB 2: ANALYZE CLOTHING (Main Dashboard & Analysis Interface)       */}
        {/* ================================================================== */}
        {activeTab === "analyze" && (
          <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 sm:py-12 space-y-8">
            
            {/* Dashboard Header & Mode Banner */}
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-4 border-b border-gray-200">
              <div>
                <h1 className="text-2xl sm:text-3xl font-black text-gray-900 tracking-tight">
                  Clothing Analysis Dashboard
                </h1>
                <p className="text-sm text-gray-500 mt-1">
                  Upload, inspect, and evaluate the lifecycle footprint of any garment.
                </p>
              </div>

              {/* Status Pill Badge */}
              <div className="flex items-center gap-2">
                <span role="status" aria-live="polite" className={`px-3.5 py-1.5 rounded-full text-xs font-semibold ${backendStatus === "connected" ? "bg-emerald-50 text-emerald-800" : backendStatus === "disconnected" ? "bg-amber-50 text-amber-800" : "bg-slate-100 text-slate-700"}`}>
                  Backend: {backendStatus === "connected" ? "Connected" : backendStatus === "disconnected" ? "Disconnected" : "Checking"}
                </span>
              </div>
            </div>

            {/* Top Quick Stats for Dashboard context */}
            <div className="space-y-2">
              <div className="flex items-center justify-between px-1">
                <span className="text-xs font-bold text-gray-500 uppercase tracking-wider">
                  Platform Benchmark Figures
                </span>
                <span className="text-[11px] text-amber-800 bg-amber-50 border border-amber-200 px-2 py-0.5 rounded font-medium">
                  Illustrative Sample Data
                </span>
              </div>
              <StatsCards />
            </div>

            {/* Section 1: Dual image upload (garment + care label) */}
            <ImageUpload
              garment={garmentImage}
              label={labelImage}
              onImageSelected={handleImageSelected}
              onImageRemoved={handleImageRemoved}
              onTriggerAnalysis={handleTriggerAnalysis}
              onOpenLiveCamera={(slot) => setCameraSlot(slot)}
              isLoading={isLoading}
              apiError={apiError}
            />

            {/* Section 2: Pipeline progress (never claims a stage it has not confirmed) */}
            <AnalysisProgress result={analysisResult} isLoading={isLoading} />

            {/* Section 3: Combined results */}
            {analysisResult && (
              <div className="animate-in fade-in duration-300">
                <AnalysisResults
                  result={analysisResult}
                  garmentPreviewUrl={
                    analysisResult.garmentPreviewUrl || garmentImage.previewUrl
                  }
                  labelPreviewUrl={
                    analysisResult.labelPreviewUrl || labelImage.previewUrl
                  }
                />
              </div>
            )}

            {/* Section 3: Recent Scans History (if any) */}
            {historyList.length > 0 && (
              <div className="bg-white rounded-2xl border border-gray-200 p-6 space-y-4">
                <div className="flex items-center justify-between pb-3 border-b border-gray-100">
                  <h3 className="text-sm font-bold text-gray-900 flex items-center gap-2">
                    <History className="w-4 h-4 text-emerald-600" />
                    <span>Recent Scans in This Session</span>
                  </h3>
                  <span className="text-xs text-gray-400">{historyList.length} items</span>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
                  {historyList.map((item, idx) => (
                    <div
                      key={idx}
                      onClick={() => {
                        setAnalysisResult(item);
                      }}
                      className="p-3 rounded-xl border border-gray-200 hover:border-emerald-500 hover:bg-emerald-50/30 cursor-pointer transition-all text-xs space-y-1"
                    >
                      <p className="font-bold text-gray-800 truncate">{item.name}</p>
                      <div className="flex items-center justify-between text-[11px] text-gray-500">
                        <span>Score: {item.environmentalImpact?.score ?? "Unavailable"}</span>
                        <span className="font-semibold text-emerald-700">{item.recommendation || "Unavailable"}</span>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}

          </div>
        )}

        {/* ================================================================== */}
        {/* TAB 3: HOW IT WORKS                                                */}
        {/* ================================================================== */}
        {activeTab === "how-it-works" && (
          <div>
            <HowItWorks onStartAnalysis={handleStartAnalysis} />
            <Features />
          </div>
        )}

        {/* ================================================================== */}
        {/* TAB 4: FABRIC GUIDE                                                */}
        {/* ================================================================== */}
        {activeTab === "fabric-guide" && (
          <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-10">
            <FabricGuide />
          </div>
        )}

      </main>

      {/* 2. Interactive Camera Modal (garment or label capture) */}
      {cameraSlot && (
        <CameraModal
          isOpen={Boolean(cameraSlot)}
          onClose={() => setCameraSlot(null)}
          onPhotoCaptured={handlePhotoCaptured}
        />
      )}

      {/* 3. Global Footer */}
      <Footer onNavigate={(tab) => setActiveTab(tab)} />

    </div>
  );
}
