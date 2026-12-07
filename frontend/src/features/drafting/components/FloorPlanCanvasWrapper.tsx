import { useHydrated } from "@/shared/hooks/use-hydrated";

import React, { lazy, Suspense } from "react";
import { DraftingTool,FloorPlan } from "../model/types";

const KonvaCanvas = lazy(() => import("./KonvaCanvas").then(({ KonvaCanvas }) => ({ default: KonvaCanvas })));

const loadingCanvas = (
  <section className="flex-1 flex flex-col items-center justify-center bg-slate-100 blueprint-grid-canvas font-mono text-xs text-slate-500">
    <div className="p-4 bg-white border border-slate-300 shadow-md flex items-center gap-2">
      <div className="w-3 h-3 bg-sky-600 rounded-full animate-ping"></div>
      <span>INITIALIZING DRAFTING ENGINE (KONVA.JS)...</span>
    </div>
  </section>
);

interface FloorPlanCanvasWrapperProps {
  plan: FloorPlan;
  onUpdatePlan: (updatedPlan: FloorPlan, recordHistory?: boolean) => void;
  activeTool: DraftingTool;
  onSelectTool: (tool: DraftingTool) => void;
  selectedRoomIds: string[];
  onSelectRooms: (roomIds: string[]) => void;
  onUpdateCoordinates?: (xMeters: number, yMeters: number) => void;
  snapEnabled: boolean;
  onToggleSnap: () => void;
  isActivePanel?: boolean;
  onMouseEnter?: () => void;
  onUndoCanvas?: () => void;
  canUndoCanvas?: boolean;
  onRedoCanvas?: () => void;
  canRedoCanvas?: boolean;
}

export const FloorPlanCanvasWrapper: React.FC<FloorPlanCanvasWrapperProps> = (
  props
) => {
  const mounted = useHydrated();

  if (!mounted) {
    return (
      <section className="flex-1 flex flex-col items-center justify-center bg-slate-100 blueprint-grid-canvas font-mono text-xs text-slate-500">
        <div className="p-4 bg-white border border-slate-300 shadow-md flex items-center gap-2">
          <div className="w-3 h-3 bg-sky-600 rounded-full animate-ping"></div>
          <span>LOADING CANVAS...</span>
        </div>
      </section>
    );
  }

  return <Suspense fallback={loadingCanvas}><KonvaCanvas {...props} /></Suspense>;
};
