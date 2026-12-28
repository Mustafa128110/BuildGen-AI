import { useEffect, useMemo, useRef, useState } from "react";
import { PlanRequestError, planClient } from "@/features/plan-revisions/client";
import type { Revision, SavedPlan } from "@/features/plan-revisions/contracts";
import { useValidation, type PreviewSnapshot } from "@/features/plan-revisions/studio-api";
import { isWorkingGeometry } from "@/shared/contracts/geometry-guard";
import type { PlanGeometry } from "@/shared/contracts/plan-geometry";
import { useDirtyPageWarning } from "@/shared/hooks/use-dirty-page-warning";
import type { StudioPlanSnapshot } from "./contracts";

type LoadResult =
  | { status: "ready"; plan: SavedPlan; projectName: string }
  | { status: "unavailable" | "error"; message: string };

interface Frame {
  geometry: PlanGeometry;
  token: string;
}

interface History {
  past: Frame[];
  current: Frame;
  future: Frame[];
}

function frame(geometry: PlanGeometry): Frame {
  return { geometry, token: crypto.randomUUID() };
}

function baseline(geometry: PlanGeometry): History {
  return { past: [], current: frame(geometry), future: [] };
}

function requestMessage(error: unknown, fallback: string) {
  if (error instanceof PlanRequestError && error.body.issues?.length) {
    return error.body.issues.map(issue => `${issue.path || "Draft"} — ${issue.message}`).join(" ");
  }
  return error instanceof Error ? error.message : fallback;
}

function checkedRevision(revision: Revision) {
  if (!isWorkingGeometry(revision.geometry)) throw new Error("The revision geometry is unreadable. Try again.");
  return revision;
}

export function useSavedStudio(planId: string | null, ownerId: string | undefined) {
  const [attempt, setAttempt] = useState(0);
  const [load, setLoad] = useState<LoadResult>();
  const [head, setHead] = useState<Revision>();
  const [history, setHistory] = useState<History>();
  const [selection, select] = useState<string>();
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const [gestureActive, setGestureActive] = useState(false);
  const saveLock = useRef(false);
  const [readingLatest, setReadingLatest] = useState(false);
  const [conflict, setConflict] = useState(false);
  const [comparison, setComparison] = useState<Revision>();
  const [error, setError] = useState("");
  const [feedback, setFeedback] = useState("");
  const geometry = history?.current.geometry;
  const dirty = Boolean(head && geometry && geometry !== head.geometry
    && JSON.stringify(geometry) !== JSON.stringify(head.geometry));
  const allowPageExit = useDirtyPageWarning(dirty);
  const projectId = load?.status === "ready" ? load.plan.projectId : "";

  useEffect(() => {
    if (planId === null || !ownerId) return;
    let active = true;
    async function open(id: string) {
      try {
        const plan = await planClient.plan(id);
        const project = await planClient.project(plan.projectId);
        if (!active) return;
        const revision = plan.head ? checkedRevision(plan.head) : undefined;
        setHead(revision);
        setHistory(revision && baseline(revision.geometry));
        setLoad({ status: "ready", plan, projectName: project.name });
      } catch (cause) {
        if (!active) return;
        setLoad(cause instanceof PlanRequestError && [400, 403, 404, 422].includes(cause.status)
          ? { status: "unavailable", message: "This saved plan is unavailable." }
          : { status: "error", message: requestMessage(cause, "Could not open the saved plan.") });
      }
    }
    void open(planId);
    return () => { active = false; };
  }, [planId, ownerId, attempt]);

  const token = history?.current.token;
  const snapshot = useMemo<StudioPlanSnapshot | null>(() => {
    if (!head || !geometry || !planId || !token) return null;
    const identity = { geometry, projectId, planId, briefVersionId: head.briefVersionId,
      candidateId: head.candidateId ?? null };
    return dirty ? { ...identity, kind: "draft", baseRevisionId: head.id, draftToken: token }
      : { ...identity, kind: "revision", revisionId: head.id };
  }, [head, geometry, planId, projectId, dirty, token]);
  const selectedRoom = snapshot?.geometry.rooms.find(room => room.id === selection);
  const comparisonSnapshot = useMemo<PreviewSnapshot | null>(() => comparison ? {
    kind: "revision", geometry: comparison.geometry, revisionId: comparison.id,
    briefVersionId: comparison.briefVersionId, candidateId: comparison.candidateId,
  } : null, [comparison]);
  const validation = useValidation(ownerId, projectId, planId ?? "", snapshot);
  const comparisonValidation = useValidation(ownerId, projectId, planId ?? "", comparisonSnapshot);

  function commit(original: PlanGeometry, next: PlanGeometry) {
    if (saveLock.current || next === original) return;
    const current = frame(next);
    setHistory(previous => previous && previous.current.geometry === original ? {
      past: [...previous.past, previous.current], current, future: [],
    } : previous);
    setSaved(false);
    setError("");
  }

  function undo() {
    if (saveLock.current || gestureActive) return;
    setHistory(previous => {
      const current = previous?.past.at(-1);
      return previous && current ? { past: previous.past.slice(0, -1), current,
        future: [previous.current, ...previous.future] } : previous;
    });
    setFeedback("");
  }

  function redo() {
    if (saveLock.current || gestureActive) return;
    setHistory(previous => {
      const current = previous?.future[0];
      return previous && current ? { past: [...previous.past, previous.current], current,
        future: previous.future.slice(1) } : previous;
    });
    setFeedback("");
  }

  async function save() {
    if (!head || snapshot?.kind !== "draft" || saveLock.current || gestureActive || conflict || validation.structuralBlocked) return;
    saveLock.current = true;
    setSaving(true);
    setError("");
    try {
      const revision = checkedRevision(await planClient.save(snapshot.planId, {
        geometry: snapshot.geometry, baseRevisionId: snapshot.baseRevisionId, briefVersionId: snapshot.briefVersionId,
        ...(snapshot.candidateId ? { candidateId: snapshot.candidateId } : {}),
      }));
      setHead(revision);
      setHistory(baseline(revision.geometry));
      setSaved(true);
    } catch (cause) {
      if (cause instanceof PlanRequestError && cause.body.code === "stale_revision") setConflict(true);
      else setError(requestMessage(cause, "The draft could not be saved. Try again."));
    } finally {
      saveLock.current = false;
      setSaving(false);
    }
  }

  async function review() {
    if (!planId || readingLatest) return;
    setReadingLatest(true);
    setComparison(undefined);
    setError("");
    try {
      const latest = await planClient.plan(planId);
      if (!latest.head) throw new Error("The plan has no saved revision to compare.");
      setComparison(checkedRevision(latest.head));
    } catch (cause) {
      setError(requestMessage(cause, "The latest revision could not be opened."));
    } finally {
      setReadingLatest(false);
    }
  }

  function discard() {
    if (window.confirm("Discard your unsaved draft and reopen the latest revision?")) {
      allowPageExit.current = true;
      window.location.reload();
    }
  }

  return {
    load, retryOpen: () => { setLoad(undefined); setAttempt(count => count + 1); },
    head, snapshot, geometry, dirty, selection, selectedRoom, select,
    feedback, setFeedback, gestureActive, setGestureActive, commit, undo, redo,
    canUndo: Boolean(history?.past.length) && !saving && !gestureActive,
    canRedo: Boolean(history?.future.length) && !saving && !gestureActive,
    save, saved, saving, canSave: dirty && !saving && !gestureActive && !conflict && !validation.structuralBlocked,
    conflict, review, discard, readingLatest, comparison, error, validation, comparisonValidation,
  };
}

export type SavedStudio = ReturnType<typeof useSavedStudio>;
