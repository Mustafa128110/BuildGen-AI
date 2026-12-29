import { useEffect, useRef, useState } from "react";
import { planClient, PlanRequestError } from "@/features/plan-revisions/client";
import type { Project, ProjectSummary } from "@/features/plan-revisions/contracts";
import {
  relationshipLimit, requirementsLink, roomLimit, type BriefVersion, type StructuredBrief,
} from "@/shared/contracts/brief";
import {
  blankDraft, draftFromVersion, newRelationship, newRoom, removeRoom, reviewDraft, summarizeDraft,
  type Draft, type FieldIssue,
} from "./model/draft";
import { readRecovery, writeRecovery, type DraftRecovery, type RecoveryScope } from "./model/recovery";

const message = (cause: unknown) => cause instanceof Error ? cause.message : "The request failed. Try again.";

export function useRequirementsProject(projectId: string | null) {
  const [data, setData] = useState<{ project: Project } | { projects: ProjectSummary[] } | null>(null);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let active = true;
    const request = projectId
      ? planClient.project(projectId).then(project => ({ project }))
      : planClient.listProjects().then(projects => ({ projects }));
    void request.then(value => { if (active) setData(value); })
      .catch(cause => { if (active) setError(message(cause)); });
    return () => { active = false; };
  }, [projectId, attempt]);

  return { data, error, retry() { setError(""); setAttempt(value => value + 1); } };
}

export function useRequirements(accountId: string, project: Project, initialVersionId: string | null) {
  const scope: RecoveryScope = { accountId, projectId: project.id };
  const [versions, setVersions] = useState(project.briefVersions);
  const [current, setCurrent] = useState<BriefVersion | null>(null);
  const [working, setWorking] = useState<DraftRecovery>({ draft: blankDraft(), sourceId: null, operation: null });
  const [offer, setOffer] = useState(() => {
    const recovered = readRecovery(scope);
    return recovered && (!recovered.sourceId || project.briefVersions.some(version => version.id === recovered.sourceId))
      ? recovered : null;
  });
  const [reviewed, setReviewed] = useState<StructuredBrief | null>(null);
  const [issues, setIssues] = useState<FieldIssue[]>([]);
  const [error, setError] = useState("");
  const [storageError, setStorageError] = useState(false);
  const [pending, setPending] = useState(initialVersionId ? "open" : "");
  const [removing, setRemoving] = useState<string | null>(null);
  const [reopenAttempt, setReopenAttempt] = useState(0);
  const confirming = useRef(false);

  useEffect(() => {
    if (!initialVersionId) return;
    let active = true;
    void planClient.briefVersion(project.id, initialVersionId).then(version => {
      if (active) setCurrent(version);
    }).catch(cause => { if (active) setError(message(cause)); })
      .finally(() => { if (active) setPending(""); });
    return () => { active = false; };
  }, [project.id, initialVersionId, reopenAttempt]);

  function persist(next: DraftRecovery | null) {
    setStorageError(!writeRecovery(scope, next));
  }

  function edit(next: Draft) {
    const updated = { ...working, draft: next };
    setWorking(updated);
    persist(updated);
    setIssues([]);
    setError("");
  }

  function review() {
    const result = reviewDraft(working.draft);
    setIssues(result.issues);
    setReviewed(result.brief);
    setError("");
    return Boolean(result.brief);
  }

  async function confirm() {
    if (!reviewed || confirming.current) return false;
    confirming.current = true;
    setPending("confirm");
    setError("");
    setIssues([]);
    const fingerprint = JSON.stringify(reviewed);
    const operation = working.operation?.fingerprint === fingerprint
      ? working.operation : { id: crypto.randomUUID(), fingerprint };
    const next = { ...working, operation };
    setWorking(next);
    persist(next);
    try {
      const version = await planClient.confirmBrief(project.id, { ...reviewed, confirmationId: operation.id });
      setVersions(previous => [version, ...previous.filter(item => item.id !== version.id)]);
      setCurrent(version);
      window.history.replaceState(null, "", requirementsLink(project.id, version.id));
      setReviewed(null);
      setWorking({ draft: blankDraft(), sourceId: null, operation: null });
      persist(null);
      return true;
    } catch (cause) {
      if (cause instanceof PlanRequestError && cause.body.code === "confirmation_conflict") {
        const reset = { ...working, operation: null };
        setWorking(reset);
        persist(reset);
        setReviewed(null);
      }
      if (cause instanceof PlanRequestError) setIssues(cause.body.issues ?? []);
      setError(message(cause));
      return false;
    } finally {
      setPending("");
      confirming.current = false;
    }
  }

  function start(version?: BriefVersion) {
    const next = { draft: version ? draftFromVersion(version) : blankDraft(),
      sourceId: version?.id ?? null, operation: null };
    setCurrent(null);
    setWorking(next);
    setReviewed(null);
    setError("");
    setIssues([]);
    window.history.replaceState(null, "", requirementsLink(project.id, version?.id));
    persist(version ? next : null);
  }

  function resume() {
    if (!offer) return;
    setWorking(offer);
    setCurrent(null);
    setReviewed(null);
    setIssues([]);
    setError("");
    setOffer(null);
  }

  function discardOffer() {
    persist(null);
    setOffer(null);
  }

  function discard() {
    const source = versions.find(item => item.id === working.sourceId);
    start();
    if (source) {
      setCurrent(source);
      window.history.replaceState(null, "", requirementsLink(project.id, source.id));
    }
  }

  const affected = working.draft.relationships.filter(rule => rule.roomA === removing || rule.roomB === removing);
  const summary = summarizeDraft(working.draft);

  return {
    versions, current, reviewed, draft: working.draft, sourceId: working.sourceId, offer, issues, error, pending,
    storageError, removing, affected, summary, edit, revealEditor() { setReviewed(null); setIssues([]); setError(""); },
    review, confirm, start, resume, discard, discardOffer,
    retryOpen() { setError(""); setPending("open"); setReopenAttempt(value => value + 1); },
    addRoom() {
      if (working.draft.rooms.length < roomLimit) edit({ ...working.draft, rooms: [...working.draft.rooms, newRoom()] });
    },
    requestRemove(id: string) {
      if (working.draft.relationships.some(rule => rule.roomA === id || rule.roomB === id)) setRemoving(id);
      else edit(removeRoom(working.draft, id));
    },
    confirmRemove() {
      if (removing) edit(removeRoom(working.draft, removing));
      setRemoving(null);
    },
    cancelRemove() { setRemoving(null); },
    addRelationship() {
      if (working.draft.relationships.length < relationshipLimit) {
        edit({ ...working.draft, relationships: [...working.draft.relationships, newRelationship()] });
      }
    },
  };
}

export type RequirementsController = ReturnType<typeof useRequirements>;
