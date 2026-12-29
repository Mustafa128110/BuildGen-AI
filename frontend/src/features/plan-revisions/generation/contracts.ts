import type { Relationship } from "@/shared/contracts/brief";
import type { PlanGeometry } from "@/shared/contracts/plan-geometry";

export interface CandidateRequest {
  requestId: string;
  briefVersionId: string;
  baseRevisionId: string | null;
}

export type FallbackReason = "unconfigured" | "unavailable" | "timed_out" | "failed" | "unusable_output";
type RelationshipEvidence = Relationship & { elementIds: string[] };

export interface Candidate {
  candidateId: string;
  projectId: string;
  planId: string;
  requestId: string;
  briefVersionId: string;
  briefName: string;
  briefConfirmedAt: string;
  baseRevisionId: string | null;
  currentRevisionId: string | null;
  createdAt: string;
  geometry: PlanGeometry;
  roomMapping: Record<string, string>;
  method: "fixture" | "prompted" | "retrieved" | "resplan";
  checks: {
    schemaVersion: 1;
    structural: "pass";
    warnings: { status: "fail"; code: string; elementIds: string[]; message: string }[];
    checks: Record<"dimensions" | "area" | "adjacency" | "connectivity", "unknown">;
    relationshipIntent: RelationshipEvidence[];
  };
  provenance: {
    adapterVersion: number;
    outputVersion: number;
    fallbackReason?: FallbackReason;
    catalogueRelease?: string;
    entryId?: string;
    authorship?: string;
    rights?: string;
    fixtureRelease?: number;
    fixtureId?: string;
    model?: string;
    modelRevision?: string;
    tokenizerRevision?: string;
    servingRelease?: string;
    quantization?: string;
    promptVersion?: string;
    inputSchema?: string;
    outputSchema?: string;
    loopbackTest?: boolean;
    eligibility?: {
      exactPlot: boolean;
      exactRoomMix: boolean;
      boundsFit: boolean;
      preferredMatches: number;
      relationships: RelationshipEvidence[];
    };
  };
}

export interface ReviewCopy {
  source: Candidate;
  geometry: PlanGeometry;
}

export interface AdoptedCopy extends ReviewCopy {
  baseRevisionId: string | null;
  restoredHeadId?: string | null;
}
