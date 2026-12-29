import { CheckCircle2, FileText, Ruler } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { useAuth } from "@/features/auth/client";
import type { Project } from "@/features/plan-revisions/contracts";
import { requirementsLink, roomLimit, relationshipLimit } from "@/shared/contracts/brief";
import { draftFromVersion, formatMetric, summarizeDraft, type Draft } from "./model/draft";
import { RelationshipsCard, RoomsCard, Field, card, control, heading, secondary } from "./requirements-fields";
import { useRequirements, useRequirementsProject } from "./use-requirements";

const primary = "flex items-center gap-1.5 px-3.5 py-1.5 bg-[#3B60C5] hover:bg-[#EC633D] text-[#FFFBF3] border border-[#212121] font-bold transition-colors shadow-[2px_2px_0px_#212121] cursor-pointer disabled:opacity-50";

function Header({ children }: { children?: React.ReactNode }) {
  return (
    <header className="bg-[#FDF8F0] border-b border-[#212121]/15 px-4 sm:px-6 py-3.5 flex flex-wrap items-center justify-between gap-3">
      <div className="flex items-center gap-3">
        <a href="/" className="flex items-center gap-2.5">
          <div className="w-7 h-7 bg-[#3B60C5] border border-[#212121] text-[#FFFBF3] flex items-center justify-center font-bold text-xs">BG</div>
          <span className="font-mono font-bold text-sm sm:text-base text-[#212121] tracking-wider uppercase">BUILDGEN</span>
        </a>
        <span className="text-[#212121]/20">|</span>
        <span className="font-serif italic text-base sm:text-lg text-[#212121]">Brief &amp; Requirements</span>
      </div>
      <div className="flex flex-wrap items-center gap-2 sm:gap-3 text-xs">
        <a href="/dashboard" className={secondary}>Projects</a>
        <a href="/studio" className={secondary}>← Back to Studio</a>
        {children}
      </div>
    </header>
  );
}

const shell = "tactile-editorial-root min-h-screen bg-[#FDF8F0] text-[#212121] font-mono flex flex-col";
const main = "flex-1 max-w-5xl w-full mx-auto p-4 sm:p-6 space-y-6";
const textLink = "text-[#3B60C5] border-b border-[#3B60C5]";

export default function RequirementsPage() {
  const [query] = useState(() => new URLSearchParams(window.location.search));
  const projectId = query.get("project");
  const initialVersionId = query.get("version");
  const { user } = useAuth();
  const { data, error, retry } = useRequirementsProject(projectId);

  if (data && "project" in data && user) {
    return <ProjectRequirements key={`${user.id}:${data.project.id}`} accountId={user.id}
      project={data.project} initialVersionId={initialVersionId} />;
  }

  return (
    <div className={shell}>
      <Header />
      <main className={main}>
        <section className={card}>
          <h1 className={heading}>Choose a project for your brief</h1>
          {error && <div role="alert" className="space-y-2">
            <p>{error}</p>
            <button type="button" className={secondary} onClick={retry}>Try again</button>
            {projectId && <a href="/requirements" className={textLink}> Choose another project</a>}
          </div>}
          {!data && !error && <p role="status">Loading projects…</p>}
          {data && "projects" in data && (data.projects.length > 0
            ? <ul className="space-y-2">{data.projects.map(item => (
              <li key={item.id}><a href={requirementsLink(item.id)} className={textLink}>{item.name}</a></li>
            ))}</ul>
            : <p>Create a project in <a href="/plans" className={textLink}>Saved plans</a> to start a brief.</p>)}
        </section>
      </main>
    </div>
  );
}

function Plot({ draft, summary, readonly, issue, update }: {
  draft: Draft; summary: ReturnType<typeof summarizeDraft>; readonly: boolean;
  issue: (path: string) => string | undefined; update: (next: Draft) => void;
}) {
  return (
    <section className={card} aria-labelledby="brief-plot">
      <div className="flex items-center gap-2">
        <Ruler aria-hidden="true" className="w-4 h-4 text-[#3B60C5]" />
        <h2 className={heading} id="brief-plot">2. Bounding Plot Dimensions (1 mm precision)</h2>
      </div>
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 text-xs">
        {([["plotWidthMm", "Plot width (mm)", summary.width], ["plotDepthMm", "Plot depth (mm)", summary.depth]] as const)
          .map(([field, label, value]) => (
            <div key={field}>
              {readonly ? <div><strong>{label}</strong><p>{draft[field]} mm</p></div>
                : <Field path={field} label={label} value={draft[field]} onChange={raw => update({ ...draft, [field]: raw })}
                  error={issue(field)} inputMode="numeric" required />}
              {value !== undefined && <span className="text-[10px] text-[#5B5B5B]">{formatMetric(value, 3)} metres</span>}
            </div>
          ))}
        <div>
          <p className="font-bold mb-1">Computed plot footprint</p>
          <p className="p-2 border border-[#212121]/20 bg-[#EAE0CE]/50 font-bold text-[#3B60C5] text-sm">
            {summary.footprint === undefined ? "—" : `${formatMetric(summary.footprint)} m²`}
          </p>
          {summary.footprint !== undefined && <span className="text-[10px] text-[#5B5B5B]">
            Approximately {(summary.footprint / 1_000_000 / 0.836127).toFixed(1)} sq. yards
          </span>}
        </div>
      </div>
    </section>
  );
}

function ProjectRequirements({ accountId, project, initialVersionId }: {
  accountId: string; project: Project; initialVersionId: string | null;
}) {
  const model = useRequirements(accountId, project, initialVersionId);
  const snapshot = model.current ?? (model.reviewed && {
    id: "", confirmedAt: "", brief: model.reviewed,
  });
  const draft = snapshot ? draftFromVersion(snapshot) : model.draft;
  const summary = snapshot ? summarizeDraft(draft) : model.summary;
  const readonly = Boolean(snapshot);
  const blocked = Boolean(model.pending || model.offer || model.removing);
  const title = useRef<HTMLHeadingElement>(null);
  const problemSummary = useRef<HTMLDivElement>(null);
  const previousMode = useRef("");
  const [selectedVersion, setSelectedVersion] = useState<string | null>(null);
  const selected = selectedVersion ?? model.current?.id ?? "";
  const mode = model.current ? "confirmed" : model.reviewed ? "review" : "edit";

  useEffect(() => {
    if (previousMode.current && previousMode.current !== mode) title.current?.focus();
    previousMode.current = mode;
  }, [mode]);

  useEffect(() => {
    if (model.issues.length) problemSummary.current?.focus();
  }, [model.issues]);

  const issue = (path: string) => model.issues.find(item => item.path === path)?.message;
  function focusFirstIssue() {
    const path = model.issues[0]?.path;
    const field = document.getElementById(`brief-${path}`) ?? document.getElementById("brief-rooms");
    const details = field?.closest("details");
    if (details) details.open = true;
    field?.focus();
  }

  return (
    <div className={shell}>
      <Header>
        {!model.current && <button type="button" className={primary} disabled={blocked}
          onClick={() => model.reviewed ? void model.confirm() : model.review()}>
          <CheckCircle2 aria-hidden="true" className="w-4 h-4" />
          {model.pending === "confirm" ? "Confirming…" : model.reviewed ? "Confirm version" : "Review brief"}
        </button>}
      </Header>
      <main className={main}>
        <section className={card} aria-labelledby="brief-title">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <FileText aria-hidden="true" className="w-4 h-4 text-[#3B60C5]" />
              <h1 className={heading} id="brief-title" tabIndex={-1} ref={title}>
                1. {model.current ? "Confirmed brief" : model.reviewed ? "Review brief" : "Architectural brief"}
              </h1>
            </div>
            <a href="/requirements" className={textLink + " text-xs"}>Change project</a>
          </div>

          <p className="text-sm"><strong>Project</strong> {project.name}</p>
          <div className="flex flex-wrap items-end gap-2 text-xs">
            <label className="min-w-0 max-w-full" htmlFor="brief-version-select">Confirmed versions
              <select id="brief-version-select" className={control} value={selected}
                disabled={Boolean(model.pending)}
                onChange={event => setSelectedVersion(event.target.value)}>
                <option value="">Select a version</option>
                {model.versions.map(version => <option key={version.id} value={version.id}>
                  {version.brief.name}{version.brief.schemaVersion === undefined ? " · Legacy brief" : ""} · {new Date(version.confirmedAt).toLocaleString()} · {version.id}
                </option>)}
              </select>
            </label>
            <button type="button" className={secondary} disabled={!selected || Boolean(model.pending)}
              onClick={() => window.location.assign(requirementsLink(project.id, selected))}>Open version</button>
            <a className={textLink} href={`/plans?project=${encodeURIComponent(project.id)}`}>Saved plans</a>
          </div>
          {model.pending === "open" && <p role="status">Opening confirmed version…</p>}
          {model.pending === "confirm" && <p role="status">Confirming version…</p>}
          {model.current && <p role="status" className="text-xs break-words">
            {model.current.brief.schemaVersion === undefined ? "Legacy brief · " : ""}
            Confirmed version <strong>{model.current.id}</strong> · <time dateTime={model.current.confirmedAt}>{new Date(model.current.confirmedAt).toLocaleString()}</time>
          </p>}
          {!model.current && model.sourceId && <p className="text-xs break-words">Revising version {model.sourceId}</p>}
          {model.offer && <div className="border border-[#212121]/20 p-2 space-y-2 text-xs">
            <p><strong>Unconfirmed draft</strong> · Resume editing to review it before confirming.</p>
            <div className="flex flex-wrap gap-2">
              <button className={secondary} type="button" disabled={Boolean(model.pending)} onClick={model.resume}>Resume draft</button>
              <button className={secondary} type="button" onClick={model.discardOffer}>Discard draft</button>
            </div>
          </div>}
          {model.error && <p className="text-xs text-red-800" role="alert">{model.error}</p>}
          {initialVersionId && !model.current && model.error && !model.reviewed && !model.sourceId &&
            <button type="button" className={secondary} onClick={model.retryOpen}>Retry opening version</button>}
          {model.storageError && <p className="text-xs text-red-800" role="status">Draft recovery storage is unavailable. Keep this tab open to preserve your edits.</p>}
          {model.issues.length > 0 && <div role="alert" className="text-xs text-red-800 space-y-1" ref={problemSummary} tabIndex={-1}>
            <p>Check {model.issues.length === 1 ? "the highlighted field" : `the ${model.issues.length} highlighted issues`}.</p>
            {readonly && <ul className="list-disc pl-4">{model.issues.map(({ path, message }) => (
              <li key={`${path}:${message}`}>{path && `${path} — `}{message}</li>
            ))}</ul>}
            <button type="button" className={textLink} onClick={readonly ? model.revealEditor : focusFirstIssue}>
              {readonly ? "Edit fields" : "Go to first issue"}
            </button>
          </div>}
          <div className="flex flex-wrap gap-2 text-xs">
            {model.reviewed && <button type="button" className={secondary} disabled={blocked} onClick={model.revealEditor}>Back to editing</button>}
            {model.current && <>
              <button type="button" className={secondary} disabled={blocked} onClick={() => model.start(model.current ?? undefined)}>Revise this brief</button>
              <button type="button" className={secondary} disabled={blocked} onClick={() => model.start()}>New brief</button>
            </>}
            {!readonly && !model.offer && <button type="button" className={secondary} disabled={blocked} onClick={model.discard}>
              {model.sourceId ? "Cancel revision" : "Discard draft"}
            </button>}
          </div>
          {readonly ? <dl className="space-y-2 text-xs">
            <div><dt className="font-bold">Brief name</dt><dd>{draft.name}</dd></div>
            <div><dt className="font-bold">Brief notes</dt><dd className="whitespace-pre-wrap break-words">{draft.text || "—"}</dd></div>
          </dl> : <fieldset disabled={blocked} className="space-y-2">
            <Field path="name" label="Brief name" value={draft.name} required error={issue("name")}
              onChange={name => model.edit({ ...draft, name })} />
            <label className="block text-xs font-bold" htmlFor="brief-text">Brief notes (optional)</label>
            <textarea id="brief-text" rows={3} className={control} value={draft.text}
              aria-invalid={Boolean(issue("text"))} aria-describedby={issue("text") ? "brief-text-error" : undefined}
              onChange={event => model.edit({ ...draft, text: event.target.value })} />
            {issue("text") && <p className="text-red-800 text-xs" id="brief-text-error">{issue("text")}</p>}
          </fieldset>}
        </section>
        <fieldset disabled={blocked} className="min-w-0">
          <Plot draft={draft} summary={summary} readonly={readonly} issue={issue} update={model.edit} />
        </fieldset>
        <RoomsCard draft={draft} summary={summary} readonly={readonly} disabled={blocked}
          canAdd={draft.rooms.length < roomLimit} issue={issue} update={model.edit} add={model.addRoom}
          remove={model.requestRemove} removing={model.removing} affected={model.affected}
          cancelRemove={model.cancelRemove} confirmRemove={model.confirmRemove} />
        <RelationshipsCard draft={draft} labels={summary.labels} readonly={readonly} disabled={blocked}
          canAdd={draft.rooms.length >= 2 && draft.relationships.length < relationshipLimit}
          issue={issue} update={model.edit} add={model.addRelationship} />
      </main>
    </div>
  );
}
