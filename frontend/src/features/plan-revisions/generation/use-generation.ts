import { useEffect, useRef, useState } from "react";
import type { PlanGeometry } from "@/shared/contracts/plan-geometry";
import { PlanRequestError } from "../client";
import type { ValidationReport } from "../validation-request";
import type { AdoptedCopy, CandidateRequest, ReviewCopy } from "./contracts";
import { readCandidate, requestCandidate } from "./client";
import { isWorkingGeometry } from "./geometry";
import { claimRecovery, writeRecovery, type Recovery } from "./recovery";

function message(error: unknown) {
  return error instanceof Error ? error.message : "The candidate could not be opened. Try again.";
}

function ambiguous(error: unknown) {
  return error instanceof PlanRequestError
    && (error.status === 0 || error.status === 200 || error.status >= 500 || error.body.code === "candidate_pending");
}

export function useGeneration(ownerId: string | undefined, planId: string, projectId: string) {
  const key = ownerId ? `buildgen:f01:1:${ownerId}:${planId}` : "";
  const [review, setReview] = useState<ReviewCopy | null>(null);
  const [adopted, setAdopted] = useState<AdoptedCopy | null>(null);
  const [attempt, setAttempt] = useState<CandidateRequest | null>(null);
  const [pending, setPending] = useState(false);
  const [restoring, setRestoring] = useState(Boolean(key));
  const [storageNotice, setStorageNotice] = useState(false);
  const [error, setError] = useState("");
  const [status, setStatus] = useState("");
  const [acknowledgedReport, setAcknowledgedReport] = useState<ValidationReport | null>(null);
  const [staleRequest, setStaleRequest] = useState(false);
  const [retryRecovery, setRetryRecovery] = useState(false);
  const running = useRef<string | null>(null);
  const persisted = useRef<Recovery>({});
  const storage = useRef(false);

  useEffect(() => {
    if (!key) return;
    let active = true;
    let release = () => {};
    const hold = new Promise<void>(resolve => { release = resolve; });
    let claimed = false;

    async function recover(value: Recovery) {
      if (!active) return;
      claimed = true;
      storage.current = true;
      persisted.current = value;
      setAttempt(value.request ?? null);
      const reopened = new Map<string, ReturnType<typeof readCandidate>>();
      const restore = async (copy: NonNullable<Recovery["review"]>) => {
        let saved = reopened.get(copy.candidateId);
        if (!saved) {
          saved = readCandidate(projectId, planId, copy.candidateId);
          reopened.set(copy.candidateId, saved);
        }
        const source = await saved;
        return { source, geometry: copy.geometry ?? source.geometry };
      };
      const [nextReview, draft] = await Promise.allSettled([
        value.review && restore(value.review),
        value.draft && restore(value.draft),
      ]);
      if (!active) return;
      if (nextReview.status === "fulfilled" && nextReview.value) {
        setReview(nextReview.value);
        setAcknowledgedReport(null);
      }
      if (draft.status === "fulfilled" && draft.value && value.draft) {
        setAdopted({ ...draft.value, baseRevisionId: value.draft.baseRevisionId,
          restoredHeadId: draft.value.source.currentRevisionId });
      }
      const failure = [nextReview, draft].find(result => result.status === "rejected");
      if (failure?.status === "rejected") {
        setError(`Resume failed. ${message(failure.reason)}`);
        setRetryRecovery(ambiguous(failure.reason));
      }
      else if (value.review || value.draft) setStatus("Recovered your unsaved layout.");
      else if (value.request) setStatus("A previous request may have finished. Retry to recover its result.");
      setRestoring(false);
    }

    void claimRecovery(key, recover, hold).then(() => {
      if (active && !claimed) {
        setRestoring(false);
        setStorageNotice(true);
      }
    }).catch(() => {
      if (!active) return;
      storage.current = false;
      setRestoring(false);
      setStorageNotice(true);
    });
    return () => {
      active = false;
      running.current = null;
      storage.current = false;
      release();
    };
  }, [key, planId, projectId]);

  function persist(value: Partial<Recovery>) {
    persisted.current = { ...persisted.current, ...value };
    if (!storage.current) return;
    try {
      writeRecovery(key, persisted.current);
    } catch {
      storage.current = false;
      setStorageNotice(true);
    }
  }

  async function generate(briefVersionId: string, baseRevisionId: string | null, retry = false) {
    if (running.current || restoring) return;
    if (review && review.geometry !== review.source.geometry && !window.confirm("Replace your edited candidate if another layout is found?")) return;
    setAcknowledgedReport(null);
    const previous = persisted.current.request;
    const recoveringAttempt = previous?.briefVersionId === briefVersionId
      && (retry || previous.baseRevisionId === baseRevisionId);
    const request = recoveringAttempt ? previous : { requestId: crypto.randomUUID(), briefVersionId, baseRevisionId };
    running.current = request.requestId;
    setAttempt(request);
    persist({ request });
    setPending(true);
    setError("");
    setRetryRecovery(false);
    setStaleRequest(false);
    setStatus("Requesting a floor plan…");
    try {
      const source = await requestCandidate(projectId, planId, request);
      if (running.current !== request.requestId) return;
      setReview({ source, geometry: source.geometry });
      setAcknowledgedReport(null);
      setStatus("Layout ready for review.");
      persist({ request: undefined, review: { candidateId: source.candidateId } });
    } catch (cause) {
      if (running.current !== request.requestId) return;
      if (!ambiguous(cause)) persist({ request: undefined });
      setStaleRequest(cause instanceof PlanRequestError && cause.body.code === "stale_candidate_request");
      setError(message(cause));
      setStatus("");
    } finally {
      if (running.current === request.requestId) {
        running.current = null;
        setPending(false);
      }
    }
  }

  function editReview(geometry: PlanGeometry) {
    if (!review) return;
    if (!isWorkingGeometry(geometry)) throw new Error("Keep the edited geometry within the canonical integer-millimetre limits.");
    setReview({ ...review, geometry });
    setAcknowledgedReport(null);
    persist({ review: { candidateId: review.source.candidateId, geometry } });
  }

  function reject() {
    setReview(null);
    setAttempt(null);
    setStaleRequest(false);
    setError("");
    setStatus("Candidate rejected.");
    setAcknowledgedReport(null);
    persist({ review: undefined, request: undefined });
  }

  function adopt(baseRevisionId: string | null, report: ValidationReport) {
    if (!review || report !== acknowledgedReport) return;
    setAdopted({ ...review, baseRevisionId });
    setReview(null);
    setAttempt(null);
    setAcknowledgedReport(null);
    setError("");
    setStatus("Candidate adopted as an unsaved draft.");
    persist({ review: undefined, request: undefined,
      draft: { candidateId: review.source.candidateId, geometry: review.geometry, baseRevisionId } });
  }

  function updateAdopted(geometry: PlanGeometry, reviewedBase?: { id: string | null }) {
    if (!adopted) return;
    if (!isWorkingGeometry(geometry)) throw new Error("Keep the edited geometry within the canonical integer-millimetre limits.");
    const baseRevisionId = reviewedBase ? reviewedBase.id : adopted.baseRevisionId;
    setAdopted({ ...adopted, geometry, baseRevisionId,
      restoredHeadId: reviewedBase ? undefined : adopted.restoredHeadId });
    persist({ draft: { candidateId: adopted.source.candidateId, geometry, baseRevisionId } });
  }

  function clearAdopted() {
    setAdopted(null);
    persist({ draft: undefined });
  }

  return { review, adopted, pending, restoring, attempt, error, status, storageNotice, staleRequest, retryRecovery,
    acknowledgedReport, setAcknowledgedReport, generate, editReview, reject, adopt, updateAdopted, clearAdopted };
}
