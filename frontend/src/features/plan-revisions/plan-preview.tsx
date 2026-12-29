import { footprintParts, roomBounds, type PlanGeometry, type PlanRoom, type PointMm, type RingMm } from "@/shared/contracts/plan-geometry";
import { wallPoint } from "@/shared/contracts/wall-geometry";
import type { PointerEventHandler, ReactNode, SVGProps } from "react";

export const svgPoint = ([x, y]: PointMm) => `${x},${-y}`;
const footprintPath = (parts: RingMm[][]) =>
  parts.flatMap(part => part.map(ring => `M ${ring.map(svgPoint).join(" L ")} Z`)).join(" ");

export function planViewBox(geometry: PlanGeometry) {
  const points = [...geometry.plot, ...[...geometry.rooms, ...(geometry.entrances ?? [])].flatMap(room => {
    const { left, bottom, right, top } = roomBounds(room);
    return [[left, bottom], [right, top]];
  }),
    ...geometry.walls.flatMap(wall => [wall.start, wall.end])];
  const x = points.map(point => point[0]);
  const y = points.map(point => -point[1]);
  const left = Math.min(...x);
  const top = Math.min(...y);
  const width = Math.max(...x) - left;
  const height = Math.max(...y) - top;
  const margin = Math.max(width, height) * 0.05;
  return [left - margin, top - margin, width + 2 * margin, height + 2 * margin];
}

export function ZoneOutline({ room, ...props }: { room: PlanRoom } & Omit<SVGProps<SVGElement>, "ref">) {
  if ("polygon" in room) return <polygon points={room.polygon.map(svgPoint).join(" ")} {...props} />;
  return <path d={footprintPath(footprintParts(room.geometry))} {...props} fillRule="evenodd" />;
}

export function PlanPreview({ geometry, label }: { geometry: PlanGeometry; label: string }) {
  return (
    <svg role="img" aria-label={label} className="w-full max-h-[32rem] bg-[#FAF6EF] border border-[#212121]/20"
      viewBox={planViewBox(geometry).join(" ")}>
      <PlanDrawing geometry={geometry} />
    </svg>
  );
}

export function PlanDrawing({ geometry, roomPointerDown, selectRoom, overlay }: {
  geometry: PlanGeometry;
  roomPointerDown?: (id: string) => PointerEventHandler<SVGElement>;
  selectRoom?: (id: string) => void;
  overlay?: ReactNode;
}) {
  const walls = new Map(geometry.walls.map(wall => [wall.id, wall]));
  return (
    <>
      <polygon points={geometry.plot.map(svgPoint).join(" ")} fill="white" stroke="#475569"
        strokeWidth="1.5" vectorEffect="non-scaling-stroke" />
      {geometry.interiorBoundary && <path d={footprintPath(footprintParts(geometry.interiorBoundary))}
        fill="none" stroke="#64748B" strokeDasharray="4 3" vectorEffect="non-scaling-stroke">
        <title>Interior boundary</title>
      </path>}
      {geometry.rooms.map(room => <ZoneOutline key={room.id} room={room} data-element-id={room.id}
        onPointerDown={roomPointerDown?.(room.id)} tabIndex={selectRoom ? 0 : undefined}
        onKeyDown={selectRoom ? event => {
          if (event.key === "Enter" || event.key === " ") {
            event.preventDefault();
            selectRoom(room.id);
          }
        } : undefined} fill="#BFDBFE" fillOpacity="0.65" stroke="#1E40AF" strokeWidth="1.5" vectorEffect="non-scaling-stroke">
        <title>{room.type} ({room.id})</title>
      </ZoneOutline>)}
      {geometry.entrances?.map(entrance => <ZoneOutline key={entrance.id} room={entrance} data-element-id={entrance.id}
        fill="#FED7AA" stroke="#9A3412" strokeWidth="1.5" vectorEffect="non-scaling-stroke">
        <title>Entrance placement ({entrance.id})</title>
      </ZoneOutline>)}
      <g pointerEvents={roomPointerDown ? "none" : undefined}>
        {geometry.walls.map(wall => <polyline key={wall.id} data-element-id={wall.id}
          points={[wall.start, wall.end].map(svgPoint).join(" ")} stroke="#1F2937" strokeWidth={wall.thicknessMm} />)}
        {geometry.openings.map(opening => {
          const wall = walls.get(opening.wallId);
          return wall && <polyline key={opening.id} data-element-id={opening.id}
            points={[wallPoint(wall, opening.offsetMm), wallPoint(wall, opening.offsetMm + opening.widthMm)].map(svgPoint).join(" ")}
            stroke={opening.kind === "door" ? "#B45309" : "#0891B2"} strokeWidth={wall.thicknessMm} />;
        })}
      </g>
      {overlay}
    </>
  );
}
