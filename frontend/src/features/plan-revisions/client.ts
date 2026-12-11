import type { BriefInput, BriefVersion, PlanSummary, Project, ProjectSummary, Revision, SavedPlan, SaveRevision } from "./contracts";

interface ErrorBody {
  code?: string;
  error?: string;
  currentRevisionId?: string | null;
  issues?: { path: string; message: string }[];
}

export class PlanRequestError extends Error {
  constructor(public status: number, public body: ErrorBody) {
    super(body.error ?? "The project request could not be completed. Try again.");
  }
}

async function request<T>(path: string, body?: unknown): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api/v1/${path}`, {
      cache: "no-store",
      credentials: "same-origin",
      signal: AbortSignal.timeout(20000),
      ...(body === undefined ? {} : {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
      }),
    });
  } catch {
    throw new PlanRequestError(0, { error: "The BuildGen API could not be reached. Try again." });
  }
  const data = await response.json().catch(() => null);
  if (!response.ok || data === null) throw new PlanRequestError(response.status, data ?? {});
  return data as T;
}

export const planClient = {
  listProjects: () => request<ProjectSummary[]>("projects"),
  createProject: (name: string) => request<Project>("projects", { name }),
  project: (id: string) => request<Project>(`projects/${encodeURIComponent(id)}`),
  createPlan: (id: string, name: string) => request<PlanSummary>(`projects/${encodeURIComponent(id)}/plans`, { name }),
  confirmBrief: (id: string, brief: BriefInput) => request<BriefVersion>(`projects/${encodeURIComponent(id)}/brief-versions`, brief),
  plan: (id: string) => request<SavedPlan>(`plans/${encodeURIComponent(id)}`),
  revision: (id: string, revisionId: string) => request<Revision>(`plans/${encodeURIComponent(id)}/revisions/${encodeURIComponent(revisionId)}`),
  save: (id: string, body: SaveRevision) => request<Revision>(`plans/${encodeURIComponent(id)}/revisions`, body),
};
