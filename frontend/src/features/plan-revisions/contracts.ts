import type { BriefVersion } from "@/shared/contracts/brief";
import type { PlanGeometry } from "@/shared/contracts/plan-geometry";

export interface ProjectSummary {
  id: string;
  name: string;
}

export interface PlanSummary extends ProjectSummary {
  projectId: string;
}

export interface Project extends ProjectSummary {
  plans: PlanSummary[];
  briefVersions: BriefVersion[];
  unreadableBriefVersions?: UnreadableBriefVersion[];
}

export interface UnreadableBriefVersion {
  id: string;
  name: string;
  confirmedAt: string;
  reason: "Unsupported version" | "Unreadable brief";
}

export interface RevisionMetadata {
  id: string;
  planId: string;
  revisionNumber: number;
  parentRevisionId: string | null;
  briefVersionId: string;
  authorId: string;
  candidateId?: string | null;
  createdAt: string;
}

export interface Revision extends RevisionMetadata {
  geometry: PlanGeometry;
  warnings: { code: string; elementIds: string[]; message: string }[];
}

export interface SavedPlan extends PlanSummary {
  head: Revision | null;
  history: RevisionMetadata[];
}

export interface SaveRevision {
  candidateId?: string;
  baseRevisionId: string | null;
  briefVersionId: string;
  geometry: PlanGeometry;
}
