import { useEffect, useMemo, useRef, useState, type PointerEvent } from "react";
import { PlanDrawing, planViewBox, svgPoint } from "@/features/plan-revisions/studio-api";
import type { PlanGeometry, PointMm } from "@/shared/contracts/plan-geometry";
import { editRoom, rectangleBounds, resizeHandlePoint, resizeHandles, type RoomEdit } from "./model/room-edits";
import type { SavedStudio } from "./use-saved-studio";

interface Gesture {
  pointerId: number;
  geometry: PlanGeometry;
  command: RoomEdit;
  inverse: DOMMatrix;
  origin: PointMm;
}

function localPoint(event: { clientX: number; clientY: number }, inverse: DOMMatrix): PointMm {
  const point = new DOMPoint(event.clientX, event.clientY).matrixTransform(inverse);
  return [point.x, -point.y];
}

export function CanonicalSheet({ editor, panTool, readCursor }: {
  editor: SavedStudio;
  panTool: boolean;
  readCursor: (point: PointMm) => void;
}) {
  const { head, geometry, selection, selectedRoom, saving, setGestureActive } = editor;
  const svg = useRef<SVGSVGElement>(null);
  const gesture = useRef<Gesture | null>(null);
  const [preview, setPreview] = useState<PlanGeometry>();
  const [unitsPerPixel, setUnitsPerPixel] = useState(0);
  const viewBox = useMemo(() => head ? planViewBox(head.geometry) : null, [head]);
  const handles = useMemo(() => geometry && selectedRoom ? resizeHandles(geometry, selectedRoom) : [],
    [geometry, selectedRoom]);

  useEffect(() => {
    const element = svg.current;
    if (!element || !viewBox) return;
    const observer = new ResizeObserver(() => {
      setUnitsPerPixel(Math.max(viewBox[2] / element.clientWidth, viewBox[3] / element.clientHeight));
    });
    observer.observe(element);
    return () => observer.disconnect();
  }, [viewBox]);

  useEffect(() => {
    const cancelOnEscape = (event: KeyboardEvent) => {
      if (event.key !== "Escape" || !gesture.current) return;
      const { pointerId } = gesture.current;
      gesture.current = null;
      if (svg.current?.hasPointerCapture(pointerId)) svg.current.releasePointerCapture(pointerId);
      setPreview(undefined);
      setGestureActive(false);
    };
    window.addEventListener("keydown", cancelOnEscape);
    return () => window.removeEventListener("keydown", cancelOnEscape);
  }, [setGestureActive]);

  if (!viewBox || !geometry) return null;
  const drawnGeometry = preview ?? geometry;
  const drawnRoom = drawnGeometry.rooms.find(room => room.id === selection);
  const drawnBounds = drawnRoom && rectangleBounds(drawnRoom.polygon);

  function start(event: PointerEvent<SVGElement>, command: RoomEdit) {
    if (!svg.current || !geometry || panTool || saving || event.shiftKey || event.button !== 0 || !event.isPrimary) return;
    event.stopPropagation();
    if (gesture.current) return;
    editor.select(command.roomId);
    editor.setFeedback("");
    const inverse = svg.current.getScreenCTM()?.inverse();
    if (!inverse || !Number.isFinite(inverse.a)) return;
    const origin = localPoint(event, inverse);
    svg.current.setPointerCapture(event.pointerId);
    gesture.current = { pointerId: event.pointerId, geometry, command, inverse, origin };
    setGestureActive(true);
  }

  function proposed(event: PointerEvent, active: Gesture) {
    const [x, y] = localPoint(event, active.inverse);
    return editRoom(active.geometry, active.command, [x - active.origin[0], y - active.origin[1]]);
  }

  function move(event: PointerEvent<SVGSVGElement>) {
    const inverse = event.currentTarget.getScreenCTM()?.inverse();
    if (inverse && Number.isFinite(inverse.a)) readCursor(localPoint(event, inverse));
    const active = gesture.current;
    if (!active || active.pointerId !== event.pointerId) return;
    try {
      setPreview(proposed(event, active));
    } catch {
      setPreview(undefined);
    }
  }

  function finish(event: PointerEvent<SVGSVGElement>, commit: boolean) {
    const active = gesture.current;
    if (!active || active.pointerId !== event.pointerId) return;
    gesture.current = null;
    setGestureActive(false);
    setPreview(undefined);
    if (!commit || saving) return;
    try {
      editor.commit(active.geometry, proposed(event, active));
    } catch (cause) {
      editor.setFeedback(cause instanceof Error ? cause.message : "This room edit is unavailable.");
    }
  }

  return (
    <svg ref={svg} role="group" aria-label="Studio plan geometry"
      data-brief-version={editor.snapshot?.briefVersionId}
      data-revision-id={editor.snapshot?.kind === "revision" ? editor.snapshot.revisionId : undefined}
      data-draft-token={editor.snapshot?.kind === "draft" ? editor.snapshot.draftToken : undefined}
      className="absolute inset-0 h-full w-full select-none touch-none" viewBox={viewBox.join(" ")}
      onPointerMove={move} onPointerUp={event => finish(event, true)}
      onPointerCancel={event => finish(event, false)} onLostPointerCapture={event => finish(event, false)}
      onPointerDown={event => {
        if (!panTool && !saving && !event.shiftKey && event.button === 0 && event.isPrimary) {
          editor.select(undefined);
          editor.setFeedback("");
        }
      }}>
      <PlanDrawing geometry={drawnGeometry} roomPointerDown={id => event => start(event, { roomId: id })}
        selectRoom={panTool || saving ? undefined : id => { editor.select(id); editor.setFeedback(""); }}
        overlay={drawnRoom && <>
          <polygon points={drawnRoom.polygon.map(svgPoint).join(" ")} fill="none" stroke="#EC633D"
            strokeWidth="2" vectorEffect="non-scaling-stroke" pointerEvents="none" />
          {drawnBounds && !panTool && !saving && Number.isFinite(unitsPerPixel) && unitsPerPixel > 0 && handles.map(({ side, axis }) => {
            const point = resizeHandlePoint(drawnBounds, side);
            return <g key={side} transform={`translate(${point[0]} ${-point[1]}) scale(${unitsPerPixel})`}
              aria-label={`Resize ${side} edge`} data-resize-edge={side}
              className={axis === 0 ? "cursor-ew-resize" : "cursor-ns-resize"}
              onPointerDown={event => start(event, { roomId: drawnRoom.id, side })}>
              <title>Resize {side} edge</title>
              <circle r="13" fill="transparent" />
              <circle r="4" fill="#FFFBF3" stroke="#EC633D" strokeWidth="2" pointerEvents="none" />
              <text x="0" y="-8" textAnchor="middle" fontSize="9" fill="#212121" pointerEvents="none">{side}</text>
            </g>;
          })}
        </>} />
    </svg>
  );
}
