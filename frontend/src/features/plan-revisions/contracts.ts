import type { PlanGeometry } from "@/shared/contracts/plan-geometry";

export interface ProjectSummary {
  id: string;
  name: string;
}

export interface BriefInput {
  name: string;
  text: string;
  plotWidthMm: number;
  plotDepthMm: number;
  requiredRoomTypes: string[];
}

export interface BriefVersion {
  id: string;
  brief: BriefInput;
  confirmedAt: string;
}

export interface PlanSummary extends ProjectSummary {
  projectId: string;
}

export interface Project extends ProjectSummary {
  plans: PlanSummary[];
  briefVersions: BriefVersion[];
}

export interface RevisionMetadata {
  id: string;
  planId: string;
  revisionNumber: number;
  parentRevisionId: string | null;
  briefVersionId: string;
  authorId: string;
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
  baseRevisionId: string | null;
  briefVersionId: string;
  geometry: PlanGeometry;
}
