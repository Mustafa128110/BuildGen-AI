import type { RoomMeasurements } from "./model/room-measurements";

const metric = new Intl.NumberFormat("en", {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
  useGrouping: false,
});

export function formatRoomMeasurements(measurements: RoomMeasurements) {
  if (measurements.kind === "unsupported") {
    return { width: "Unavailable", depth: "Unavailable", area: "Unavailable" };
  }

  const area = `${metric.format(measurements.areaMm2 / 1_000_000)} m²`;
  if (measurements.kind === "polygon") {
    return { width: "Rectangular rooms only", depth: "Rectangular rooms only", area };
  }

  const suffix = measurements.kind === "footprint" ? " m (bounding)" : " m";
  return {
    width: metric.format(measurements.widthMm / 1_000) + suffix,
    depth: metric.format(measurements.depthMm / 1_000) + suffix,
    area,
  };
}
