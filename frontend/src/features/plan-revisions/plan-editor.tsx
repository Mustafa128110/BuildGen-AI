import { requirementsLink, type BriefVersion } from "@/shared/contracts/brief";
import { useEffect, useMemo, useRef, useState } from "react";
import type { PlanGeometry } from "@/shared/contracts/plan-geometry";
import { useDirtyPageWarning } from "@/shared/hooks/use-dirty-page-warning";
import { PlanRequestError, planClient } from "./client";
import type { Revision, SavedPlan, UnreadableBriefVersion } from "./contracts";
import sample from "./data/two-room-plan.json";
import { GeometryControls } from "./geometry-controls";
import { emptyPlan } from "./model/geometry-edits";
import { PlanPreview } from "./plan-preview";
import { CandidateReview, CandidateSource, ZoneControls } from "./generation/candidate-review";
import { readCandidate } from "./generation/client";
import type { Candidate } from "./generation/contracts";
import { useGeneration } from "./generation/use-generation";
import { isWorkingGeometry } from "./generation/geometry";
import { useValidation } from "./validation";
import type { PreviewSnapshot } from "./validation-request";
import { ValidationFindings } from "./validation-findings";

const action = "border border-[#212121]/60 px-3 py-1.5 bg-white hover:bg-blue-50 disabled:opacity-50";

function SavedSource({ candidateId, projectId, planId }: { candidateId: string; projectId: string; planId: string }) {
  const [source, setSource] = useState<Candidate | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    void readCandidate(projectId, planId, candidateId).then(candidate => {
      if (active) setSource(candidate);
    }).catch(cause => {
      if (active) setError(cause instanceof Error ? cause.message : "Could not reopen layout provenance.");
    });
    return () => { active = false; };
  }, [candidateId, projectId, planId]);
  return source ? <CandidateSource source={source} details /> :
    error ? <p role="alert">{error}</p> : <p role="status">Loading layout provenance…</p>;
}

export function PlanEditor({ plan, briefs, unreadableBriefs, ownerId }: {
  plan: SavedPlan; briefs: BriefVersion[]; unreadableBriefs: UnreadableBriefVersion[]; ownerId?: string;
}) {
  const flow = useGeneration(ownerId, plan.id, plan.projectId);
  const { adopted, review: candidate } = flow;
  const [head, setHead] = useState(plan.head);
  const [history, setHistory] = useState(plan.history);
  const [manual, setManual] = useState<PlanGeometry | null>(plan.head?.geometry ?? null);
  const [briefId, setBriefId] = useState(plan.head?.briefVersionId ?? "");
  const [pending, setPending] = useState(false);
  const [saveConflict, setSaveConflict] = useState(false);
  const [comparison, setComparison] = useState<Revision | null>(null);
  const [latest, setLatest] = useState<SavedPlan | null>(null);
  const [candidateComparison, setCandidateComparison] = useState<{ candidateId: string; revisionId: string } | null>(null);
  const [error, setError] = useState("");
  const comparisonHeading = useRef<HTMLHeadingElement>(null);
  const brief = briefs.find(item => item.id === briefId);
  const unreadable = unreadableBriefs.find(item => item.id === briefId);
  const geometry = adopted?.geometry ?? manual;
  const headId = head?.id ?? null;
  const saveBase = adopted ? adopted.baseRevisionId : headId;
  const conflicted = saveConflict || Boolean(adopted && (saveBase !== headId
    || (adopted.restoredHeadId !== undefined && saveBase !== adopted.restoredHeadId)));
  const dirty = Boolean(adopted) || geometry !== (head?.geometry ?? null) || (head !== null && head.briefVersionId !== briefId);
  const busy = pending || flow.restoring;
  const base = candidate?.source.baseRevisionId ?? null;
  const visibleHead = latest ? latest.head?.id ?? null : headId;
  const stale = Boolean(candidate && (base !== visibleHead || base !== candidate.source.currentRevisionId));
  const reviewed = latest?.head && comparison?.id === latest.head.id ? latest.head : null;
  const reviewedForCandidate = reviewed && candidateComparison?.candidateId === candidate?.source.candidateId
    && candidateComparison?.revisionId === reviewed.id ? reviewed : null;

  const effectiveBrief = adopted?.source.briefVersionId ?? briefId;
  const sourceId = adopted?.source.candidateId ?? null;
  const reviewSnapshot = useMemo<PreviewSnapshot | null>(() => candidate ? {
    geometry: candidate.geometry,
    kind: candidate.geometry === candidate.source.geometry ? "candidate" : "draft",
    briefVersionId: candidate.source.briefVersionId,
    candidateId: candidate.source.candidateId,
    baseRevisionId: candidate.source.baseRevisionId,
  } : null, [candidate]);
  const workingSnapshot = useMemo<PreviewSnapshot | null>(() => geometry ? {
    geometry, kind: dirty ? "draft" : "revision", briefVersionId: effectiveBrief,
    baseRevisionId: saveBase, revisionId: head?.id,
    candidateId: dirty ? sourceId : head?.candidateId,
  } : null, [geometry, effectiveBrief, dirty, saveBase, sourceId, head]);
  const comparisonSnapshot = useMemo<PreviewSnapshot | null>(() => comparison ? {
    kind: "revision", geometry: comparison.geometry, revisionId: comparison.id,
    briefVersionId: comparison.briefVersionId, candidateId: comparison.candidateId,
  } : null, [comparison]);
  const candidateValidation = useValidation(ownerId, plan.projectId, plan.id, reviewSnapshot);
  const workingValidation = useValidation(ownerId, plan.projectId, plan.id, workingSnapshot);
  const comparisonValidation = useValidation(ownerId, plan.projectId, plan.id, comparisonSnapshot);
  const candidateUsable = useMemo(() => Boolean(candidate && isWorkingGeometry(candidate.geometry)), [candidate]);
  const currentReport = candidateUsable && candidateValidation.state.status === "ready"
    ? candidateValidation.state.report : null;
  const acknowledged = currentReport !== null && currentReport === flow.acknowledgedReport;

  useEffect(() => {
    if (candidateComparison) comparisonHeading.current?.focus();
  }, [candidateComparison]);

  const allowPageExit = useDirtyPageWarning(dirty);

  function edit(next: PlanGeometry) {
    if (adopted) flow.updateAdopted(next);
    else setManual(next);
    if (!conflicted) setError("");
  }

  function start(next: PlanGeometry) {
    if (dirty && geometry && !window.confirm("Replace the geometry in your current draft?")) return;
    if (adopted) flow.clearAdopted();
    setManual(next);
  }

  async function save() {
    const exactBrief = adopted?.source.briefVersionId ?? brief?.id;
    if (!exactBrief || !geometry || busy || conflicted) return;
    setPending(true);
    setError("");
    try {
      const saved = await planClient.save(plan.id, {
        baseRevisionId: saveBase, briefVersionId: exactBrief, geometry,
        ...(adopted ? { candidateId: adopted.source.candidateId } : {}),
      });
      setHead(saved);
      setHistory(previous => [saved, ...previous]);
      setManual(saved.geometry);
      setBriefId(saved.briefVersionId);
      setLatest(null);
      flow.clearAdopted();
    } catch (cause) {
      if (cause instanceof PlanRequestError && cause.body.code === "stale_revision") {
        setComparison(null);
        setLatest(null);
        setSaveConflict(true);
      } else if (cause instanceof PlanRequestError) {
        setError(cause.body.issues?.map(item => `${item.path || "Draft"} — ${item.message}`).join(" ") || cause.message);
      }
    } finally {
      setPending(false);
    }
  }

  async function review(revisionId?: string, candidateId?: string) {
    setPending(true);
    setComparison(null);
    if (!revisionId) flow.setAcknowledgedReport(null);
    setError("");
    try {
      if (revisionId) setComparison(await planClient.revision(plan.id, revisionId));
      else {
        const current = await planClient.plan(plan.id);
        setLatest(current);
        setComparison(current.head);
        setCandidateComparison(candidateId && current.head ? { candidateId, revisionId: current.head.id } : null);
      }
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "The revision could not be opened.");
    } finally {
      setPending(false);
    }
  }

  async function adopt() {
    if (!candidate || !currentReport || !acknowledged || busy || flow.pending) return;
    setPending(true);
    setError("");
    try {
      const current = await planClient.plan(plan.id);
      const id = current.head?.id ?? null;
      if (id !== base && id !== reviewedForCandidate?.id) {
        flow.setAcknowledgedReport(null);
        setLatest(current);
        setComparison(current.head);
        setCandidateComparison(current.head ? { candidateId: candidate.source.candidateId, revisionId: current.head.id } : null);
        return;
      }
      if (dirty && !window.confirm("Replace your unsaved draft with the reviewed layout?")) return;
      setHead(current.head);
      setHistory(current.history);
      setLatest(null);
      setComparison(null);
      setSaveConflict(false);
      setBriefId(candidate.source.briefVersionId);
      flow.adopt(id, currentReport);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not verify the latest revision. Try again.");
    } finally {
      setPending(false);
    }
  }

  function applyAgainstReviewedHead() {
    if (!adopted || !latest || !reviewed || !window.confirm(
      `Use your edited layout as the draft for revision ${reviewed.revisionNumber}?`,
    )) return;
    flow.updateAdopted(adopted.geometry, { id: reviewed.id });
    setHead(reviewed);
    setHistory(latest.history);
    setSaveConflict(false);
  }

  return (
    <div className="grid min-w-0 gap-5">
      <header className="grid gap-2">
        <h2 className="font-serif text-2xl">{plan.name}</h2>
        {head && <a className="text-blue-800 w-fit border-b border-[#3B60C5]"
          href={`/studio?plan=${encodeURIComponent(plan.id)}`}>Open in Studio</a>}
        <p role="status">{head ? `Saved draft revision ${head.revisionNumber}` : "No saved revision"}{dirty && " · Unsaved changes"}</p>
        <label>Confirmed brief version
          <select className="ml-2 max-w-full border border-slate-400 bg-white px-2 py-1" value={briefId}
            onChange={event => setBriefId(event.target.value)} disabled={busy || flow.pending}>
            <option value="">Select a brief</option>
            {briefs.map(item => <option key={item.id} value={item.id}>
              {item.brief.name}{item.brief.schemaVersion === undefined && " · Legacy brief"} ({new Date(item.confirmedAt).toLocaleString()})
            </option>)}
            {unreadableBriefs.map(item => <option key={item.id} value={item.id}>{item.name} · {item.reason}</option>)}
          </select>
        </label>
        {brief && <a className="text-blue-800 w-fit border-b border-[#3B60C5]"
          href={requirementsLink(plan.projectId, brief.id)}>Open confirmed brief</a>}
        {brief && <p className="break-all">Selected brief version {brief.id}</p>}
        {brief && brief.brief.schemaVersion === undefined && <p>Legacy brief. Open it and confirm a structured copy in Requirements.</p>}
        {unreadable && <p>{unreadable.reason}. <a className="text-blue-800 underline"
          href={requirementsLink(plan.projectId)}>Open Requirements</a> to confirm a supported version.</p>}
        {flow.storageNotice && <p role="status">Layout recovery is unavailable in this tab. Unsaved layout work may be lost on reload.</p>}
        <p role="status">{flow.restoring ? "Checking for layout recovery…" : flow.status}</p>
        {flow.error && <p role="alert" className="text-red-800">{flow.error}</p>}
        {flow.retryRecovery && <button className={`${action} w-fit`} type="button"
          onClick={() => window.location.reload()}>Retry layout recovery</button>}
        {flow.staleRequest && <button className={`${action} w-fit`} type="button" disabled={busy}
          onClick={() => void review()}>Review latest head for generation</button>}
        <div className="flex flex-wrap gap-2">
          <button className={`${action} plan-primary`} type="button" disabled={busy || flow.pending || !ownerId || brief?.brief.schemaVersion !== 1}
            onClick={() => brief && void flow.generate(brief.id, visibleHead)}>
            {reviewed && visibleHead !== headId ? `Generate for reviewed revision ${reviewed.revisionNumber}` : "Generate floor plan"}
          </button>
          {flow.attempt && (!candidate || flow.error) && !flow.pending && <button type="button" className={action} disabled={busy}
            onClick={() => flow.attempt && void flow.generate(flow.attempt.briefVersionId, visibleHead, true)}>Retry layout request</button>}
          <button className={action} disabled={busy || !brief} type="button" onClick={() => {
            if (brief) start(emptyPlan(brief.brief.plotWidthMm, brief.brief.plotDepthMm));
          }}>Start with empty plot</button>
          <button className={action} disabled={busy || !brief} type="button"
            onClick={() => start(structuredClone(sample) as PlanGeometry)}>Load two-room example</button>
          <button className={action} type="button" disabled={busy || conflicted || (!brief && !adopted) || !geometry || !dirty}
            onClick={() => void save()}>Save draft</button>
        </div>
      </header>
      {conflicted && (
        <section className="grid gap-2 border border-red-700 bg-red-50 p-4 text-red-900">
          <p role="alert">A newer revision was saved. Your edits are still here.</p>
          <div className="flex flex-wrap gap-2">
            <button className={action} type="button" disabled={busy} onClick={() => void review()}>Review latest revision</button>
            <button className={action} type="button" disabled={busy} onClick={() => {
              if (window.confirm("Discard your unsaved draft and reopen the latest revision?")) {
                flow.clearAdopted();
                allowPageExit.current = true;
                window.location.reload();
              }
            }}>Discard draft and reopen latest</button>
          </div>
          {adopted && reviewed
            ? <button className={`${action} w-fit`} type="button" disabled={busy} onClick={applyAgainstReviewedHead}>
              Use this layout as the draft for revision {reviewed.revisionNumber}
            </button>
            : <p>Compare the two versions before discarding the draft, then reapply the edits you want on the latest revision.</p>}
        </section>
      )}
      {error && <p role="alert" className="text-red-800">{error}</p>}
      <div className="plan-previews grid gap-5">
        {geometry && <section className="grid min-w-0 content-start gap-2">
          <h3 className="font-semibold">{dirty ? "Working draft" : `Revision ${head?.revisionNumber}`}</h3>
          {adopted && <CandidateSource source={adopted.source} />}
          {!adopted && head?.candidateId && <SavedSource key={head.candidateId} candidateId={head.candidateId}
            planId={plan.id} projectId={plan.projectId} />}
          <PlanPreview geometry={geometry} label={dirty ? "Working draft geometry" : "Saved draft geometry"} />
          <ValidationFindings validation={workingValidation} briefVersionId={effectiveBrief}
            label={dirty ? "Working draft" : `Saved revision ${head?.revisionNumber}`} />
        </section>}
        {candidate && <CandidateReview review={candidate} edit={flow.editReview} pending={busy || flow.pending}
          acknowledged={acknowledged} acknowledge={checked => flow.setAcknowledgedReport(checked ? currentReport : null)}
          canAcknowledge={currentReport !== null} stale={stale} validation={candidateValidation}
          reviewedRevision={reviewedForCandidate?.revisionNumber} compare={() => void review(undefined, candidate.source.candidateId)}
          adopt={() => void adopt()}
          reject={flow.reject} retry={() => void flow.generate(candidate.source.briefVersionId, visibleHead, true)} />}
        {comparison && <section className="min-w-0">
          <h3 className="mb-2 font-semibold" tabIndex={-1} ref={comparisonHeading}>Reviewing saved revision {comparison.revisionNumber}</h3>
          <PlanPreview geometry={comparison.geometry} label="Comparison revision geometry" />
          <ValidationFindings validation={comparisonValidation} briefVersionId={comparison.briefVersionId}
            label={`Compared revision ${comparison.revisionNumber} (${comparison.id})`} />
        </section>}
      </div>
      {geometry && <fieldset disabled={busy} className="grid max-w-xl gap-3">
        {adopted && <ZoneControls geometry={geometry} onChange={edit} />}
        <GeometryControls geometry={geometry} onChange={edit} />
      </fieldset>}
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
