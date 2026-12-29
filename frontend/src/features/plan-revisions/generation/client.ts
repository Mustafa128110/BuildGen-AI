import { isId, isRecord, isRelationship, uuid } from "@/shared/contracts/brief";
import { PlanRequestError, planRequest } from "../client";
import type { Candidate, CandidateRequest, FallbackReason } from "./contracts";
import { isWorkingGeometry } from "./geometry";

export const fallbackLabels: Record<FallbackReason, string> = {
  unconfigured: "generation is not configured",
  unavailable: "generation is unavailable",
  timed_out: "generation timed out",
  failed: "generation failed",
  unusable_output: "generation returned an unusable layout",
};

export function sourceLabel(candidate: Candidate) {
  if (candidate.method === "fixture") return "Fixture layout";
  if (candidate.method === "resplan") return "ResPlan model layout";
  if (candidate.method === "prompted") return candidate.provenance.loopbackTest ? "Loopback test layout" : "Prompted layout";
  const reason = candidate.provenance.fallbackReason;
  return reason ? `Retrieved layout · ${fallbackLabels[reason]}` : "Retrieved layout";
}

const scopedId = (value: unknown): value is string => isId(value, uuid);
const baseId = (value: unknown) => value === null || scopedId(value);
const text = (value: unknown) => typeof value === "string";
const ids = (value: unknown) => Array.isArray(value) && value.every(id => isId(id));
const checkedRule = (rule: unknown) => isRecord(rule) && isRelationship(rule) && ids(rule.elementIds);

function isCandidate(value: unknown): value is Candidate {
  if (!isRecord(value) || !scopedId(value.candidateId) || !scopedId(value.planId) || !scopedId(value.projectId)
      || !scopedId(value.requestId) || !scopedId(value.briefVersionId) || !baseId(value.baseRevisionId)
      || !baseId(value.currentRevisionId) || !text(value.briefName) || !text(value.briefConfirmedAt)
      || !text(value.createdAt) || !isWorkingGeometry(value.geometry) || !value.geometry.rooms.length
      || !isRecord(value.roomMapping) || !isRecord(value.checks) || !isRecord(value.provenance)
      || !["fixture", "prompted", "retrieved", "resplan"].some(method => method === value.method)) return false;
  const roomIds = new Set(value.geometry.rooms.map(room => room.id));
  const mapping = Object.entries(value.roomMapping);
  if (mapping.length !== roomIds.size || !mapping.every(([ref, id]) => isId(ref) && typeof id === "string" && roomIds.has(id))
      || new Set(Object.values(value.roomMapping)).size !== roomIds.size) return false;
  const { checks, warnings, relationshipIntent } = value.checks;
  if (value.checks.schemaVersion !== 1 || value.checks.structural !== "pass" || !isRecord(checks)
      || !["dimensions", "area", "adjacency", "connectivity"].every(key => checks[key] === "unknown")
      || !Array.isArray(warnings) || !warnings.every(w => isRecord(w) && w.status === "fail"
        && text(w.message) && text(w.code) && ids(w.elementIds))
      || !Array.isArray(relationshipIntent) || !relationshipIntent.every(checkedRule)) return false;
  if (value.method !== "retrieved") return true;
  const { fallbackReason, eligibility } = value.provenance;
  return typeof fallbackReason === "string" && Object.hasOwn(fallbackLabels, fallbackReason)
    && isRecord(eligibility) && Number.isInteger(eligibility.preferredMatches)
    && Array.isArray(eligibility.relationships) && eligibility.relationships.every(checkedRule)
    && text(value.provenance.catalogueRelease) && text(value.provenance.entryId)
    && text(value.provenance.authorship) && text(value.provenance.rights);
}

function checked(value: unknown, projectId: string, planId: string, matches: (candidate: Candidate) => boolean) {
  if (!isCandidate(value) || value.projectId !== projectId || value.planId !== planId || !matches(value)) {
    throw new PlanRequestError(200, { error: "The layout response could not be read. Try again." });
  }
  return value;
}

function path(planId: string) {
  return `plans/${encodeURIComponent(planId)}/candidates`;
}

export async function requestCandidate(projectId: string, planId: string, request: CandidateRequest) {
  return checked(await planRequest<unknown>(path(planId), request), projectId, planId,
    source => source.requestId === request.requestId && source.briefVersionId === request.briefVersionId
      && source.baseRevisionId === request.baseRevisionId);
}

export async function readCandidate(projectId: string, planId: string, id: string) {
  return checked(await planRequest<unknown>(`${path(planId)}/${encodeURIComponent(id)}`), projectId, planId,
    source => source.candidateId === id);
}
