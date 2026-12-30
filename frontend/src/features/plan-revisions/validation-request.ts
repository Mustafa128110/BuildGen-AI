
import { isRecord } from "../../shared/contracts/brief";
import type { PlanGeometry } from "@/shared/contracts/plan-geometry";
import { PlanRequestError, planRequest } from "./client";

type Outcome = "pass" | "fail" | "unknown";
type Applicability = "applicable" | "inapplicable" | "unspecified";
type BriefStatus = "structured" | "legacy" | "unsupported" | "malformed";
type Subject =
  | { kind: "candidate"; candidateId: string }
  | { kind: "revision"; revisionId: string; candidateId: string | null }
  | { kind: "draft"; draftToken: string; candidateId: string | null; baseRevisionId: string | null };

interface Finding {
  checkId: string;
  subjectKey: string;
  outcome: Outcome;
  applicability: Applicability;
  reasonCode: string;
  message: string;
  elementIds: string[];
  briefRoomIds: string[];
  evidenceIds: string[];
  roomType: string | null;
  strength: "mandatory" | "preferred" | null;
  measuredValue: number | Record<string, number> | null;
  unit: "mm" | "mm²" | "rooms" | null;
  threshold: Record<string, number> | null;
}

export interface ValidationReport {
  reportSchemaVersion: 1;
  validatorVersion: string;
  geometryFingerprint: string;
  projectId: string;
  planId: string;
  briefVersionId: string;
  briefSchemaVersion: number | null;
  briefStatus: BriefStatus;
  subject: Subject;
  findings: Finding[];
  totals: Record<Outcome, number>;
}

export interface PreviewSnapshot {
  geometry: PlanGeometry;
  briefVersionId: string;
  kind: Subject["kind"];
  revisionId?: string;
  draftToken?: string;
  candidateId?: string | null;
  baseRevisionId?: string | null;
}

export type ValidationState =
  | { status: "unavailable" | "checking" }
  | { status: "ready"; report: ValidationReport }
  | { status: "error"; message: string; structural: boolean };

function sameSubject(actual: unknown, expected: Subject) {
  return isRecord(actual) && Object.entries(expected).every(([key, value]) => actual[key] === value);
}

const outcomes = ["pass", "fail", "unknown"];
const applicability = ["applicable", "inapplicable", "unspecified"];

function strings(value: unknown): value is string[] {
  return Array.isArray(value) && value.every(item => typeof item === "string");
}

function readableFinding(value: unknown): value is Finding {
  return isRecord(value) && typeof value.checkId === "string" && typeof value.subjectKey === "string"
    && typeof value.reasonCode === "string" && typeof value.message === "string"
    && typeof value.outcome === "string" && outcomes.includes(value.outcome)
    && typeof value.applicability === "string" && applicability.includes(value.applicability)
    && strings(value.elementIds) && strings(value.briefRoomIds) && strings(value.evidenceIds)
    && [null, "mandatory", "preferred"].includes(value.strength as string | null)
    && (value.unit === null || typeof value.unit === "string")
    && (value.threshold === null || (isRecord(value.threshold) && Object.values(value.threshold).every(Number.isSafeInteger)));
}

function readableReport(value: unknown): value is ValidationReport {
  return isRecord(value) && value.reportSchemaVersion === 1 && typeof value.validatorVersion === "string"
    && (value.briefSchemaVersion === null || Number.isInteger(value.briefSchemaVersion))
    && ["structured", "legacy", "unsupported", "malformed"].some(status => value.briefStatus === status)
    && typeof value.geometryFingerprint === "string" && /^sha256:[a-f0-9]{64}$/.test(value.geometryFingerprint)
    && isRecord(value.totals) && Object.values(value.totals).every(item => Number.isSafeInteger(item) && Number(item) >= 0)
    && outcomes.every(outcome => isRecord(value.totals) && typeof value.totals[outcome] === "number")
    && Array.isArray(value.findings) && value.findings.every(readableFinding);
}

async function requestValidation(projectId: string, planId: string, snapshot: PreviewSnapshot,
  subject: Subject, signal: AbortSignal) {
  const base = `plans/${encodeURIComponent(planId)}`;
  const path = subject.kind === "candidate" ? `${base}/candidates/${encodeURIComponent(subject.candidateId)}/validation`
    : subject.kind === "revision" ? `${base}/revisions/${encodeURIComponent(subject.revisionId)}/validation`
      : `${base}/validation`;
  const body = subject.kind === "draft" ? {
    geometry: snapshot.geometry, briefVersionId: snapshot.briefVersionId, draftToken: subject.draftToken,
    baseRevisionId: subject.baseRevisionId, candidateId: subject.candidateId,
  } : undefined;
  const value = await planRequest<unknown>(path, body, signal);
  if (!readableReport(value) || !sameSubject(value.subject, subject) || value.projectId !== projectId
      || value.planId !== planId || value.briefVersionId !== snapshot.briefVersionId) {
    throw new Error("The server returned a report for an unreadable or different snapshot. Try again.");
  }
  return value;
}


export function captureValidation(ownerId: string | undefined, projectId: string, planId: string,
  snapshot: PreviewSnapshot | null) {
  if (!ownerId || !snapshot?.briefVersionId) return null;
  const { kind, candidateId, revisionId, baseRevisionId } = snapshot;
  let subject: Subject;
  if (kind === "candidate" && candidateId) subject = { kind, candidateId };
  else if (kind === "revision" && revisionId) subject = { kind, revisionId, candidateId: candidateId ?? null };
  else if (kind === "draft") subject = {
    kind, draftToken: snapshot.draftToken ?? crypto.randomUUID(), candidateId: candidateId ?? null, baseRevisionId: baseRevisionId ?? null,
  };
  else return null;
  return { snapshot, subject, projectId, planId };
}

type ValidationRequest = NonNullable<ReturnType<typeof captureValidation>>;

export interface SettledValidation {
  request: ValidationRequest;
  generation: number;
  state: ValidationState;
}

export function readValidation(request: ValidationRequest | null, generation: number, settled?: SettledValidation): ValidationState {
  if (!request) return { status: "unavailable" };
  return settled?.request === request && settled.generation === generation ? settled.state : { status: "checking" };
}

export function startValidation(request: ValidationRequest, generation: number, settle: (value: SettledValidation) => void) {
  const controller = new AbortController();
  const publish = (state: ValidationState) => {
    if (!controller.signal.aborted) settle({ request, generation, state });
  };
  const run = async () => {
    try {
      const report = await requestValidation(request.projectId, request.planId, request.snapshot, request.subject, controller.signal);
      publish({ status: "ready", report });
    } catch (error) {
      const issues = error instanceof PlanRequestError ? error.body.issues ?? [] : [];
      const structural = issues.some(issue => issue.path === "geometry" || issue.path.startsWith("geometry."));
      const message = issues.map(issue => `${issue.path || "Draft"} — ${issue.message}`).join(" ")
        || (error instanceof Error ? error.message : "The validation request failed. Try again.");
      publish({ status: "error", message, structural });
    }
  };
  const timer = setTimeout(() => void run(), request.subject.kind === "draft" ? 180 : 0);
  return () => {
    clearTimeout(timer);
    controller.abort();
  };
}
