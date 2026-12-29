import {
  boundKeys, isId, isRecord, isRelationship, relationshipLimit, roomLimit, uuid,
} from "../../../shared/contracts/brief";
import type { Draft } from "./draft";

export interface RecoveryScope { accountId: string; projectId: string }
export interface ConfirmationOperation { id: string; fingerprint: string }
export interface DraftRecovery {
  draft: Draft;
  sourceId: string | null;
  operation: ConfirmationOperation | null;
}

const keyFor = ({ accountId, projectId }: RecoveryScope) => `buildgen:f02:1:${accountId}:${projectId}`;

function isDraft(value: unknown): value is Draft {
  if (!isRecord(value) || ![value.name, value.text, value.plotWidthMm, value.plotDepthMm].every(item => typeof item === "string")) return false;
  if (!Array.isArray(value.rooms) || value.rooms.length > roomLimit || !Array.isArray(value.relationships)
      || value.relationships.length > relationshipLimit) return false;
  const ids = new Set<string>();
  if (!value.rooms.every(room => {
    if (!isRecord(room) || !isId(room.id) || ids.has(room.id) || typeof room.type !== "string"
        || !boundKeys.every(key => typeof room[key] === "string")) return false;
    ids.add(room.id);
    return true;
  })) return false;
  if (value.entranceRoomId !== undefined && value.entranceRoomId !== ""
      && (!isId(value.entranceRoomId) || !ids.has(value.entranceRoomId))) return false;
  const rules = new Set<string>();
  return value.relationships.every(rule => {
    if (!isRecord(rule) || typeof rule.id !== "string" || !rule.id || rules.has(rule.id) || !isRelationship(rule)) return false;
    rules.add(rule.id);
    return true;
  });
}

export function readRecovery(scope: RecoveryScope): DraftRecovery | null {
  try {
    const value: unknown = JSON.parse(sessionStorage.getItem(keyFor(scope)) ?? "null");
    if (!isRecord(value) || value.version !== 1 || value.accountId !== scope.accountId
        || value.projectId !== scope.projectId || !isDraft(value.draft)) return null;
    const { draft, sourceId, operation } = value;
    if (sourceId !== null && !isId(sourceId, uuid)) return null;
    if (operation !== null && (!isRecord(operation) || !isId(operation.id, uuid)
        || typeof operation.fingerprint !== "string")) return null;
    return { draft, sourceId, operation: operation === null ? null : {
      id: String(operation.id), fingerprint: String(operation.fingerprint),
    } };
  } catch {
    return null;
  }
}

export function writeRecovery(scope: RecoveryScope, value: DraftRecovery | null): boolean {
  try {
    const key = keyFor(scope);
    if (value) sessionStorage.setItem(key, JSON.stringify({ version: 1, ...scope, ...value }));
    else sessionStorage.removeItem(key);
    return true;
  } catch {
    return false;
  }
}
