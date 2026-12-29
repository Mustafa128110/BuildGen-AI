import type { PlanGeometry } from "@/shared/contracts/plan-geometry";

export type StudioPlanSnapshot = {
  projectId: string;
  planId: string;
  briefVersionId: string;
  candidateId: string | null;
  geometry: PlanGeometry;
} & (
  | { kind: "revision"; revisionId: string }
  | { kind: "draft"; draftToken: string; baseRevisionId: string }
);
