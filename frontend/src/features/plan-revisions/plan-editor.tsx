import { requirementsLink, type BriefVersion } from "@/shared/contracts/brief";
import { useEffect, useRef, useState } from "react";
import type { PlanGeometry } from "@/shared/contracts/plan-geometry";
import { PlanRequestError, planClient } from "./client";
import type { Revision, SavedPlan } from "./contracts";
import sample from "./data/two-room-plan.json";
import { GeometryControls } from "./geometry-controls";
import { emptyPlan } from "./model/geometry-edits";
import { PlanPreview } from "./plan-preview";

const action = "border border-[#212121]/60 px-3 py-1.5 bg-white hover:bg-blue-50 disabled:opacity-50";

export function PlanEditor({ plan, briefs }: { plan: SavedPlan; briefs: BriefVersion[] }) {
  const [head, setHead] = useState(plan.head);
  const [history, setHistory] = useState(plan.history);
  const [geometry, setGeometry] = useState<PlanGeometry | null>(plan.head?.geometry ?? null);
  const [briefId, setBriefId] = useState(plan.head?.briefVersionId ?? "");
  const [pending, setPending] = useState(false);
  const [conflicted, setConflicted] = useState(false);
  const [comparison, setComparison] = useState<Revision | null>(null);
  const [error, setError] = useState("");
  const allowPageExit = useRef(false);
  const brief = briefs.find(item => item.id === briefId);
  const dirty = geometry !== (head?.geometry ?? null) || (head !== null && head.briefVersionId !== briefId);

  useEffect(() => {
    if (!dirty) return;
    function preventLoss(event: BeforeUnloadEvent) {
      if (!allowPageExit.current) event.preventDefault();
    }
    window.addEventListener("beforeunload", preventLoss);
    return () => window.removeEventListener("beforeunload", preventLoss);
  }, [dirty]);

  function edit(next: PlanGeometry) {
    setGeometry(next);
    if (!conflicted) setError("");
  }

  function start(next: PlanGeometry) {
    if (!geometry || !dirty || window.confirm("Replace the geometry in your current draft?")) edit(next);
  }

  async function save() {
    if (!brief || !geometry || pending || conflicted) return;
    setPending(true);
    setError("");
    try {
      const saved = await planClient.save(plan.id, { baseRevisionId: head?.id ?? null, briefVersionId: brief.id, geometry });
      setHead(saved);
      setHistory(previous => [saved, ...previous]);
      setGeometry(saved.geometry);
    } catch (cause) {
      if (cause instanceof PlanRequestError && cause.body.code === "stale_revision") {
        setComparison(null);
        setConflicted(true);
      } else if (cause instanceof PlanRequestError) {
        setError(cause.body.issues?.map(item => `${item.path || "Draft"} — ${item.message}`).join(" ") || cause.message);
      }
    } finally {
      setPending(false);
    }
  }

  async function review(revisionId?: string) {
    setPending(true);
    setError("");
    try {
      setComparison(revisionId
        ? await planClient.revision(plan.id, revisionId)
        : (await planClient.plan(plan.id)).head);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "The revision could not be opened.");
    } finally {
      setPending(false);
    }
  }

  return (
    <div className="grid gap-5">
      <header className="grid gap-2">
        <h2 className="font-serif text-2xl">{plan.name}</h2>
        <p role="status">{head ? `Saved draft revision ${head.revisionNumber}` : "No saved revision"}{dirty && " · Unsaved changes"}</p>
        <label>Confirmed brief version
          <select className="ml-2 border border-slate-400 bg-white px-2 py-1" value={briefId}
            onChange={event => setBriefId(event.target.value)} disabled={pending}>
            <option value="">Select a brief</option>
            {briefs.map(item => <option key={item.id} value={item.id}>
              {item.brief.name}{item.brief.schemaVersion === undefined && " · Legacy brief"} ({new Date(item.confirmedAt).toLocaleString()})
            </option>)}
          </select>
        </label>
        {brief && <a className="text-blue-800 w-fit border-b border-[#3B60C5]"
          href={requirementsLink(plan.projectId, brief.id)}>Open confirmed brief</a>}
        <div className="flex flex-wrap gap-2">
          <button className={action} disabled={pending || !brief} type="button" onClick={() => {
            if (brief) start(emptyPlan(brief.brief.plotWidthMm, brief.brief.plotDepthMm));
          }}>Start with empty plot</button>
          <button className={action} disabled={pending || !brief} type="button"
            onClick={() => start(structuredClone(sample) as PlanGeometry)}>Load two-room example</button>
          <button className={action} type="button" disabled={pending || conflicted || !brief || !geometry || !dirty}
            onClick={() => void save()}>Save draft</button>
        </div>
      </header>
      {conflicted && (
        <section className="grid gap-2 border border-red-700 bg-red-50 p-4 text-red-900">
          <p role="alert">A newer revision was saved. Your edits are still here.</p>
          <div className="flex flex-wrap gap-2">
            <button className={action} type="button" disabled={pending} onClick={() => void review()}>Review latest revision</button>
            <button className={action} type="button" disabled={pending} onClick={() => {
              if (window.confirm("Discard your unsaved draft and reopen the latest revision?")) {
                allowPageExit.current = true;
                window.location.reload();
              }
            }}>Discard draft and reopen latest</button>
          </div>
          <p>Compare the two versions before discarding the draft, then reapply the edits you want on the latest revision.</p>
        </section>
      )}
      {error && <p role="alert" className="text-red-800">{error}</p>}
      <div className="grid gap-5 lg:grid-cols-2">
        {geometry && <section className="min-w-0">
          <h3 className="mb-2 font-semibold">{dirty ? "Working draft" : `Revision ${head?.revisionNumber}`}</h3>
          <PlanPreview geometry={geometry} label={dirty ? "Working draft geometry" : "Saved draft geometry"} />
          {!dirty && head && head.warnings.length > 0 && (
            <ul aria-label="Saved draft geometry warnings" className="mt-2 list-disc pl-5 text-amber-900">
              {head.warnings.map(warning => <li key={warning.message}>{warning.message}</li>)}
            </ul>
          )}
        </section>}
        {comparison && <section className="min-w-0">
          <h3 className="mb-2 font-semibold">Reviewing saved revision {comparison.revisionNumber}</h3>
          <PlanPreview geometry={comparison.geometry} label="Comparison revision geometry" />
        </section>}
      </div>
      {geometry && <fieldset disabled={pending} className="max-w-xl"><GeometryControls geometry={geometry} onChange={edit} /></fieldset>}
      {history.length > 0 && (
        <section className="grid gap-2">
          <h3 className="font-semibold">Revision history</h3>
          <ul className="flex flex-wrap gap-2">
            {history.map(item => <li key={item.id}><button className={action} type="button" disabled={pending}
              onClick={() => void review(item.id)}>View revision {item.revisionNumber}</button></li>)}
          </ul>
        </section>
      )}
    </div>
  );
}
