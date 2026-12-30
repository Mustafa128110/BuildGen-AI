import { DraftingTool } from "./model/types";

import { Focus, Hand, MousePointer2, Redo2, Sparkles, Undo2, Wrench, X } from "lucide-react";
import { Suspense, useRef, useState } from "react";
import { CanonicalSheet } from "./canonical-sheet";
import { SavedInspector } from "./saved-inspector";
import { StudioAxo, type AxoCamera, type AxoStatus } from "./studio-axo";
import { useSavedStudio } from "./use-saved-studio";
import { useStudio } from "./use-studio";

export default function StudioPage() {
  return (
    <Suspense
      fallback={
        <div className="h-screen w-screen bg-[#FDF8F0] flex items-center justify-center font-mono text-xs text-[#212121]">
          INITIALIZING BUILDGEN ARCHITECTURAL STUDIO...
        </div>
      }
    >
      <StudioCanvasInner />
    </Suspense>
  );
}

function StudioCanvasInner() {
  const planId = new URLSearchParams(window.location.search).get("plan");
  const savedMode = planId !== null;
  const savedPlansLink = planId ? "/plans?plan=" + encodeURIComponent(planId) : "/plans";
  const { currentUser, projectMeta, isBlankCanvas, rootRef, viewportRef, sheet2dRef, svg3dRef, chatScrollRef, cursorReadoutRef, viewportMode, setViewportMode, activeTool, setActiveTool, activePipeline, setActivePipeline, selectedEntityKey, setSelectedEntityKey, extrusionHeight, setExtrusionHeight, slabThickness, setSlabThickness, sectionCut, setSectionCut, wireframeMode, setWireframeMode, sunShadows, setSunShadows, shadowAngle, setShadowAngle, louverDensity, diffStatus, setDiffStatus, isolateDiff, setIsolateDiff, zoom, setZoom, pan, isDragging, stageRef, mobileToolsOpen, setMobileToolsOpen, mobileCopilotOpen, setMobileCopilotOpen, placedStamps, setPlacedStamps, toastMessage, promptInput, setPromptInput, isSynthesizing, messages, triggerToast, handleViewportMouseMove, handleViewportMouseDown, handleViewportMouseUp, handleViewportTouchStart, handleViewportTouchMove, handleViewportTouchEnd, handleResetCamera, handleSheetClick, handleSendPrompt, inspected, savedPanHandlers } = useStudio(savedMode);
  const editor = useSavedStudio(planId, currentUser?.id);
  const savedAxo = savedMode && viewportMode === "3d";
  const [hasOpenedAxo, setHasOpenedAxo] = useState(false);
  const [axoStatus, setAxoStatus] = useState<AxoStatus>("loading");
  const [axoZoom, setAxoZoom] = useState(100);
  const axoCamera = useRef<AxoCamera>(null);
  const cameraDisabled = editor.gestureActive || (savedAxo && axoStatus !== "ready");
  const axoRevisionLabel = editor.snapshot?.kind === "draft"
    ? "Unsaved draft · based on revision " + editor.head?.revisionNumber
    : "Saved revision " + editor.head?.revisionNumber;
  const loaded = editor.load?.status === "ready" ? editor.load : undefined;
  const revisionLabel = editor.head
    ? editor.dirty ? "Unsaved changes" : (editor.saved ? "Saved revision " : "Revision ") + editor.head.revisionNumber
    : "";
  const historyButton = "w-8 h-8 flex items-center justify-center text-[#5B5B5B] hover:text-[#212121] hover:bg-surface-bone border-r border-[#212121]/15 cursor-pointer disabled:opacity-40";

  const toolsPanelBody = (
    <div className="flex-1 flex flex-col justify-between overflow-y-auto">
      <div>
            {/* Workspace Identification */}
            <div className="p-3.5 border-b border-[#212121]/15 flex items-center justify-between bg-[#FDF8F0]/50 js-studio-left">
              <div>
                <div className="font-mono text-[10px] uppercase tracking-widest text-[#5B5B5B]">
                  ACTIVE PROJECT
                </div>
                <div className="font-serif italic text-base text-[#212121]">
                  {savedMode ? loaded?.projectName : projectMeta.name + " / Level 01"}
                </div>
              </div>
              <span className="font-mono text-[10px] px-1.5 py-0.5 bg-[#EC633D]/15 text-[#EC633D] border border-[#EC633D]/30 font-semibold">
                10MM GRID
              </span>
            </div>

            {!savedMode && <>
            {/* Primary Synthesis Action */}
            <div className="p-3 border-b border-[#212121]/15 js-studio-left">
              <button
                type="button"
                onClick={() =>
                  handleSendPrompt(
                    "Synthesize structural BIM massing and optimize southern solar louver pitch."
                  )
                }
                className="w-full h-9 bg-cobalt-electric text-paper-white font-mono text-xs uppercase tracking-wider font-medium flex items-center justify-center space-x-2 border border-ink-black shadow-[2px_2px_0px_#212121] hover:bg-cadmium-vermilion transition-colors cursor-pointer"
              >
                <span className="material-symbols-outlined text-[16px]">
                  auto_awesome
                </span>
                <span>Synthesize BIM</span>
              </button>
            </div>
            </>}

            {/* Active Geometry & Direct Drafting Tools */}
            <div className="p-3 border-b border-[#212121]/15 js-studio-left">
              <div className="flex items-center justify-between mb-2">
                <span className="font-mono text-[10px] uppercase tracking-widest text-[#5B5B5B] font-semibold">
                  ACTIVE GEOMETRY TOOLS
                </span>
                <span className="font-mono text-[9px] text-[#3B60C5]">
                  {!savedMode && "CLICK CANVAS TO PLACE"}
                </span>
              </div>
              <div className="grid grid-cols-2 gap-1.5">
                {[
                  {
                    id: "select" as DraftingTool,
                    code: "00",
                    label: "Select / Inspect",
                    sub: savedMode ? "Select or drag a room" : "Entity Cursor [V]",
                    icon: "near_me",
                  },
                  {
                    id: "pan" as DraftingTool,
                    code: "00",
                    label: "Pan Sheet",
                    sub: savedMode ? "Drag the sheet" : "Hand Drag [H]",
                    icon: "pan_tool",
                  },
                  {
                    id: "wall-ext" as DraftingTool,
                    code: "01",
                    label: "Exterior Cavity",
                    sub: "300mm RC + Insul",
                    icon: "wall_lamp",
                  },
                  {
                    id: "wall-int" as DraftingTool,
                    code: "02",
                    label: "Interior Wall",
                    sub: "150mm Timber Stud",
                    icon: "vertical_split",
                  },
                  {
                    id: "door-pocket" as DraftingTool,
                    code: "03",
                    label: "Pocket Door",
                    sub: "900mm Single Leaf",
                    icon: "door_front",
                  },
                  {
                    id: "glaze-slide" as DraftingTool,
                    code: "04",
                    label: "Sliding Glaze",
                    sub: "2,400mm Triple Pane",
                    icon: "window",
                  },
                ].slice(0, savedMode ? 2 : undefined).map((tool) => {
                  const active = activeTool === tool.id;
                  return (
                    <button
                      key={tool.id}
                      type="button"
                      aria-label={savedMode ? tool.label : undefined}
                      aria-pressed={savedMode ? active : undefined}
                      disabled={savedAxo}
                      onClick={() => setActiveTool(tool.id)}
                      className={`p-2 border text-left transition-all cursor-pointer studio-axo-control ${
                        active
                          ? "bg-[#FDF8F0] border-[#3B60C5] shadow-[2px_2px_0px_#3B60C5]"
                          : "bg-[#FDF8F0]/60 border-[#212121]/15 hover:bg-[#FDF8F0]"
                      }`}
                    >
                      <div className="flex items-center justify-between">
                        <span
                          className={`font-mono text-[9px] font-bold ${
                            active ? "text-[#3B60C5]" : "text-[#9C9C9C]"
                          }`}
                        >
                          [{tool.code}]
                        </span>
                        {savedMode ? (
                          tool.id === "select" ? <MousePointer2 size={15} aria-hidden="true" /> : <Hand size={15} aria-hidden="true" />
                        ) : <span
                          className={`material-symbols-outlined text-[15px] ${
                            active ? "text-[#EC633D]" : "text-[#5B5B5B]"
                          }`}
                        >
                          {tool.icon}
                        </span>}
                      </div>
                      <div className="font-mono text-[11px] font-semibold text-[#212121] mt-1 truncate">
                        {tool.label}
                      </div>
                      <div className="font-mono text-[9px] text-[#5B5B5B] truncate">
                        {tool.sub}
                      </div>
                    </button>
                  );
                })}
              </div>
            </div>

            {!savedMode && <>
            {/* 3D Projection Matrix & Live Parametric Sliders */}
            <div className="p-3.5 border-b border-[#212121]/15 space-y-3 bg-[#FDF8F0]/40 js-studio-left">
              <div className="flex items-center justify-between">
                <span className="font-mono text-[10px] uppercase tracking-widest text-[#212121] font-semibold">
                  3D PROJECTION MATRIX
                </span>
                <span className="font-mono text-[10px] text-[#3B60C5]">
                  ISO 30° / 60°
                </span>
              </div>

              {/* Extrusion Height Slider */}
              <div className="space-y-1">
                <div className="flex justify-between font-mono text-[11px]">
                  <span className="text-[#5B5B5B]">Extrusion Height</span>
                  <span className="text-[#212121] font-semibold">
                    {extrusionHeight.toLocaleString()} mm
                  </span>
                </div>
                <input
                  type="range"
                  min={2200}
                  max={4200}
                  step={100}
                  value={extrusionHeight}
                  onChange={(e) => setExtrusionHeight(Number(e.target.value))}
                  className="w-full accent-[#3B60C5] cursor-pointer h-1.5 bg-[#212121]/20"
                />
              </div>

              {/* Slab Thickness Selector */}
              <div className="space-y-1">
                <div className="flex justify-between font-mono text-[11px]">
                  <span className="text-[#5B5B5B]">Slab Thickness</span>
                  <span className="text-[#212121] font-semibold">
                    {slabThickness} mm
                  </span>
                </div>
                <div className="grid grid-cols-3 gap-1 font-mono text-[10px]">
                  {[150, 300, 450].map((val) => (
                    <button
                      key={val}
                      type="button"
                      onClick={() => setSlabThickness(val)}
                      className={`py-1 border cursor-pointer ${
                        slabThickness === val
                          ? "bg-[#3B60C5] text-[#FFFBF3] border-[#212121] font-semibold"
                          : "bg-[#FDF8F0] text-[#5B5B5B] border-[#212121]/20"
                      }`}
                    >
                      {val}mm
                    </button>
                  ))}
                </div>
              </div>

              {/* Sun / Shadow Azimuth Slider */}
              <div className="space-y-1">
                <div className="flex justify-between font-mono text-[11px]">
                  <span className="text-[#5B5B5B]">Sun Azimuth Angle</span>
                  <span className="text-[#EC633D] font-semibold">
                    {shadowAngle}° SE
                  </span>
                </div>
                <input
                  type="range"
                  min={45}
                  max={260}
                  step={5}
                  value={shadowAngle}
                  onChange={(e) => setShadowAngle(Number(e.target.value))}
                  className="w-full accent-[#EC633D] cursor-pointer h-1.5 bg-[#212121]/20"
                />
              </div>

              {/* Section Cut & Wireframe Toggles */}
              <div className="pt-1 space-y-1.5">
                <label className="flex items-center justify-between font-mono text-[11px] cursor-pointer">
                  <span className="text-[#5B5B5B]">1,400mm Section Cut</span>
                  <input
                    type="checkbox"
                    checked={sectionCut}
                    onChange={(e) => setSectionCut(e.target.checked)}
                    className="accent-[#EC633D] w-3.5 h-3.5"
                  />
                </label>
                <label className="flex items-center justify-between font-mono text-[11px] cursor-pointer">
                  <span className="text-[#5B5B5B]">X-Ray Wireframe Overlay</span>
                  <input
                    type="checkbox"
                    checked={wireframeMode}
                    onChange={(e) => setWireframeMode(e.target.checked)}
                    className="accent-[#3B60C5] w-3.5 h-3.5"
                  />
                </label>
              </div>
            </div>

            {/* Studio Pipeline Layer Tabs */}
            <div className="p-2 space-y-0.5 js-studio-left">
              {[
                { id: "Drafting", icon: "architecture", count: "12" },
                { id: "Components", icon: "door_sliding", count: "28" },
                { id: "Assemblies", icon: "layers", count: "06" },
                { id: "Annotations", icon: "straighten", count: "44" },
                { id: "Structural", icon: "domain", count: "LOD 350" },
              ].map((item) => {
                const active = activePipeline === item.id;
                return (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => setActivePipeline(item.id)}
                    className={`w-full flex items-center justify-between px-3 py-2 font-mono text-xs uppercase tracking-wider transition-colors cursor-pointer ${
                      active
                        ? "bg-[#FDF8F0] text-[#212121] font-semibold border-l-2 border-[#EC633D]"
                        : "text-[#5B5B5B] hover:bg-[#FDF8F0]/50 hover:text-[#212121]"
                    }`}
                  >
                    <div className="flex items-center space-x-2.5">
                      <span
                        className={`material-symbols-outlined text-[16px] ${
                          active ? "text-[#3B60C5]" : ""
                        }`}
                      >
                        {item.icon}
                      </span>
                      <span>{item.id}</span>
                    </div>
                    <span className="font-mono text-[10px] text-[#3B60C5]">
                      {item.count}
                    </span>
                  </button>
                );
              })}
            </div>
            </>}

            </div>

          {/* Left Footer Links */}
          <div className="p-3 border-t border-[#212121]/15 bg-[#EAE0CE] font-mono text-[10px] text-[#5B5B5B] flex items-center justify-between">
            <a
              href="/dashboard"
              className="hover:text-[#212121] flex items-center space-x-1"
            >
              <span className="material-symbols-outlined text-[14px]">
                arrow_back
              </span>
              <span>ALL PLOTS</span>
            </a>
            <a href={editor.snapshot ? `/requirements?project=${editor.snapshot.projectId}&version=${editor.snapshot.briefVersionId}` : "/requirements"} className="hover:text-[#212121]">
              BRIEF &amp; SPECS
            </a>
          </div>
    </div>
  );

  const copilotPanelBody = savedMode ? <SavedInspector editor={editor} /> : (
    <div className="flex-1 flex flex-col justify-between overflow-y-auto">
      {/* Copilot Header */}
          <div className="p-4 border-b border-[#212121]/15 bg-[#FDF8F0] flex items-center justify-between js-studio-right">
            <div className="flex items-center space-x-2.5">
              <div className="w-6 h-6 bg-[#EC633D] flex items-center justify-center border border-[#212121]">
                <span className="material-symbols-outlined text-[#FFFBF3] text-[15px]">
                  temp_preferences_custom
                </span>
              </div>
              <div>
                <div className="font-serif text-lg leading-none text-[#212121]">
                  AI Architect Copilot
                </div>
                <div className="font-mono text-[9px] uppercase tracking-widest text-[#3B60C5] flex items-center space-x-1 mt-0.5">
                  <span className="w-1.5 h-1.5 bg-[#3B60C5] inline-block" />
                  <span>Sample Studio demo</span>
                </div>
              </div>
            </div>
            <button
              type="button"
              onClick={() =>
                triggerToast("COPILOT MEMORY GRAPH SYNCHRONIZED // 14 NODES")
              }
              className="w-7 h-7 border border-[#212121]/20 flex items-center justify-center text-[#5B5B5B] hover:text-[#212121] bg-[#EAE0CE]/40 cursor-pointer"
              title="Prompt History"
            >
              <span className="material-symbols-outlined text-[15px]">
                history
              </span>
            </button>
          </div>

          <a href="/plans" className="mx-4 my-2 w-fit border border-[#3B60C5] bg-[#FDF8F0] px-3 py-1.5 text-sm text-[#3B60C5] hover:underline">
            Generate floor plan
          </a>
          <a href="/studio?design=1" className="mx-4 mb-2 w-fit text-sm text-[#3B60C5] underline underline-offset-2">
            Draft with chat
          </a>

          {/* Active Selection Context Card */}
          <div className="p-3.5 border-b border-[#212121]/15 bg-[#EAE0CE]/70 js-studio-right">
            <div className="flex items-center justify-between mb-1.5">
              <span className="font-mono text-[10px] uppercase tracking-widest text-[#5B5B5B]">
                INSPECTED ENTITY
              </span>
              <span className="font-mono text-[10px] text-[#3B60C5] font-semibold">
                {inspected.id}
              </span>
            </div>
            <div className="p-2.5 bg-[#FDF8F0] border border-[#212121]/20 space-y-2">
              <div className="flex items-center justify-between">
                <span className="font-sans text-xs font-semibold text-[#212121]">
                  {inspected.title}
                </span>
                <span className="font-mono text-[9px] px-1.5 py-0.5 bg-[#3B60C5]/10 text-[#3B60C5] border border-[#3B60C5]/20">
                  {inspected.badge}
                </span>
              </div>
              <div className="grid grid-cols-3 gap-1.5 pt-1 border-t border-[#212121]/10 font-mono text-[10px]">
                <div>
                  <div className="text-[#5B5B5B] text-[8px]">LEVEL</div>
                  <div className="text-[#212121] font-medium truncate">
                    {inspected.level}
                  </div>
                </div>
                <div>
                  <div className="text-[#5B5B5B] text-[8px]">STRUCTURE</div>
                  <div className="text-[#212121] font-medium truncate">
                    {inspected.structure}
                  </div>
                </div>
                <div>
                  <div className="text-[#5B5B5B] text-[8px]">AREA / SPEC</div>
                  <div className="text-[#212121] font-medium truncate">
                    {inspected.area}
                  </div>
                </div>
              </div>
            </div>
          </div>

          {/* Conversational Prompt & Iteration History */}
          <div
            ref={chatScrollRef}
            className="flex-1 overflow-y-auto p-4 space-y-4 bg-[#FDF8F0]/50"
          >
            {messages.map((msg) =>
              msg.role === "user" ? (
                <div key={msg.id} className="space-y-1.5 js-studio-right">
                  <div className="flex items-center justify-between font-mono text-[9px] text-[#5B5B5B]">
                    <span>ARCHITECT INTENT</span>
                    <span>{msg.timestamp}</span>
                  </div>
                  <div className="p-3 bg-[#FFFBF3] border border-[#212121]/20 font-sans text-xs text-[#212121] leading-relaxed">
                    &ldquo;{msg.text}&rdquo;
                  </div>
                </div>
              ) : (
                <div key={msg.id} className="space-y-2 js-studio-right">
                  <div className="flex items-center justify-between font-mono text-[9px]">
                    <span className="text-[#3B60C5] font-semibold flex items-center space-x-1">
                      <span className="w-1.5 h-1.5 bg-[#EC633D] inline-block" />
                      <span>BUILDGEN ENGINE</span>
                    </span>
                    <span className="text-[#5B5B5B]">{msg.timestamp}</span>
                  </div>

                  <div className="bg-[#FDF8F0] border border-[#212121] p-3 space-y-3 shadow-[3px_3px_0px_rgba(33,33,33,0.08)]">
                    <p className="font-sans text-xs text-[#212121] leading-relaxed">
                      {msg.text}
                    </p>

                    {msg.metrics && (
                      <div className="bg-[#EAE0CE]/60 border border-[#212121]/15 p-2 font-mono text-[10px] space-y-1">
                        <div className="flex justify-between">
                          <span className="text-[#5B5B5B]">Cantilever Span:</span>
                          <span className="text-[#212121] font-semibold">
                            {msg.metrics.span}
                          </span>
                        </div>
                        <div className="flex justify-between">
                          <span className="text-[#5B5B5B]">Solar Heat Gain:</span>
                          <span className="text-[#3B60C5] font-semibold">
                            {msg.metrics.solar}
                          </span>
                        </div>
                        <div className="flex justify-between">
                          <span className="text-[#5B5B5B]">Net GFA Delta:</span>
                          <span className="text-[#212121] font-semibold">
                            {msg.metrics.gfa}
                          </span>
                        </div>
                      </div>
                    )}

                    {/* Diff Action Buttons */}
                    <div className="grid grid-cols-3 gap-1.5 pt-1">
                      <button
                        type="button"
                        onClick={() => {
                          setIsolateDiff((prev) => !prev);
                          triggerToast(
                            isolateDiff
                              ? "RESTORED FULL BUILDING ENVELOPE"
                              : "ISOLATED #ENT-9042 EAST TERRACE EXTENSION"
                          );
                        }}
                        className={`py-1.5 border font-mono text-[9px] uppercase tracking-wider cursor-pointer ${
                          isolateDiff
                            ? "bg-[#212121] text-[#FFFBF3] border-[#212121]"
                            : "bg-[#EAE0CE] text-[#212121] border-[#212121]/25 hover:bg-[#212121] hover:text-[#FFFBF3]"
                        }`}
                      >
                        {isolateDiff ? "Show All" : "Isolate"}
                      </button>
                      <button
                        type="button"
                        onClick={() => {
                          setDiffStatus((s) =>
                            s === "discarded" ? "proposed" : "discarded"
                          );
                          triggerToast(
                            diffStatus === "discarded"
                              ? "RESTORED AI TERRACE DIFF"
                              : "DISCARDED PROPOSED TERRACE DIFF"
                          );
                        }}
                        className="py-1.5 bg-[#FDF8F0] border border-[#212121]/25 font-mono text-[9px] uppercase tracking-wider text-[#5B5B5B] hover:text-[#EC633D] cursor-pointer"
                      >
                        {diffStatus === "discarded" ? "Restore" : "Discard"}
                      </button>
                      <button
                        type="button"
                        onClick={() => {
                          setDiffStatus("committed");
                          triggerToast("APPLIED & LOCKED INTO BIM MODEL [REV.5]");
                        }}
                        className="py-1.5 bg-[#3B60C5] text-[#FFFBF3] border border-[#212121] font-mono text-[9px] uppercase tracking-wider font-semibold hover:bg-[#EC633D] cursor-pointer"
                      >
                        {diffStatus === "committed" ? "Committed" : "Commit BIM"}
                      </button>
                    </div>
                  </div>
                </div>
              )
            )}

            {isSynthesizing && (
              <div className="p-3 bg-[#FDF8F0] border border-[#3B60C5] font-mono text-[10px] text-[#3B60C5] flex items-center space-x-2">
                <span className="w-2 h-2 bg-[#EC633D] animate-ping" />
                <span>SOLVING STRUCTURAL TOPOLOGY &amp; SOLAR VECTORS...</span>
              </div>
            )}

            {/* Quick Suggested Prompts */}
            <div className="space-y-1.5 pt-1">
              <div className="font-mono text-[9px] uppercase tracking-widest text-[#5B5B5B]">
                SUGGESTED REFINEMENTS
              </div>
              <div className="flex flex-wrap gap-1.5">
                {[
                  "+ Add Pergola Louver Density",
                  "Align East Facade with Level 02",
                  "Check Sun Angle (Summer Solstice)",
                ].map((chip) => (
                  <button
                    key={chip}
                    type="button"
                    onClick={() => handleSendPrompt(chip)}
                    className="px-2 py-1 bg-[#EAE0CE]/80 hover:bg-[#EAE0CE] border border-[#212121]/15 font-mono text-[9px] text-[#212121] transition-colors cursor-pointer"
                  >
                    {chip}
                  </button>
                ))}
              </div>
            </div>
          </div>

          {/* Bottom Prompt Input Box */}
          <div className="p-3.5 bg-[#EAE0CE] border-t border-[#212121]/15 js-studio-right">
            <div className="bg-[#FFFBF3] border border-[#212121] p-2.5 focus-within:border-[#3B60C5] transition-colors shadow-[2px_2px_0px_rgba(33,33,33,0.08)]">
              <textarea
                rows={2}
                value={promptInput}
                onChange={(e) => setPromptInput(e.target.value)}
                onKeyDown={(e) => {
                  if ((e.metaKey || e.ctrlKey || e.shiftKey === false) && e.key === "Enter") {
                    e.preventDefault();
                    handleSendPrompt();
                  }
                }}
                placeholder="Describe spatial or structural modification..."
                className="w-full bg-transparent border-0 p-0 text-xs font-sans text-[#212121] placeholder-[#9C9C9C] focus:ring-0 focus:outline-none resize-none"
              />
              <div className="flex items-center justify-between pt-2 mt-1 border-t border-[#212121]/10">
                <div className="flex items-center space-x-1">
                  <span className="font-mono text-[9px] text-[#5B5B5B] px-1.5 py-0.5 bg-[#EAE0CE]/50">
                    {viewportMode.toUpperCase()} SYNC
                  </span>
                </div>
                <button
                  type="button"
                  onClick={() => handleSendPrompt()}
                  className="h-7 px-3 bg-[#3B60C5] text-[#FFFBF3] border border-[#212121] font-mono text-[10px] uppercase tracking-wider font-medium flex items-center space-x-1.5 hover:bg-[#EC633D] transition-colors cursor-pointer"
                >
                  <span>Synthesize</span>
                  <span className="material-symbols-outlined text-[12px]">
                    arrow_upward
                  </span>
                </button>
              </div>
            </div>
          </div>
    </div>
  );

  return (
    <div
      ref={rootRef}
      className="tactile-editorial-root bg-surface-canvas text-ink-black font-sans antialiased overflow-hidden select-none h-screen w-screen flex flex-col"
    >
      {/* Toast Notification */}
      {toastMessage && (
        <div className="fixed bottom-10 left-1/2 -translate-x-1/2 z-[80] bg-ink-black text-paper-white border border-cobalt-electric px-4 py-2.5 shadow-[4px_4px_0px_#EC633D] flex items-center space-x-3 font-mono text-xs">
          <span className="w-2 h-2 bg-cadmium-vermilion animate-ping" />
          <span>{toastMessage}</span>
        </div>
      )}

      {/* TOP APPLICATION BAR */}
      <header className="min-h-14 w-full bg-[#FDF8F0] border-b border-[#212121]/15 px-3 sm:px-5 py-2 lg:py-0 flex flex-wrap lg:flex-nowrap items-center justify-between gap-2 z-40 shrink-0">
        {/* Left: Brand Identity & Project Context */}
        <div className="flex items-center space-x-2 sm:space-x-3 js-studio-top min-w-0">
          <a
            href="/dashboard"
            className="w-6 h-6 bg-cobalt-electric flex items-center justify-center border border-ink-black hover:bg-cadmium-vermilion transition-colors shrink-0"
            title="Back to Architectural Projects"
          >
            <div className="w-2.5 h-2.5 border border-paper-white" />
          </a>
          <a
            href="/"
            className="font-mono font-bold text-sm tracking-tight text-ink-black shrink-0"
          >
            BUILDGEN
          </a>
          <span className="font-mono text-xs text-pencil-gray shrink-0">/</span>
          {!savedMode && <><a
            href="/dashboard"
            className="hidden sm:inline font-mono text-xs text-graphite-muted hover:text-ink-black transition-colors shrink-0"
          >
            {projectMeta.code}
          </a>
          <span className="hidden sm:inline font-mono text-xs text-pencil-gray shrink-0">/</span></>}
          <span className="font-serif italic text-sm sm:text-base text-ink-black max-w-[110px] sm:max-w-[180px] truncate">
            {savedMode ? loaded && loaded.projectName + " / " + loaded.plan.name : projectMeta.name}
          </span>
          <a href={savedPlansLink} className="whitespace-nowrap text-xs text-cobalt-electric hover:underline">Saved plans</a>
        </div>

        {/* Viewport Switcher: 2D PLAN / 3D AXO / SECTION / SUN/SHADOW / SPLIT */}
        <nav className="order-3 lg:order-none w-full lg:w-auto flex items-center bg-surface-bone p-0.5 border border-[#212121]/20 overflow-x-auto no-scrollbar touch-pan-x whitespace-nowrap js-studio-top">
          {(
            [
              { id: "2d", label: "2D PLAN" },
              { id: "3d", label: "3D AXO" },
              { id: "section", label: "SECTION" },
              { id: "sun", label: "SUN/SHADOW" },
              { id: "split", label: "SPLIT 2D/3D" },
            ] as const
          ).slice(0, savedMode ? 2 : undefined).map((mode) => {
            const active = viewportMode === mode.id;
            return (
              <button
                key={mode.id}
                type="button"
                disabled={savedMode && mode.id === "3d" && (!editor.snapshot || editor.gestureActive || isDragging)}
                onClick={() => {
                  if (savedMode && mode.id === "3d") setHasOpenedAxo(true);
                  setViewportMode(mode.id);
                }}
                aria-pressed={savedMode ? active : undefined}
                className={`flex-1 lg:flex-initial px-2.5 sm:px-3 py-1 font-mono text-[10px] sm:text-[11px] uppercase tracking-wider transition-colors cursor-pointer studio-axo-control ${
                  active
                    ? "bg-cobalt-electric text-paper-white font-semibold shadow-[1px_1px_0px_#212121]"
                    : "text-[#5B5B5B] hover:text-[#212121]"
                }`}
              >
                {mode.label}
              </button>
            );
          })}
        </nav>

        {!savedMode && <>
        {/* Center: Live Scale, Snap & Coordinate Telemetry */}
        <div className="hidden 2xl:flex items-center space-x-5 font-mono text-[11px] text-graphite-muted js-studio-top">
          <div className="flex items-center space-x-1.5">
            <span className="text-pencil-gray">SCALE</span>
            <span className="text-ink-black font-medium bg-surface-bone px-1.5 py-0.5 border border-[#212121]/15">
              1 : 100
            </span>
          </div>
          <div className="flex items-center space-x-1.5">
            <span className="text-pencil-gray">GRID</span>
            <span className="text-ink-black font-medium">10mm</span>
          </div>
          <div ref={cursorReadoutRef} className="tabular-nums text-ink-black">
            X: 14.28m • Y: 8.64m • Z: {(extrusionHeight / 1000).toFixed(2)}m
          </div>
        </div>
        </>}

        {/* Right: Utility & Export Actions */}
        <div className={savedMode ? "flex flex-wrap items-center gap-1 sm:gap-2 js-studio-top max-w-full"
          : "flex items-center space-x-1.5 sm:space-x-2 js-studio-top shrink-0"}>
          {/* Mobile Drawer Trigger: Tools */}
          <button
            type="button"
            onClick={() => {
              setMobileToolsOpen((v) => !v);
              setMobileCopilotOpen(false);
            }}
            className={`lg:hidden h-8 px-2 sm:px-2.5 font-mono text-[11px] uppercase tracking-wider flex items-center space-x-1 border cursor-pointer ${
              mobileToolsOpen
                ? "bg-[#212121] text-[#FFFBF3] border-[#212121]"
                : "bg-surface-bone text-[#212121] border-[#212121]/30 hover:bg-[#EAE0CE]"
            }`}
            aria-label="Toggle Drafting Tools"
            aria-expanded={mobileToolsOpen}
          >
            {savedMode ? <Wrench size={16} aria-hidden="true" /> : <span className="material-symbols-outlined text-[16px]">build</span>}
            <span className="hidden sm:inline">Tools</span>
          </button>

          {/* Mobile Drawer Trigger: Copilot */}
          <button
            type="button"
            onClick={() => {
              setMobileCopilotOpen((v) => !v);
              setMobileToolsOpen(false);
            }}
            className={`lg:hidden h-8 px-2 sm:px-2.5 font-mono text-[11px] uppercase tracking-wider flex items-center space-x-1 border cursor-pointer ${
              mobileCopilotOpen
                ? "bg-[#EC633D] text-[#FFFBF3] border-[#212121]"
                : "bg-surface-bone text-[#212121] border-[#212121]/30 hover:bg-[#EAE0CE]"
            }`}
            aria-label={savedMode ? "Toggle Findings" : "Toggle AI Copilot"}
            aria-expanded={mobileCopilotOpen}
          >
            {savedMode ? <Sparkles size={16} aria-hidden="true" /> : <span className="material-symbols-outlined text-[16px]">auto_awesome</span>}
            <span className={savedMode ? "" : "hidden sm:inline"}>{savedMode ? "Findings" : "Copilot"}</span>
          </button>
          <div className="flex items-center border border-[#212121]/20 bg-surface-bone/50">
            {savedMode ? <>
              <button type="button" className={historyButton} title="Undo" aria-label="Undo"
                disabled={!editor.canUndo} onClick={editor.undo}>
                <Undo2 size={16} aria-hidden="true" />
              </button>
              <button type="button" className={historyButton} title="Redo" aria-label="Redo"
                disabled={!editor.canRedo} onClick={editor.redo}>
                <Redo2 size={16} aria-hidden="true" />
              </button>
            </> : <button
              type="button"
              onClick={() => {
                setPlacedStamps((prev) => prev.slice(0, -1));
                triggerToast("UNDO LAST OPERATION");
              }}
              className="w-8 h-8 flex items-center justify-center text-[#5B5B5B] hover:text-[#212121] hover:bg-surface-bone border-r border-[#212121]/15 cursor-pointer"
              title="Undo (⌘Z)"
            >
              <span className="material-symbols-outlined text-[16px]">undo</span>
            </button>}
            <button
              type="button"
              disabled={cameraDisabled}
              onClick={() => {
                if (savedAxo) {
                  axoCamera.current?.reset();
                  triggerToast("CAMERA RESET");
                } else handleResetCamera();
              }}
              className={`w-8 h-8 flex items-center justify-center text-[#5B5B5B] hover:text-[#212121] hover:bg-surface-bone cursor-pointer ${savedAxo ? "studio-axo-control" : ""}`}
              aria-label={savedMode ? "Reset Camera" : undefined}
              title={savedMode ? "Reset Camera" : "Reset Camera (R)"}
            >
              {savedMode ? <Focus size={16} aria-hidden="true" /> : <span className="material-symbols-outlined text-[16px]">
                center_focus_strong
              </span>}
            </button>
          </div>

          {!savedMode && <button
            type="button"
            onClick={() =>
              triggerToast(
                `EXPORTING ${projectMeta.name.toUpperCase()} IFC4 PACKAGE`
              )
            }
            className="hidden sm:flex h-8 px-3 bg-surface-bone border border-[#212121]/30 font-mono text-[11px] uppercase tracking-wider text-ink-black hover:bg-ink-black hover:text-paper-white transition-colors items-center space-x-1.5 cursor-pointer"
          >
            <span className="material-symbols-outlined text-[14px]">ios_share</span>
            <span>Export IFC</span>
          </button>}

          <button
            type="button"
            aria-label={savedMode ? editor.saving ? "Saving draft" : "Save draft" : undefined}
            disabled={savedMode && !editor.canSave}
            onClick={savedMode ? () => void editor.save() : () => {
              setDiffStatus("committed");
              triggerToast("AI DIFF COMMITTED TO MASTER BIM REPOSITORY [REV.5]");
            }}
            className="h-8 px-2.5 sm:px-3.5 bg-cobalt-electric text-paper-white border border-ink-black font-mono text-[10px] sm:text-[11px] uppercase tracking-wider font-medium flex items-center space-x-1.5 sm:space-x-2 shadow-[2px_2px_0px_#212121] hover:bg-cadmium-vermilion transition-colors cursor-pointer disabled:opacity-50"
          >
            <span className="w-2 h-2 bg-cadmium-vermilion border border-paper-white shrink-0" />
            <span>{savedMode ? editor.saving ? "Saving…" : "Save draft" : "Commit AI"}</span>
          </button>

          <a
            href="/sign-in"
            className="w-8 h-8 bg-ink-black text-paper-white font-mono text-xs font-semibold flex items-center justify-center border border-ink-black"
            title={currentUser?.name || "Architect Workstation"}
          >
            {currentUser?.avatar || "AR"}
          </a>
        </div>
      </header>

      {/* MAIN STUDIO WORKSPACE (3-COLUMN CAD LAYOUT) */}
      <main className="flex-1 flex overflow-hidden relative">
        {/* LEFT PANEL: Direct Drafting Tools + 3D Projection Matrix (300px) */}
        <aside className="hidden lg:flex w-[300px] bg-[#EAE0CE] border-r border-[#212121]/15 flex-col justify-between z-30 shrink-0 overflow-hidden">
          {toolsPanelBody}
        </aside>

        {/* CENTER INTERACTIVE VIEWPORT: 2D FLOORPLAN / 3D AXONOMETRIC / SPLIT */}
        <section
          ref={viewportRef}
          {...(savedMode ? savedAxo ? {} : savedPanHandlers : {
            onMouseMove: handleViewportMouseMove, onMouseDown: handleViewportMouseDown,
            onMouseUp: handleViewportMouseUp, onMouseLeave: handleViewportMouseUp,
            onTouchStart: handleViewportTouchStart, onTouchMove: handleViewportTouchMove,
            onTouchEnd: handleViewportTouchEnd,
          })}
          className={`flex-1 relative bg-[#FDF8F0] drafting-grid overflow-hidden flex items-center justify-center js-studio-canvas ${savedMode ? "touch-none" : "touch-manipulation"} ${
            savedAxo || activeTool === "pan" || isDragging
              ? "cursor-grab active:cursor-grabbing"
              : "cursor-crosshair"
          }`}
        >
          {!savedMode && <>
          {/* TOP METRIC RULER */}
          <div className="absolute top-0 left-6 right-0 h-6 bg-[#EAE0CE]/90 border-b border-[#212121]/15 z-20 flex items-end px-8 font-mono text-[9px] text-[#5B5B5B] select-none pointer-events-none">
            {[
              "-5,000",
              "0.00",
              "5,000",
              "10,000",
              "15,000",
              "20,000",
              "25,000",
              "30,000",
            ].map((tick) => (
              <div
                key={tick}
                className="flex-1 border-l border-[#212121]/30 pl-1 pb-0.5"
              >
                {tick}
              </div>
            ))}
          </div>

          {/* LEFT METRIC RULER */}
          <div className="absolute top-6 bottom-0 left-0 w-6 bg-[#EAE0CE]/90 border-r border-[#212121]/15 z-20 flex flex-col justify-between py-8 font-mono text-[9px] text-[#5B5B5B] select-none pointer-events-none">
            {["0", "5k", "10k", "15k", "20k"].map((tick) => (
              <div
                key={tick}
                className="border-t border-[#212121]/30 pt-0.5 text-center"
              >
                {tick}
              </div>
            ))}
          </div>

          {/* Floating Viewport HUD Controls (Top-Left inside canvas) */}
          <div className="absolute top-8 left-8 sm:top-10 sm:left-10 z-20 flex items-center bg-[#FDF8F0]/95 border border-[#212121]/20 shadow-[2px_2px_0px_rgba(33,33,33,0.1)]">
            <button
              type="button"
              onClick={() => setViewportMode(viewportMode === "2d" ? "3d" : "2d")}
              className="p-2 bg-[#3B60C5] text-[#FFFBF3] border-r border-[#212121]/15 cursor-pointer"
              title="Toggle 2D Plan / 3D Axonometric"
            >
              <span className="material-symbols-outlined text-[18px] block">
                deployed_code
              </span>
            </button>
            <button
              type="button"
              onClick={() => setWireframeMode((w) => !w)}
              className={`p-2 border-r border-[#212121]/15 cursor-pointer ${
                wireframeMode
                  ? "bg-[#212121] text-[#FFFBF3]"
                  : "text-[#5B5B5B] hover:text-[#212121]"
              }`}
              title="Wireframe Mode"
            >
              <span className="material-symbols-outlined text-[18px] block">
                grid_4x4
              </span>
            </button>
            <button
              type="button"
              onClick={() => setSectionCut((s) => !s)}
              className={`p-2 border-r border-[#212121]/15 cursor-pointer ${
                sectionCut
                  ? "bg-[#EC633D] text-[#FFFBF3]"
                  : "text-[#5B5B5B] hover:text-[#212121]"
              }`}
              title="Horizontal Section Cut (1,400mm)"
            >
              <span className="material-symbols-outlined text-[18px] block">
                content_cut
              </span>
            </button>
            <button
              type="button"
              onClick={() => setSunShadows((s) => !s)}
              className={`p-2 border-r border-[#212121]/15 cursor-pointer ${
                sunShadows
                  ? "bg-[#EAE0CE] text-[#212121]"
                  : "text-[#5B5B5B] hover:text-[#212121]"
              }`}
              title="Toggle Sun Cast Hatching"
            >
              <span className="material-symbols-outlined text-[18px] block">
                wb_sunny
              </span>
            </button>
            <button
              type="button"
              onClick={handleResetCamera}
              className="p-2 text-[#5B5B5B] hover:text-[#212121] cursor-pointer"
              aria-label={savedMode ? "Reset Camera" : undefined}
              title={savedMode ? "Reset Camera" : "Reset Camera (R)"}
            >
              <span className="material-symbols-outlined text-[18px] block">
                restart_alt
              </span>
            </button>
          </div>

          {/* Top-Right Orientation & World Matrix Gizmo */}
          <div className="hidden sm:flex absolute top-10 right-6 z-20 items-center space-x-3 pointer-events-none">
            <div className="bg-[#FDF8F0]/95 border border-[#212121]/20 px-3 py-2 font-mono text-[10px] space-y-0.5 shadow-[2px_2px_0px_rgba(33,33,33,0.08)]">
              <div className="text-[#5B5B5B] uppercase">GLOBAL WORLD MATRIX</div>
              <div className="text-[#212121] font-semibold">
                {viewportMode === "2d"
                  ? "ORTHOGRAPHIC PLAN • LEVEL 01"
                  : "ISOMETRIC 30° • +Z UP"}
              </div>
              <div className="text-[#3B60C5]">
                SOLAR AZIMUTH: {shadowAngle}° SE / ALT: 42°
              </div>
            </div>
            <div className="w-12 h-12 bg-[#FDF8F0]/95 border border-[#212121]/20 flex items-center justify-center">
              <svg width="36" height="36" viewBox="0 0 40 40">
                <line
                  x1="20"
                  y1="20"
                  x2="20"
                  y2="4"
                  stroke="#3B60C5"
                  strokeWidth="1.5"
                />
                <text
                  x="17"
                  y="3.5"
                  fontFamily="JetBrains Mono"
                  fontSize="6"
                  fill="#3B60C5"
                  fontWeight="bold"
                >
                  Z
                </text>
                <line
                  x1="20"
                  y1="20"
                  x2="34"
                  y2="28"
                  stroke="#EC633D"
                  strokeWidth="1.5"
                />
                <text
                  x="35"
                  y="31"
                  fontFamily="JetBrains Mono"
                  fontSize="6"
                  fill="#EC633D"
                  fontWeight="bold"
                >
                  X
                </text>
                <line
                  x1="20"
                  y1="20"
                  x2="6"
                  y2="28"
                  stroke="#212121"
                  strokeWidth="1.5"
                />
                <text
                  x="1"
                  y="31"
                  fontFamily="JetBrains Mono"
                  fontSize="6"
                  fill="#212121"
                  fontWeight="bold"
                >
                  Y
                </text>
                <circle cx="20" cy="20" r="2" fill="#212121" />
              </svg>
            </div>
          </div>
          </>}

          {hasOpenedAxo && editor.snapshot && <StudioAxo snapshot={editor.snapshot}
            visible={savedAxo && axoStatus !== "unavailable"} camera={axoCamera}
            setStatus={setAxoStatus} setZoom={setAxoZoom} />}
          {savedAxo && <div className="studio-axo-status pointer-events-none absolute z-10 border border-[#212121]/20 bg-[#FFFBF3]/95 p-2 font-mono text-[10px] text-[#5B5B5B]">
            <div className="flex flex-wrap justify-between gap-2">
              <span role="status" className="font-semibold" aria-label="3D snapshot">{axoRevisionLabel}</span>
              {axoStatus !== "unavailable" && <span role="status" aria-label="3D renderer">
                {axoStatus === "loading" ? "Loading 3D…" : "Drag to orbit · Scroll or pinch to zoom"}
              </span>}
            </div>
            {axoStatus === "unavailable" && <p role="alert">3D is unavailable. Use 2D PLAN to continue editing. Try a WebGL 2–capable browser or device to open 3D.</p>}
            {axoStatus === "ready" && editor.geometry?.walls.length === 0 && <p>No walls are modeled in this plan.</p>}
            {editor.conflict && <p className="lg:hidden">A newer revision was saved. Open Findings to review it.</p>}
            {!editor.conflict && editor.error && <p role="alert" className="text-red-800">Save failed. {editor.error}</p>}
          </div>}

          {/* VIEWPORT STAGE CONTAINER (Supports 2D Plan, 3D Axo, or Split View) */}
          {!savedAxo && <div
            ref={stageRef}
            className={`js-viewport-stage w-full h-full flex items-center justify-center p-3 sm:p-10 pt-10 sm:pt-16 pb-14 sm:pb-16 ${
              viewportMode === "split" ? "grid grid-cols-1 xl:grid-cols-2 gap-6" : ""
            }`}
            style={{
              transform: `translate(${pan.x}px, ${pan.y}px) scale(${zoom / 100})`,
              transformOrigin: "center center",
              willChange: isDragging ? "transform" : "auto",
            }}
          >
            {/* ================= 2D ORTHOGRAPHIC FLOORPLAN SHEET ================= */}
            {(viewportMode === "2d" || viewportMode === "split") && (
              <div
                ref={sheet2dRef}
                onClick={savedMode ? undefined : handleSheetClick}
                className={`js-tilt-target relative w-full max-w-[820px] h-[420px] sm:h-[540px] bg-[#FFFBF3] border border-[#212121] shadow-[8px_8px_0px_rgba(33,33,33,0.08)] p-4 sm:p-8 flex flex-col justify-between mx-auto overflow-hidden ${savedMode ? "max-h-full" : ""}`}
              >
                {/* Sheet Corner Registration Marks */}
                <div className="absolute -top-2 -left-2 w-4 h-4 border-t-2 border-l-2 border-[#212121]" />
                <div className="absolute -top-2 -right-2 w-4 h-4 border-t-2 border-r-2 border-[#212121]" />
                <div className="absolute -bottom-2 -left-2 w-4 h-4 border-b-2 border-l-2 border-[#212121]" />
                <div className="absolute -bottom-2 -right-2 w-4 h-4 border-b-2 border-r-2 border-[#212121]" />

                {savedMode ? <>
                  <div className="border-b border-[#212121]/15 pb-3">
                    <div className="font-mono text-[10px] text-[#5B5B5B] uppercase tracking-widest">2D Plan</div>
                    <h1 className="font-serif text-base sm:text-xl text-[#212121] tracking-tight break-words">
                      {loaded ? loaded.projectName + " / " + loaded.plan.name : "Saved plan"}
                    </h1>
                    {editor.head && <p className="font-mono text-[10px] break-all">Brief version {editor.head.briefVersionId}</p>}
                  </div>
                  <div className="relative flex-1 min-h-0 my-2 sm:my-4 flex items-center justify-center overflow-hidden">
                    {editor.geometry ? <CanonicalSheet editor={editor} panTool={activeTool === "pan"}
                      readCursor={([x, y]) => {
                        if (cursorReadoutRef.current) cursorReadoutRef.current.textContent = `X: ${Math.round(x)} mm • Y: ${Math.round(y)} mm`;
                      }} /> : <div className="space-y-2 text-center font-mono text-xs">
                      {!editor.load ? <p role="status">Loading saved plan…</p> : loaded
                        ? <p role="status">No saved revision. Save a draft in Saved plans to open it here.</p>
                        : <p role="alert">{editor.load.status !== "ready" && editor.load.message}</p>}
                      {editor.load?.status === "error" && <button type="button"
                        className="border border-[#212121]/30 bg-[#FDF8F0] px-2 py-1" onClick={editor.retryOpen}>Retry opening plan</button>}
                    </div>}
                  </div>
                  <div className="border-t border-[#212121]/20 pt-2.5 font-mono text-[10px] text-[#5B5B5B]">
                    <div className="flex flex-wrap justify-between gap-x-2">
                      <span role="status" className="font-semibold">{revisionLabel}</span>
                      {editor.geometry && <span ref={cursorReadoutRef} className="tabular-nums">X: — mm • Y: — mm</span>}
                    </div>
                    {editor.feedback && <p role="status">{editor.feedback}</p>}
                    {editor.conflict && <p className="lg:hidden">A newer revision was saved. Open Findings to review it.</p>}
                    {!editor.conflict && editor.error && <p role="alert" className="text-red-800">Save failed. {editor.error}</p>}
                  </div>
                </> : <>
                {/* Sheet Top Header Info */}
                <div className="flex items-start justify-between border-b border-[#212121]/15 pb-3">
                  <div>
                    <div className="font-mono text-[10px] text-[#5B5B5B] uppercase tracking-widest">
                      SHEET A-101 • CANONICAL 10MM GRID
                    </div>
                    <h1 className="font-serif text-base sm:text-xl text-[#212121] tracking-tight">
                      {projectMeta.name.toUpperCase()} / GROUND FLOOR PLAN
                      (LEVEL 01)
                    </h1>
                  </div>
                  <div className="hidden sm:flex items-center space-x-3">
                    <div className="text-right font-mono text-[10px]">
                      <div className="text-[#212121] font-semibold">
                        NORTH: 0.00° TRUE
                      </div>
                      <div className="text-[#5B5B5B]">DATUM: +14.20m MSL</div>
                    </div>
                    <div className="w-7 h-7 border border-[#212121] flex items-center justify-center">
                      <span className="font-mono text-[10px] font-bold">N↑</span>
                    </div>
                  </div>
                </div>

                {/* Central Floor Plan Geometry Area */}
                <div className="relative flex-1 my-2 sm:my-4 flex items-center justify-center overflow-hidden">
                  {/* Structural Grid Axes Labels */}
                  <div className="hidden md:flex absolute top-0 left-16 right-24 justify-between font-mono text-[10px] text-[#5B5B5B] pointer-events-none">
                    {["A", "B", "C", "D"].map((axis) => (
                      <div key={axis} className="flex flex-col items-center">
                        <div className="w-5 h-5 border border-[#212121] bg-[#EAE0CE] flex items-center justify-center font-semibold text-[#212121]">
                          {axis}
                        </div>
                        <div className="h-80 w-px border-l border-dashed border-[#212121]/20" />
                      </div>
                    ))}
                  </div>

                  {/* Main Architectural Floor Plan Assembly */}
                  <div className="studio-floorplan-assembly relative w-[640px] h-[320px] mt-2 sm:mt-4 shrink-0">
                    {isBlankCanvas ? (
                      <div className="w-full h-full border-2 border-dashed border-[#212121]/30 bg-[#FDF8F0]/60 flex flex-col items-center justify-center p-6 text-center select-none">
                        <span className="material-symbols-outlined text-3xl text-[#3B60C5] mb-2">
                          grid_on
                        </span>
                        <div className="font-mono text-xs font-bold uppercase tracking-widest text-[#212121]">
                          BLANK ARCHITECTURAL CANVAS // 10MM DATUM
                        </div>
                        <div className="font-sans text-xs text-[#5B5B5B] max-w-md mt-1.5">
                          Select a geometry drafting tool on the left and click anywhere on this plot to place walls, doors, glazing, or columns, or try a scripted change in the Copilot demo.
                        </div>
                      </div>
                    ) : (
                      <>
                        {/* West Wing: Master Suite */}
                        <div
                          onClick={(e) => {
                            e.stopPropagation();
                            setSelectedEntityKey("master");
                          }}
                          className={`absolute left-0 top-0 w-[210px] h-[195px] border-[3px] border-[#212121] p-3 flex flex-col justify-between cursor-pointer transition-all ${
                            selectedEntityKey === "master"
                              ? "bg-[#3B60C5]/15 ring-2 ring-[#3B60C5]"
                              : "bg-[#FDF8F0] hover:bg-[#EAE0CE]/40"
                          } ${isolateDiff ? "opacity-25" : ""}`}
                        >
                          <div className="flex justify-between items-start font-mono text-[9px] text-[#5B5B5B]">
                            <span>RM-101</span>
                            <span>+450mm</span>
                          </div>
                          <div className="text-center my-auto">
                            <div className="font-mono text-xs font-bold tracking-wider text-[#212121]">
                              MASTER SUITE
                            </div>
                            <div className="font-mono text-[10px] text-[#5B5B5B] border border-[#212121]/20 bg-[#EAE0CE]/60 inline-block px-1.5 mt-1">
                              42.4 m²
                            </div>
                          </div>
                          <div className="font-mono text-[9px] text-[#5B5B5B]">
                            FINISH: OAK PARQUET
                          </div>
                        </div>

                        {/* Southwest: Wet Core & Bath */}
                        <div
                          onClick={(e) => {
                            e.stopPropagation();
                            setSelectedEntityKey("bath");
                          }}
                          className={`absolute left-0 bottom-0 w-[210px] h-[128px] border-[3px] border-[#212121] p-3 flex flex-col justify-between cursor-pointer transition-all ${
                            selectedEntityKey === "bath"
                              ? "bg-[#3B60C5]/15 ring-2 ring-[#3B60C5]"
                              : "bg-[#EAE0CE]/40 hover:bg-[#EAE0CE]/70"
                          } ${isolateDiff ? "opacity-25" : ""}`}
                        >
                          <div className="font-mono text-[9px] text-[#5B5B5B]">
                            RM-102 • WET CORE
                          </div>
                          <div className="text-center">
                            <div className="font-mono text-xs font-bold text-[#212121]">
                              BATH SUITE
                            </div>
                            <div className="font-mono text-[10px] text-[#5B5B5B]">
                              14.8 m²
                            </div>
                          </div>
                          <div className="font-mono text-[8px] text-[#5B5B5B]">
                            TRAVERTINE SLAB
                          </div>
                        </div>

                        {/* Central Courtyard Void */}
                        <div
                          onClick={(e) => {
                            e.stopPropagation();
                            setSelectedEntityKey("courtyard");
                          }}
                          className={`absolute left-[207px] top-0 w-[165px] h-[165px] border-2 border-dashed border-[#212121]/60 p-3 flex flex-col justify-between cursor-pointer transition-all ${
                            selectedEntityKey === "courtyard"
                              ? "bg-[#3B60C5]/15 ring-2 ring-[#3B60C5]"
                              : "bg-[#EAE0CE]/25 hover:bg-[#EAE0CE]/50"
                          } ${isolateDiff ? "opacity-25" : ""}`}
                        >
                          <div className="font-mono text-[9px] text-[#5B5B5B]">
                            VOID • ATRIUM
                          </div>
                          <div className="text-center">
                            <div className="font-serif italic text-sm text-[#212121]">
                              Central Courtyard
                            </div>
                            <div className="font-mono text-[10px] text-[#5B5B5B]">
                              38.0 m² • +0.00m
                            </div>
                          </div>
                          <div className="font-mono text-[8px] text-[#3B60C5]">
                            DRAINAGE SLOPE 1.5%
                          </div>
                        </div>

                        {/* Primary Living & Dining Pavilion */}
                        <div
                          onClick={(e) => {
                            e.stopPropagation();
                            setSelectedEntityKey("living");
                          }}
                          className={`absolute left-[207px] bottom-0 w-[265px] h-[158px] border-[3px] border-[#212121] p-3 flex flex-col justify-between cursor-pointer transition-all ${
                            selectedEntityKey === "living"
                              ? "bg-[#3B60C5]/15 ring-2 ring-[#3B60C5]"
                              : "bg-[#FDF8F0] hover:bg-[#EAE0CE]/40"
                          } ${isolateDiff ? "opacity-25" : ""}`}
                        >
                          <div className="flex justify-between font-mono text-[9px] text-[#5B5B5B]">
                            <span>RM-104 • PAVILION</span>
                            <span>H: {extrusionHeight}mm</span>
                          </div>
                          <div className="text-center">
                            <div className="font-mono text-xs font-bold tracking-wider text-[#212121]">
                              LIVING &amp; DINING PAVILION
                            </div>
                            <div className="font-mono text-[10px] text-[#5B5B5B] border border-[#212121]/20 bg-[#EAE0CE]/60 inline-block px-1.5 mt-1">
                              68.5 m²
                            </div>
                          </div>
                          <div className="flex justify-between font-mono text-[9px] text-[#3B60C5]">
                            <span>GLULAM SPAN 8.2m</span>
                            <span>SOUTH GLAZING →</span>
                          </div>
                        </div>

                        {/* ACTIVE AI DIFF ZONE: Outdoor Dining Terrace Extension */}
                        {diffStatus !== "discarded" && (
                          <div
                            onClick={(e) => {
                              e.stopPropagation();
                              setSelectedEntityKey("terrace");
                            }}
                            className={`absolute left-[469px] bottom-0 w-[165px] h-[195px] border-2 p-3 flex flex-col justify-between cursor-pointer transition-all ${
                              diffStatus === "committed"
                                ? "border-[3px] border-[#212121] bg-[#FDF8F0]"
                                : "border-dashed border-[#3B60C5] bg-[#3B60C5]/10 shadow-[4px_4px_0px_rgba(59,96,197,0.18)]"
                            }`}
                          >
                            {/* Corner Transform Handles */}
                            <div className="w-2 h-2 bg-[#FFFBF3] border border-[#3B60C5] absolute -top-1 -left-1" />
                            <div className="w-2 h-2 bg-[#FFFBF3] border border-[#3B60C5] absolute -top-1 -right-1" />
                            <div className="w-2 h-2 bg-[#FFFBF3] border border-[#3B60C5] absolute -bottom-1 -left-1" />
                            <div className="w-2 h-2 bg-[#FFFBF3] border border-[#3B60C5] absolute -bottom-1 -right-1" />

                            {/* AI Proposal Badge */}
                            <div
                              className={`px-1.5 py-0.5 font-mono text-[8px] uppercase tracking-wider inline-flex items-center space-x-1 self-start ${
                                diffStatus === "committed"
                                  ? "bg-[#212121] text-[#FFFBF3]"
                                  : "bg-[#3B60C5] text-[#FFFBF3]"
                              }`}
                            >
                              <span className="w-1.5 h-1.5 bg-[#EC633D]" />
                              <span>
                                {diffStatus === "committed"
                                  ? "COMMITTED [REV.5]"
                                  : "PROPOSED DIFF: +19.2 m²"}
                              </span>
                            </div>

                            <div className="text-center my-auto">
                              <div className="font-mono text-[11px] font-bold text-[#3B60C5]">
                                OUTDOOR DINING TERRACE
                              </div>
                              <div className="font-mono text-[9px] text-[#212121] mt-0.5">
                                +2,400mm CANTILEVER
                              </div>
                              <div className="font-mono text-[9px] text-[#EC633D] mt-0.5">
                                {louverDensity} TIMBER LOUVERS
                              </div>
                            </div>

                            <div className="font-mono text-[8px] text-[#3B60C5] border-t border-[#3B60C5]/30 pt-1 flex justify-between">
                              <span>SLIDING GLAZE</span>
                              <span>PASS</span>
                            </div>
                          </div>
                        )}
                      </>
                    )}

                    {/* User-Placed Drafting Stamps */}
                    {placedStamps.map((stamp) => (
                      <div
                        key={stamp.id}
                        style={{ left: `${stamp.x}%`, top: `${stamp.y}%` }}
                        className="absolute -translate-x-1/2 -translate-y-1/2 bg-[#EC633D] text-[#FFFBF3] border border-[#212121] px-2 py-0.5 font-mono text-[9px] whitespace-nowrap shadow-[2px_2px_0px_#212121] z-20"
                      >
                        {stamp.label}
                      </div>
                    ))}
                  </div>
                </div>

                {/* Sheet Bottom Title Block & Dimension String */}
                <div className="border-t border-[#212121]/20 pt-2.5 flex items-center justify-between font-mono text-[10px] text-[#5B5B5B]">
                  <div className="flex items-center space-x-4">
                    <span className="text-[#212121] font-semibold">
                      {isBlankCanvas
                        ? "TOTAL GFA: 0.0 m² (BLANK CANVAS)"
                        : `TOTAL GFA: 163.7 m² ${diffStatus !== "discarded" ? "(+19.2 m² TERRACE)" : ""}`}
                    </span>
                    <span>WALL ASSEMBLY: {slabThickness}mm COMPOSITE</span>
                  </div>
                  <div className="flex items-center space-x-2">
                    <span className="px-1.5 py-0.5 bg-[#EAE0CE] border border-[#212121]/20 text-[#212121]">
                      SCALE 1:100
                    </span>
                    <span className="px-1.5 py-0.5 bg-[#3B60C5]/10 border border-[#3B60C5]/30 text-[#3B60C5]">
                      BIM LOD 350
                    </span>
                  </div>
                </div>
                </>}
              </div>
            )}

            {/* ================= 3D AXONOMETRIC & SECTION VIEWPORT ================= */}
            {(viewportMode === "3d" ||
              viewportMode === "section" ||
              viewportMode === "sun" ||
              viewportMode === "split") && (
              <div className="js-tilt-target relative w-full max-w-[920px] h-[560px] flex items-center justify-center mx-auto">
                <svg
                  ref={svg3dRef}
                  className="w-full h-full select-none overflow-visible"
                  viewBox="0 0 1000 720"
                  xmlns="http://www.w3.org/2000/svg"
                >
                  <defs>
                    <pattern
                      id="shadow-hatch"
                      width="6"
                      height="6"
                      patternTransform="rotate(45 0 0)"
                      patternUnits="userSpaceOnUse"
                    >
                      <line
                        x1="0"
                        y1="0"
                        x2="0"
                        y2="6"
                        stroke="#212121"
                        strokeOpacity="0.22"
                        strokeWidth="1.5"
                      />
                    </pattern>
                    <pattern
                      id="cobalt-hatch"
                      width="8"
                      height="8"
                      patternTransform="rotate(-30 0 0)"
                      patternUnits="userSpaceOnUse"
                    >
                      <line
                        x1="0"
                        y1="0"
                        x2="0"
                        y2="8"
                        stroke="#3B60C5"
                        strokeOpacity="0.25"
                        strokeWidth="1.5"
                      />
                    </pattern>
                    <marker
                      id="dim-tick"
                      markerHeight="6"
                      markerWidth="6"
                      orient="auto"
                      refX="3"
                      refY="3"
                    >
                      <path d="M 0 6 L 6 0" stroke="#EC633D" strokeWidth="1.2" />
                    </marker>
                  </defs>

                  {/* 1. Isometric Ground Datum Grid Plane */}
                  <g id="ground-plane" opacity="0.65">
                    <polygon
                      points="500,90 920,330 500,570 80,330"
                      fill="#EAE0CE"
                      fillOpacity="0.35"
                      stroke="#212121"
                      strokeDasharray="4 4"
                      strokeOpacity="0.35"
                      strokeWidth="1"
                    />
                    <line
                      x1="416"
                      y1="138"
                      x2="836"
                      y2="378"
                      stroke="#212121"
                      strokeOpacity="0.12"
                      strokeWidth="0.75"
                    />
                    <line
                      x1="332"
                      y1="186"
                      x2="752"
                      y2="426"
                      stroke="#212121"
                      strokeOpacity="0.12"
                      strokeWidth="0.75"
                    />
                    <line
                      x1="248"
                      y1="234"
                      x2="668"
                      y2="474"
                      stroke="#212121"
                      strokeOpacity="0.12"
                      strokeWidth="0.75"
                    />
                    <line
                      x1="164"
                      y1="282"
                      x2="584"
                      y2="522"
                      stroke="#212121"
                      strokeOpacity="0.12"
                      strokeWidth="0.75"
                    />
                    <line
                      x1="584"
                      y1="138"
                      x2="164"
                      y2="378"
                      stroke="#212121"
                      strokeOpacity="0.12"
                      strokeWidth="0.75"
                    />
                    <line
                      x1="668"
                      y1="186"
                      x2="248"
                      y2="426"
                      stroke="#212121"
                      strokeOpacity="0.12"
                      strokeWidth="0.75"
                    />
                    <line
                      x1="752"
                      y1="234"
                      x2="332"
                      y2="474"
                      stroke="#212121"
                      strokeOpacity="0.12"
                      strokeWidth="0.75"
                    />
                    <line
                      x1="836"
                      y1="282"
                      x2="416"
                      y2="522"
                      stroke="#212121"
                      strokeOpacity="0.12"
                      strokeWidth="0.75"
                    />
                  </g>

                  {/* 2. Structural Axis Callout Bubbles */}
                  <g id="grid-markers" fontFamily="JetBrains Mono" fontSize="9">
                    <line
                      x1="248"
                      y1="234"
                      x2="200"
                      y2="206"
                      stroke="#5B5B5B"
                      strokeDasharray="2 2"
                      strokeWidth="0.75"
                    />
                    <rect
                      x="180"
                      y="192"
                      width="20"
                      height="20"
                      fill="#FDF8F0"
                      stroke="#212121"
                      strokeWidth="1"
                    />
                    <text
                      x="190"
                      y="205"
                      textAnchor="middle"
                      fill="#212121"
                      fontWeight="600"
                    >
                      A
                    </text>

                    <line
                      x1="332"
                      y1="186"
                      x2="284"
                      y2="158"
                      stroke="#5B5B5B"
                      strokeDasharray="2 2"
                      strokeWidth="0.75"
                    />
                    <rect
                      x="264"
                      y="144"
                      width="20"
                      height="20"
                      fill="#FDF8F0"
                      stroke="#212121"
                      strokeWidth="1"
                    />
                    <text
                      x="274"
                      y="157"
                      textAnchor="middle"
                      fill="#212121"
                      fontWeight="600"
                    >
                      B
                    </text>

                    <line
                      x1="416"
                      y1="138"
                      x2="368"
                      y2="110"
                      stroke="#5B5B5B"
                      strokeDasharray="2 2"
                      strokeWidth="0.75"
                    />
                    <rect
                      x="348"
                      y="96"
                      width="20"
                      height="20"
                      fill="#FDF8F0"
                      stroke="#212121"
                      strokeWidth="1"
                    />
                    <text
                      x="358"
                      y="109"
                      textAnchor="middle"
                      fill="#212121"
                      fontWeight="600"
                    >
                      C
                    </text>
                  </g>

                  {/* 3. Cast Sun Shadows (Dynamic via Shadow Angle Slider) */}
                  {!isBlankCanvas && (
                    <>
                      <g id="cast-shadows">
                        <polygon
                          points="500,470 760,320 845,368 585,518"
                          fill="url(#shadow-hatch)"
                        />
                        <polygon
                          points="300,355 500,470 435,508 235,393"
                          fill="url(#shadow-hatch)"
                        />
                      </g>

                      {/* 4. Foundation Plinth Slab (+0.00m to +0.45m) */}
                      <g id="podium-plinth">
                        <polygon
                          points="480,190 760,350 480,510 200,350"
                          fill={wireframeMode ? "none" : "#F5EFE4"}
                          stroke="#212121"
                          strokeWidth="1.2"
                        />
                        <polygon
                          points="200,350 480,510 480,526 200,366"
                          fill={wireframeMode ? "none" : "#D8CEBE"}
                          stroke="#212121"
                          strokeWidth="1.2"
                        />
                        <polygon
                          points="480,510 760,350 760,366 480,526"
                          fill={wireframeMode ? "none" : "#C7B9A5"}
                          stroke="#212121"
                          strokeWidth="1.2"
                        />
                      </g>

                      {/* 5. Central Courtyard Void */}
                      <g
                        id="courtyard-void"
                        onClick={() => setSelectedEntityKey("courtyard")}
                        className="cursor-pointer"
                      >
                        <polygon
                          points="470,290 590,360 470,430 350,360"
                          fill="#EAE0CE"
                          stroke="#212121"
                          strokeWidth="1"
                        />
                        <text
                          x="470"
                          y="364"
                          textAnchor="middle"
                          fontFamily="JetBrains Mono"
                          fontSize="9"
                          fill="#5B5B5B"
                          letterSpacing="1"
                        >
                          COURTYARD [+0.15]
                        </text>
                      </g>

                      {/* 6. Primary Living & Dining Pavilion Volume */}
                      <g
                        id="living-volume"
                        onClick={() => setSelectedEntityKey("living")}
                        className={`cursor-pointer transition-opacity ${
                          isolateDiff ? "opacity-25" : "opacity-100"
                        }`}
                      >
                        {/* Left Wall Extrusion */}
                        <polygon
                          points="230,332 450,458 450,348 230,222"
                          fill={wireframeMode ? "none" : "#EAE0CE"}
                          stroke="#212121"
                          strokeWidth="1.5"
                        />
                        {/* Right Wall Extrusion */}
                        <polygon
                          points="450,458 610,366 610,256 450,348"
                          fill={wireframeMode ? "none" : "#DFD3C0"}
                          stroke="#212121"
                          strokeWidth="1.5"
                        />
                        {/* Glazed Curtain Wall */}
                        <polygon
                          points="465,442 595,367 595,272 465,347"
                          fill="#3B60C5"
                          fillOpacity="0.14"
                          stroke="#3B60C5"
                          strokeWidth="1"
                        />
                        {/* Roof Slab (Animated by Extrusion Height Slider) */}
                        <g className="js-extrude-roof">
                          <polygon
                            points="390,130 610,256 450,348 230,222"
                            fill={
                              sectionCut
                                ? "rgba(236,99,61,0.12)"
                                : wireframeMode
                                ? "none"
                                : "#FDF8F0"
                            }
                            stroke={sectionCut ? "#EC633D" : "#212121"}
                            strokeDasharray={sectionCut ? "4 2" : undefined}
                            strokeWidth="1.8"
                          />
                          <text
                            x="420"
                            y="245"
                            textAnchor="middle"
                            fontFamily="JetBrains Mono"
                            fontSize="10"
                            fontWeight="600"
                            fill="#212121"
                          >
                            LIVING PAVILION
                          </text>
                          <text
                            x="420"
                            y="258"
                            textAnchor="middle"
                            fontFamily="JetBrains Mono"
                            fontSize="8"
                            fill="#5B5B5B"
                          >
                            H: +{(extrusionHeight / 1000).toFixed(2)}m // 68.5 m²
                          </text>
                        </g>
                      </g>

                      {/* 7. North-East Master Suite Volume */}
                      <g
                        id="master-suite-volume"
                        onClick={() => setSelectedEntityKey("master")}
                        className={`cursor-pointer transition-opacity ${
                          isolateDiff ? "opacity-25" : "opacity-100"
                        }`}
                      >
                        <polygon
                          points="480,190 680,305 680,210 480,95"
                          fill={wireframeMode ? "none" : "#E5DAC6"}
                          stroke="#212121"
                          strokeWidth="1.5"
                        />
                        <polygon
                          points="390,130 480,190 480,95 390,35"
                          fill={wireframeMode ? "none" : "#EAE0CE"}
                          stroke="#212121"
                          strokeWidth="1.5"
                        />
                        <g className="js-extrude-roof">
                          <polygon
                            points="480,45 680,160 590,212 390,97"
                            fill={wireframeMode ? "none" : "#FDF8F0"}
                            stroke="#212121"
                            strokeWidth="1.5"
                          />
                          <text
                            x="535"
                            y="135"
                            textAnchor="middle"
                            fontFamily="JetBrains Mono"
                            fontSize="9"
                            fontWeight="600"
                            fill="#212121"
                          >
                            MASTER SUITE
                          </text>
                        </g>
                      </g>

                      {/* 8. SELECTED / AI-MODIFIED VOLUME: East Terrace Extension */}
                      {diffStatus !== "discarded" && (
                        <g
                          id="target-terrace-extension"
                          onClick={() => setSelectedEntityKey("terrace")}
                          className="cursor-pointer"
                        >
                          {/* Extended Floor Deck */}
                          <polygon
                            points="610,366 740,441 580,533 450,458"
                            fill="url(#cobalt-hatch)"
                            stroke="#3B60C5"
                            strokeWidth="1.8"
                          />
                          {/* Cantilevered Pergola Roof Frame */}
                          <g className="js-extrude-roof">
                            <polygon
                              className="js-3d-wire"
                              points="610,256 740,331 580,423 450,348"
                              fill="#3B60C5"
                              fillOpacity="0.12"
                              stroke="#3B60C5"
                              strokeWidth="2"
                            />
                            {/* Timber Shading Louvers */}
                            <line
                              x1="590"
                              y1="268"
                              x2="720"
                              y2="343"
                              stroke="#3B60C5"
                              strokeWidth="1"
                            />
                            <line
                              x1="565"
                              y1="282"
                              x2="695"
                              y2="357"
                              stroke="#3B60C5"
                              strokeWidth="1"
                            />
                            <line
                              x1="540"
                              y1="296"
                              x2="670"
                              y2="371"
                              stroke="#3B60C5"
                              strokeWidth="1"
                            />
                            <line
                              x1="515"
                              y1="310"
                              x2="645"
                              y2="385"
                              stroke="#3B60C5"
                              strokeWidth="1"
                            />
                            <line
                              x1="490"
                              y1="324"
                              x2="620"
                              y2="399"
                              stroke="#3B60C5"
                              strokeWidth="1"
                            />
                            <line
                              x1="465"
                              y1="338"
                              x2="595"
                              y2="413"
                              stroke="#3B60C5"
                              strokeWidth="1"
                            />
                          </g>

                          {/* Vertical Structural Steel Columns */}
                          <line
                            x1="740"
                            y1="441"
                            x2="740"
                            y2="331"
                            stroke="#3B60C5"
                            strokeWidth="2"
                          />
                          <line
                            x1="580"
                            y1="533"
                            x2="580"
                            y2="423"
                            stroke="#3B60C5"
                            strokeWidth="2"
                          />

                          {/* Vertex Selection Nodes */}
                          <rect
                            x="736"
                            y="327"
                            width="8"
                            height="8"
                            fill="#FFFBF3"
                            stroke="#EC633D"
                            strokeWidth="2"
                          />
                          <rect
                            x="576"
                            y="419"
                            width="8"
                            height="8"
                            fill="#FFFBF3"
                            stroke="#EC633D"
                            strokeWidth="2"
                          />
                          <rect
                            x="576"
                            y="529"
                            width="8"
                            height="8"
                            fill="#FFFBF3"
                            stroke="#3B60C5"
                            strokeWidth="2"
                          />

                          {/* Floating Callout Flag */}
                          <line
                            x1="740"
                            y1="331"
                            x2="795"
                            y2="275"
                            stroke="#EC633D"
                            strokeWidth="1.2"
                          />
                          <rect
                            x="795"
                            y="248"
                            width="175"
                            height="44"
                            fill="#FDF8F0"
                            stroke="#EC633D"
                            strokeWidth="1.2"
                          />
                          <rect
                            x="795"
                            y="248"
                            width="4"
                            height="44"
                            fill="#EC633D"
                          />
                          <text
                            x="807"
                            y="265"
                            fontFamily="JetBrains Mono"
                            fontSize="9"
                            fontWeight="600"
                            fill="#EC633D"
                          >
                            {diffStatus === "committed"
                              ? "BIM COMMITTED [REV.5]"
                              : "AI PROPOSED DIFF [REV.4]"}
                          </text>
                          <text
                            x="807"
                            y="281"
                            fontFamily="JetBrains Mono"
                            fontSize="9"
                            fill="#212121"
                          >
                            +2.4m TERRACE CANTILEVER
                          </text>
                        </g>
                      )}

                      {/* 9. Technical Dimension Strings */}
                      <g
                        id="dimension-strings"
                        fontFamily="JetBrains Mono"
                        fontSize="9"
                        fill="#EC633D"
                      >
                        <line
                          x1="450"
                          y1="485"
                          x2="580"
                          y2="560"
                          stroke="#EC633D"
                          strokeWidth="1"
                          markerStart="url(#dim-tick)"
                          markerEnd="url(#dim-tick)"
                        />
                        <rect
                          x="485"
                          y="514"
                          width="62"
                          height="16"
                          fill="#FDF8F0"
                          stroke="#EC633D"
                          strokeWidth="0.75"
                        />
                        <text
                          x="516"
                          y="525"
                          textAnchor="middle"
                          fontWeight="600"
                        >
                          2,400 mm
                        </text>

                        <line
                          x1="210"
                          y1="332"
                          x2="210"
                          y2="222"
                          stroke="#EC633D"
                          strokeWidth="1"
                          markerStart="url(#dim-tick)"
                          markerEnd="url(#dim-tick)"
                        />
                        <rect
                          x="140"
                          y="269"
                          width="62"
                          height="16"
                          fill="#FDF8F0"
                          stroke="#EC633D"
                          strokeWidth="0.75"
                        />
                        <text
                          x="171"
                          y="280"
                          textAnchor="middle"
                          fontWeight="600"
                        >
                          {extrusionHeight.toLocaleString()} mm
                        </text>
                      </g>
                    </>
                  )}
                </svg>
              </div>
            )}
          </div>}

          {/* Bottom-Center Zoom & Mode Bar */}
          <div className="absolute bottom-4 left-1/2 -translate-x-1/2 z-20 flex items-center bg-[#FDF8F0] border border-[#212121] shadow-[3px_3px_0px_rgba(33,33,33,0.12)] px-2 py-1 space-x-2">
            <button
              type="button"
              aria-label={savedMode ? "Zoom out" : undefined}
              disabled={cameraDisabled}
              onClick={() => savedAxo ? axoCamera.current?.zoomBy(-15) : setZoom((z) => Math.max(60, z - 15))}
              className={`w-6 h-6 flex items-center justify-center font-mono text-xs hover:bg-[#EAE0CE] cursor-pointer ${savedAxo ? "studio-axo-control" : ""}`}
            >
              -
            </button>
            <span className="font-mono text-[11px] font-semibold text-[#212121] min-w-[44px] text-center">
              {savedAxo ? axoZoom : zoom}%
            </span>
            <button
              type="button"
              aria-label={savedMode ? "Zoom in" : undefined}
              disabled={cameraDisabled}
              onClick={() => savedAxo ? axoCamera.current?.zoomBy(15) : setZoom((z) => Math.min(180, z + 15))}
              className={`w-6 h-6 flex items-center justify-center font-mono text-xs hover:bg-[#EAE0CE] cursor-pointer ${savedAxo ? "studio-axo-control" : ""}`}
            >
              +
            </button>
            {!savedMode && <>
            <div className="h-4 w-px bg-[#212121]/20" />
            <span className="hidden sm:inline font-mono text-[10px] text-[#5B5B5B] px-1">
              ACTIVE ENTITY:{" "}
              <strong className="text-[#3B60C5]">{inspected.id}</strong>
            </span>
            </>}

            </div>

          {!savedMode && <>
          {/* Bottom-Right CAD Title Block Stamp */}
          <div className="hidden lg:block absolute bottom-4 right-4 z-20 bg-[#FDF8F0]/95 border border-[#212121] w-72 shadow-[3px_3px_0px_rgba(33,33,33,0.1)] pointer-events-none">
            <div className="grid grid-cols-3 border-b border-[#212121]/20 font-mono text-[9px]">
              <div className="p-1.5 border-r border-[#212121]/20">
                <div className="text-[#5B5B5B]">PROJECT</div>
                <div className="font-semibold text-[#212121]">
                  {projectMeta.code}
                </div>
              </div>
              <div className="p-1.5 border-r border-[#212121]/20">
                <div className="text-[#5B5B5B]">SCALE</div>
                <div className="font-semibold text-[#212121]">1:100 @ A1</div>
              </div>
              <div className="p-1.5">
                <div className="text-[#5B5B5B]">SHEET</div>
                <div className="font-semibold text-[#EC633D]">
                  {viewportMode === "2d" ? "A-101 PLAN" : "AXO-04"}
                </div>
              </div>
            </div>
            <div className="p-2 flex items-center justify-between">
              <div>
                <div className="font-serif text-sm text-[#212121] leading-none">
                  {projectMeta.name} / Massing
                </div>
                <div className="font-mono text-[8px] text-[#5B5B5B] mt-0.5 uppercase tracking-widest">
                  BUILDGEN ARCHITECTURAL STUDIO
                </div>
              </div>
              <div className="w-5 h-5 border border-[#212121] flex items-center justify-center font-mono text-[9px] font-bold">
                N
              </div>
            </div>
          </div>
          </>}

          </section>

        {/* RIGHT PANEL: AI ARCHITECT COPILOT & BIM INSPECTOR (360px) */}
        <aside className="hidden lg:flex w-[360px] bg-[#EAE0CE] border-l border-[#212121]/15 flex-col justify-between z-30 shrink-0 overflow-hidden">
          {copilotPanelBody}
        </aside>

        {/* Mobile Slide-Over Drawer: Left Tools & 3D Matrix */}
        {mobileToolsOpen && (
          <div className="fixed inset-0 z-50 lg:hidden flex">
            <div
              onClick={() => setMobileToolsOpen(false)}
              className="fixed inset-0 bg-[#212121]/50 backdrop-blur-xs transition-opacity"
              aria-hidden="true"
            />
            <aside className="relative w-[320px] max-w-[85vw] bg-[#EAE0CE] border-r border-[#212121] z-50 flex flex-col justify-between h-full overflow-hidden shadow-2xl">
              <div className="p-3 border-b border-[#212121]/20 flex items-center justify-between bg-[#FDF8F0] shrink-0">
                <div className="font-mono text-xs font-bold uppercase tracking-wider text-[#212121]">
                  {savedMode ? "Tools" : "Tools & 3D Matrix"}
                </div>
                <button
                  type="button"
                  onClick={() => setMobileToolsOpen(false)}
                  className="p-1 text-[#212121] hover:bg-[#EAE0CE] border border-[#212121]/20 cursor-pointer"
                  aria-label="Close tools drawer"
                >
                  {savedMode ? <X size={18} aria-hidden="true" /> : <span className="material-symbols-outlined text-[18px] block">close</span>}
                </button>
              </div>
              {toolsPanelBody}
            </aside>
          </div>
        )}

        {/* Mobile Slide-Over Drawer: Right AI Copilot & BIM Inspector */}
        {mobileCopilotOpen && (
          <div className="fixed inset-0 z-50 lg:hidden flex justify-end">
            <div
              onClick={() => setMobileCopilotOpen(false)}
              className="fixed inset-0 bg-[#212121]/50 backdrop-blur-xs transition-opacity"
              aria-hidden="true"
            />
            <aside className="relative w-[360px] max-w-[90vw] bg-[#EAE0CE] border-l border-[#212121] z-50 flex flex-col justify-between h-full overflow-hidden shadow-2xl">
              <div className="p-3.5 border-b border-[#212121]/20 flex items-center justify-between bg-[#FDF8F0] shrink-0">
                <div className="flex items-center space-x-2">
                  {savedMode ? <Sparkles size={18} className="text-[#EC633D]" aria-hidden="true" />
                    : <span className="material-symbols-outlined text-[#EC633D] text-[18px]">auto_awesome</span>}
                  <span className="font-mono text-xs font-bold uppercase tracking-wider text-[#212121]">
                    {savedMode ? "Findings" : "AI Architect Copilot"}
                  </span>
                </div>
                <button
                  type="button"
                  onClick={() => setMobileCopilotOpen(false)}
                  className="p-1 text-[#212121] hover:bg-[#EAE0CE] border border-[#212121]/20 cursor-pointer"
                  aria-label="Close copilot drawer"
                >
                  {savedMode ? <X size={18} aria-hidden="true" /> : <span className="material-symbols-outlined text-[18px] block">close</span>}
                </button>
              </div>
              {copilotPanelBody}
            </aside>
          </div>
        )}
      </main>
    </div>
  );

}
