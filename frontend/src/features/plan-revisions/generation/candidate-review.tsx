import { useEffect, useRef, useState, type FormEvent } from "react";
import { relationshipKinds, requirementsLink } from "@/shared/contracts/brief";
import { roomBounds, type PlanGeometry } from "@/shared/contracts/plan-geometry";
import { GeometryControls } from "../geometry-controls";
import { PlanPreview } from "../plan-preview";
import { sourceLabel } from "./client";
import type { Candidate, ReviewCopy } from "./contracts";
import { movedZone } from "./geometry";
import { ValidationFindings } from "../validation-findings";
import type { useValidation } from "../validation";

const button = "border border-slate-500 bg-white px-3 py-1.5 hover:bg-blue-50 disabled:opacity-50";
const input = "w-full border border-slate-400 bg-white px-2 py-1";

export function CandidateSource({ source, details = false }: { source: Candidate; details?: boolean }) {
  return (
    <div className="grid gap-1 break-words">
      <p className="font-semibold">{sourceLabel(source)}</p>
      <p>Brief {source.briefName} · Confirmed {new Date(source.briefConfirmedAt).toLocaleString()}</p>
      <a className="w-fit break-all text-blue-800 underline" href={requirementsLink(source.projectId, source.briefVersionId)}>
        Brief version {source.briefVersionId}
      </a>
      {details && <p className="break-all">Original base {source.baseRevisionId ?? "No saved revision"}</p>}
      {details && <p className="break-all">Source candidate {source.candidateId}</p>}
      {source.method === "retrieved" && <p>Catalogue {source.provenance.catalogueRelease} · {source.provenance.entryId}</p>}
      {source.method === "fixture" && details && <p>Fixture {source.provenance.fixtureId} · Release {source.provenance.fixtureRelease}</p>}
      {source.method === "prompted" && details && <p className="break-all">
        {source.provenance.model} · {source.provenance.modelRevision} · Prompt {source.provenance.promptVersion}
      </p>}
      {source.method === "resplan" && details && <p>{source.provenance.model} · {source.provenance.servingRelease}</p>}
    </div>
  );
}

export function ZoneControls({ geometry, onChange }: { geometry: PlanGeometry; onChange: (next: PlanGeometry) => void }) {
  const [id, setId] = useState("");
  const [error, setError] = useState("");
  const room = geometry.rooms.find(item => item.id === id) ?? geometry.rooms[0];
  if (!room) return null;
  const { left: x, bottom: y } = roomBounds(room);
  const step = "polygon" in room ? "1" : "any";
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!room) return;
    const data = new FormData(event.currentTarget);
    try {
      onChange(movedZone(geometry, room, Number(data.get("x")), Number(data.get("y"))));
      setError("");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "The room could not be moved.");
    }
  }
  return (
    <section aria-label="Room zone position" className="grid gap-2">
      <label>Room zone
        <select className={input} value={room.id} onChange={event => { setId(event.target.value); setError(""); }}>
          {geometry.rooms.map(item => <option key={item.id} value={item.id}>{item.id} ({item.type})</option>)}
        </select>
      </label>
      <form key={`${room.id}:${x}:${y}`} className="flex flex-wrap items-end gap-2" onSubmit={submit}>
        <label className="min-w-24 flex-1">Room X (mm)
          <input className={input} type="number" name="x" min="-1000000" max="1000000" step={step} defaultValue={x} required />
        </label>
        <label className="min-w-24 flex-1">Room Y (mm)
          <input className={input} type="number" name="y" min="-1000000" max="1000000" step={step} defaultValue={y} required />
        </label>
        <button type="submit" className={button}>Move room zone</button>
      </form>
      {error && <p role="alert" className="text-red-800">{error}</p>}
    </section>
  );
}

function CatalogueEligibility({ source }: { source: Candidate }) {
  const eligibility = source.provenance.eligibility;
  return (
    <div className="grid gap-2">
      {eligibility && (
        <details>
          <summary>Catalogue eligibility for the immutable source</summary>
          <p>Exact plot and room mix. All specified bounds and mandatory relationships matched.
            Preferred matches {eligibility.preferredMatches}.</p>
          <p>{source.provenance.authorship} · {source.provenance.rights}</p>
          <ul className="list-disc pl-5">
            {eligibility.relationships.map(rule => <li key={`${rule.roomA}:${rule.roomB}`}>
              {relationshipKinds[rule.kind]} · {rule.roomA} and {rule.roomB} · {rule.elementIds.join(", ") || "Unmatched"}
            </li>)}
          </ul>
        </details>
      )}
    </div>
  );
}

export function CandidateReview({ review, edit, pending, acknowledged, acknowledge, stale, reviewedRevision,
  reject, retry, adopt, compare, validation, canAcknowledge }: {
  validation: ReturnType<typeof useValidation>; canAcknowledge: boolean;
  review: ReviewCopy; edit: (geometry: PlanGeometry) => void; pending: boolean; acknowledged: boolean;
  acknowledge: (checked: boolean) => void; stale: boolean; reviewedRevision?: number;
  reject: () => void; retry: () => void; adopt: () => void; compare: () => void;
}) {
  const heading = useRef<HTMLHeadingElement>(null);
  const candidateId = review.source.candidateId;
  useEffect(() => { heading.current?.focus(); }, [candidateId]);
  return (
    <section aria-label="Candidate review" className="grid min-w-0 content-start gap-3 border border-[#212121]/20 bg-white/60 p-4">
      <h3 tabIndex={-1} ref={heading} className="font-serif text-2xl">Review candidate</h3>
      <CandidateSource source={review.source} details />
      <PlanPreview geometry={review.geometry} label="Candidate geometry" />
      <ValidationFindings validation={validation} briefVersionId={review.source.briefVersionId}
        label={review.geometry === review.source.geometry ? "Candidate source" : "Edited candidate"} />
      <CatalogueEligibility source={review.source} />
      <fieldset disabled={pending} className="grid min-w-0 gap-3">
        <ZoneControls geometry={review.geometry} onChange={edit} />
        <GeometryControls geometry={review.geometry} onChange={edit} />
        <label className="flex items-start gap-2">
          <input type="checkbox" className="mt-1" checked={acknowledged} disabled={!canAcknowledge}
            onChange={event => acknowledge(event.target.checked)} />
          I acknowledge the current validation findings for this concept draft.
        </label>
        {stale && <p role="status">The saved head advanced. Compare the latest revision before adopting this layout.</p>}
        <div className="flex flex-wrap gap-2">
          {stale && reviewedRevision === undefined
            ? <button type="button" className={button} onClick={compare}>Compare latest head</button>
            : <button type="button" className={button} disabled={!canAcknowledge || !acknowledged} onClick={adopt}>
              {stale ? `Use this layout as the draft for revision ${reviewedRevision}` : "Adopt as draft"}
            </button>}
          <button type="button" className={button} onClick={retry}>Retry layout</button>
          <button type="button" className={button} onClick={reject}>Reject</button>
        </div>
      </fieldset>
    </section>
  );
}
