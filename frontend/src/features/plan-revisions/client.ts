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
      || !Array.isArray(value.briefVersions)) throw malformed();
  const versions: unknown[] = value.briefVersions;
  const unreadableBriefVersions = versions.flatMap(version => {
    if (isBriefVersion(version) || !isRecord(version) || !isId(version.id, uuid)) return [];
    const brief = isRecord(version.brief) ? version.brief : {};
    return [{
      id: version.id,
      name: typeof brief.name === "string" ? brief.name : "Confirmed brief",
      confirmedAt: typeof version.confirmedAt === "string" ? version.confirmedAt : "",
      reason: typeof brief.schemaVersion === "number" && brief.schemaVersion !== 1
        ? "Unsupported version" as const : "Unreadable brief" as const,
    }];
  });
  return { id: value.id, name: value.name, plans: value.plans,
    briefVersions: versions.filter(isBriefVersion), unreadableBriefVersions };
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

export async function planRequest<T>(path: string, body?: unknown, signal?: AbortSignal, timeoutMs = 20_000): Promise<T> {
  let response: Response;
  const timeout = AbortSignal.timeout(timeoutMs);
  try {
    response = await fetch(`/api/v1/${path}`, {
      cache: "no-store",
      credentials: "same-origin",
      signal: signal ? AbortSignal.any([signal, timeout]) : timeout,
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
    const projects = await planRequest<unknown>("projects");
    if (!Array.isArray(projects) || !projects.every(projectSummary)) throw malformed();
    return projects;
  },
  createProject: (name: string) => planRequest<Project>("projects", { name }),
  project: async (id: string) => checkedProject(await planRequest<unknown>(`projects/${encodeURIComponent(id)}`), id),
  createPlan: (id: string, name: string) => planRequest<PlanSummary>(`projects/${encodeURIComponent(id)}/plans`, { name }),
  confirmBrief: async (id: string, input: ConfirmBrief) => {
    const version = checkedBrief(await planRequest<unknown>(`projects/${encodeURIComponent(id)}/brief-versions`, input));
    const brief: Partial<ConfirmBrief> = { ...input };
    delete brief.confirmationId;
    if (canonicalJson(version.brief) !== canonicalJson(brief)) throw malformed();
    return version;
  },
  briefVersion: async (projectId: string, id: string) => checkedBrief(
    await planRequest<unknown>(`projects/${encodeURIComponent(projectId)}/brief-versions/${encodeURIComponent(id)}`), id,
  ),
  plan: (id: string) => planRequest<SavedPlan>(`plans/${encodeURIComponent(id)}`),
  revision: (id: string, revisionId: string) => planRequest<Revision>(`plans/${encodeURIComponent(id)}/revisions/${encodeURIComponent(revisionId)}`),
  save: (id: string, body: SaveRevision) => planRequest<Revision>(`plans/${encodeURIComponent(id)}/revisions`, body),
};

export async function loadStructuredBrief(projectId: string, versionId: string) {
  return requireStructuredBrief(await planClient.briefVersion(projectId, versionId));
}
