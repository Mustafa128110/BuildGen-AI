import type { PlanGeometry, PointMm } from "@/shared/contracts/plan-geometry";
import { wallPoint } from "./model/geometry-edits";

const svgPoint = ([x, y]: PointMm) => `${x},${-y}`;

export function PlanPreview({ geometry, label }: { geometry: PlanGeometry; label: string }) {
  const points = [...geometry.plot, ...geometry.rooms.flatMap(room => room.polygon),
    ...geometry.walls.flatMap(wall => [wall.start, wall.end])];
  const x = points.map(point => point[0]);
  const y = points.map(point => -point[1]);
  const left = Math.min(...x);
  const top = Math.min(...y);
  const width = Math.max(...x) - left;
  const height = Math.max(...y) - top;
  const margin = Math.max(width, height) * 0.05;
  const walls = new Map(geometry.walls.map(wall => [wall.id, wall]));
  return (
    <svg role="img" aria-label={label} className="w-full max-h-[32rem] bg-[#FAF6EF] border border-[#212121]/20"
      viewBox={[left - margin, top - margin, width + 2 * margin, height + 2 * margin].join(" ")}>
      <polygon points={geometry.plot.map(svgPoint).join(" ")} fill="white" stroke="#475569"
        strokeWidth="1.5" vectorEffect="non-scaling-stroke" />
      {geometry.rooms.map(room => <polygon key={room.id} data-element-id={room.id} points={room.polygon.map(svgPoint).join(" ")}
        fill="#BFDBFE" fillOpacity="0.65" stroke="#1E40AF" strokeWidth="1.5" vectorEffect="non-scaling-stroke">
        <title>{room.type} ({room.id})</title>
      </polygon>)}
      {geometry.walls.map(wall => <polyline key={wall.id} data-element-id={wall.id}
        points={[wall.start, wall.end].map(svgPoint).join(" ")} stroke="#1F2937" strokeWidth={wall.thicknessMm} />)}
      {geometry.openings.map(opening => {
        const wall = walls.get(opening.wallId);
        return wall && <polyline key={opening.id} data-element-id={opening.id}
          points={[wallPoint(wall, opening.offsetMm), wallPoint(wall, opening.offsetMm + opening.widthMm)].map(svgPoint).join(" ")}
          stroke={opening.kind === "door" ? "#B45309" : "#0891B2"} strokeWidth={wall.thicknessMm} />;
      })}
    </svg>
  );
}
