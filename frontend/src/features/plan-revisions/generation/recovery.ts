import { isId, isRecord, uuid } from "@/shared/contracts/brief";
import type { PlanGeometry } from "@/shared/contracts/plan-geometry";
import type { CandidateRequest } from "./contracts";
import { isWorkingGeometry } from "./geometry";

export interface RecoveryCopy {
  candidateId: string;
  geometry?: PlanGeometry;
}

export interface Recovery {
  request?: CandidateRequest;
  review?: RecoveryCopy;
  draft?: RecoveryCopy & { baseRevisionId: string | null };
}

function copy(value: unknown): RecoveryCopy | undefined {
  if (!isRecord(value) || !isId(value.candidateId, uuid)) return;
  return { candidateId: value.candidateId, geometry: isWorkingGeometry(value.geometry) ? value.geometry : undefined };
}

function revisionId(value: unknown): value is string | null {
  return value === null || isId(value, uuid);
}

export function readRecovery(key: string): Recovery {
  const raw: unknown = JSON.parse(sessionStorage.getItem(key) ?? "null");
  if (!isRecord(raw) || raw.schemaVersion !== 1) return {};
  const request = isRecord(raw.request) && isId(raw.request.requestId, uuid) && isId(raw.request.briefVersionId, uuid)
      && revisionId(raw.request.baseRevisionId)
    ? { requestId: raw.request.requestId, briefVersionId: raw.request.briefVersionId, baseRevisionId: raw.request.baseRevisionId }
    : undefined;
  const draft = copy(raw.draft);
  return {
    request, review: copy(raw.review),
    draft: draft && isRecord(raw.draft) && revisionId(raw.draft.baseRevisionId)
      ? { ...draft, baseRevisionId: raw.draft.baseRevisionId } : undefined,
  };
}

export function writeRecovery(key: string, value: Recovery) {
  if (value.request || value.review || value.draft) {
    sessionStorage.setItem(key, JSON.stringify({ schemaVersion: 1, ...value }));
  } else {
    sessionStorage.removeItem(key);
  }
}

const tokenKey = "buildgen:f01:tab";
const entryKey = "buildgenFloorPlanTab";

function newToken() {
  const token = crypto.randomUUID();
  sessionStorage.setItem(tokenKey, token);
  return token;
}

function clearTabCopies() {
  for (let index = sessionStorage.length - 1; index >= 0; index--) {
    const key = sessionStorage.key(index);
    if (key?.startsWith("buildgen:f01:1:")) sessionStorage.removeItem(key);
  }
}

// An opener can give a new tab a copy of sessionStorage. Require a matching
// history entry and exclusive ownership of the tab token before restoring it.
export async function claimRecovery(key: string, ready: (recovery: Recovery) => Promise<void>, hold: Promise<void>) {
  const state = isRecord(history.state) ? history.state : {};
  let token = sessionStorage.getItem(tokenKey) ?? newToken();
  if (state[entryKey] !== token && window.opener) {
    clearTabCopies();
    token = newToken();
    window.opener = null;
  }
  const claim = (id: string) => navigator.locks.request(`buildgen:f01:tab:${id}`, { ifAvailable: true }, async lock => {
    if (!lock) return false;
    history.replaceState({ ...state, [entryKey]: id }, "");
    let value: Recovery;
    try {
      value = readRecovery(key);
    } catch (error) {
      if (!(error instanceof SyntaxError)) throw error;
      value = {};
    }
    await ready(value);
    await hold;
    return true;
  });
  if (!await claim(token)) {
    clearTabCopies();
    await claim(newToken());
  }
}
