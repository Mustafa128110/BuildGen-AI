import { useState, type FormEvent } from "react";
import type { PlanGeometry, PlanWall } from "@/shared/contracts/plan-geometry";
import { deleteWall, fixedAxis, moveWall, reverseWall, slideOpening, splitWall } from "./model/geometry-edits";

const input = "w-full border border-slate-400 bg-white px-2 py-1";
const button = "border border-slate-500 bg-white px-3 py-1.5 hover:bg-blue-50 disabled:opacity-50";

function MillimetreEdit({ label, action, initial, apply }: {
  label: string; action: string; initial: number; apply: (value: number) => void;
}) {
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    apply(Number(new FormData(event.currentTarget).get("millimetres")));
  }
  return (
    <form className="flex gap-2 items-end" onSubmit={submit}>
      <label className="flex-1">{label}
        <input className={input} type="number" name="millimetres" min="-1000000" max="2000000"
          defaultValue={initial} required />
      </label>
      <button className={button} type="submit">{action}</button>
    </form>
  );
}

function WallEditor({ geometry, wall, change }: {
  geometry: PlanGeometry; wall: PlanWall; change: (next: () => PlanGeometry) => void;
}) {
  const openings = geometry.openings.filter(item => item.wallId === wall.id);
  const axis = fixedAxis(wall);
  return (
    <div className="grid gap-3">
      <MillimetreEdit key={`position-${wall.start[axis]}`} label={`Wall ${axis === 0 ? "X" : "Y"} (mm)`}
        action="Move wall" initial={wall.start[axis]}
        apply={value => change(() => moveWall(geometry, wall, value))} />
      {openings.map(opening => <MillimetreEdit key={`${opening.id}-${opening.offsetMm}`}
        label={`${opening.id} offset (mm)`} action="Slide opening" initial={opening.offsetMm}
        apply={value => change(() => slideOpening(geometry, opening.id, value))} />)}
      <MillimetreEdit label="Split distance from wall start (mm)" action="Split wall" initial={500}
        apply={value => change(() => splitWall(geometry, wall, value))} />
      <div className="flex gap-2">
        <button className={button} type="button" onClick={() => change(() => reverseWall(geometry, wall))}>Reverse wall</button>
        <button className={button} type="button" onClick={() => {
          if (window.confirm(openings.length ? "Delete this wall and its openings from the draft?" : "Delete this wall from the draft?")) {
            change(() => deleteWall(geometry, wall));
          }
        }}>Delete wall</button>
      </div>
    </div>
  );
}

export function GeometryControls({ geometry, onChange }: {
  geometry: PlanGeometry; onChange: (geometry: PlanGeometry) => void;
}) {
  const [wallId, setWallId] = useState("");
  const [error, setError] = useState("");
  const wall = geometry.walls.find(item => item.id === wallId) ?? geometry.walls[0];
  function change(next: () => PlanGeometry) {
    try {
      onChange(next());
      setError("");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "The edit could not be applied.");
    }
  }
  if (!wall) return null;
  return (
    <section aria-label="Wall and opening edits" className="grid gap-3">
      <label>Wall
        <select className={input} value={wall.id} onChange={event => { setWallId(event.target.value); setError(""); }}>
          {geometry.walls.map(item => <option key={item.id} value={item.id}>{item.id}</option>)}
        </select>
      </label>
      <WallEditor key={wall.id} geometry={geometry} wall={wall} change={change} />
      {error && <p role="alert" className="text-red-800">{error}</p>}
    </section>
  );
}
