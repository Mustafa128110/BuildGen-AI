import { isBriefVersion, isId, isRecord, requireStructuredBrief, uuid, type ConfirmBrief } from "../../shared/contracts/brief";

function malformed(status = 200) {
  return new PlanRequestError(status, { error: "The server returned an unreadable response. Try again." });
}

function projectSummary(value: unknown): value is ProjectSummary {
  return isRecord(value) && isId(value.id, uuid) && typeof value.name === "string";
}

function checkedBrief(version: unknown, id?: string) {
  if (!isBriefVersion(version) || (id && version.id !== id)) throw malformed();
  return version;
}

function checkedProject(value: unknown, id: string): Project {
  if (!isRecord(value) || !projectSummary(value) || value.id !== id || !Array.isArray(value.plans)
      || !Array.isArray(value.briefVersions) || !value.briefVersions.every(isBriefVersion)) throw malformed();
  return { id: value.id, name: value.name, plans: value.plans, briefVersions: value.briefVersions };
}

function canonicalJson(value: unknown): string {
  return JSON.stringify(value, (_, field: unknown) => isRecord(field)
    ? Object.fromEntries(Object.keys(field).sort().map(key => [key, field[key]]))
    : field);
}

import type { PlanSummary, Project, ProjectSummary, Revision, SavedPlan, SaveRevision } from "./contracts";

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
  if (!response.ok) {
    const body: ErrorBody = {};
    if (isRecord(data)) {
      if (typeof data.code === "string") body.code = data.code;
      if (typeof data.error === "string") body.error = data.error;
      if (typeof data.currentRevisionId === "string" || data.currentRevisionId === null) body.currentRevisionId = data.currentRevisionId;
      if (Array.isArray(data.issues)) body.issues = data.issues.filter(issue =>
        isRecord(issue) && typeof issue.path === "string" && typeof issue.message === "string");
    }
    throw new PlanRequestError(response.status, body);
  }
  if (data === null) throw malformed(response.status);
  return data as T;
}

export const planClient = {
  listProjects: async () => {
    const projects = await request<unknown>("projects");
    if (!Array.isArray(projects) || !projects.every(projectSummary)) throw malformed();
    return projects;
  },
  createProject: (name: string) => request<Project>("projects", { name }),
  project: async (id: string) => checkedProject(await request<unknown>(`projects/${encodeURIComponent(id)}`), id),
  createPlan: (id: string, name: string) => request<PlanSummary>(`projects/${encodeURIComponent(id)}/plans`, { name }),
  confirmBrief: async (id: string, input: ConfirmBrief) => {
    const version = checkedBrief(await request<unknown>(`projects/${encodeURIComponent(id)}/brief-versions`, input));
    const brief: Partial<ConfirmBrief> = { ...input };
    delete brief.confirmationId;
    if (canonicalJson(version.brief) !== canonicalJson(brief)) throw malformed();
    return version;
  },
  briefVersion: async (projectId: string, id: string) => checkedBrief(
    await request<unknown>(`projects/${encodeURIComponent(projectId)}/brief-versions/${encodeURIComponent(id)}`), id,
  ),
  plan: (id: string) => request<SavedPlan>(`plans/${encodeURIComponent(id)}`),
  revision: (id: string, revisionId: string) => request<Revision>(`plans/${encodeURIComponent(id)}/revisions/${encodeURIComponent(revisionId)}`),
  save: (id: string, body: SaveRevision) => request<Revision>(`plans/${encodeURIComponent(id)}/revisions`, body),
};

export async function loadStructuredBrief(projectId: string, versionId: string) {
  return requireStructuredBrief(await planClient.briefVersion(projectId, versionId));
}