export const roomTypes = ["living", "kitchen", "bedroom", "bath", "terrace"] as const;
export type RoomType = typeof roomTypes[number];
export const boundKeys = ["minWidthMm", "maxWidthMm", "minDepthMm", "maxDepthMm", "minAreaMm2", "maxAreaMm2"] as const;
export type BoundKey = typeof boundKeys[number];

export const plotLimit = 1_000_000;
export const roomLimit = 100;
export const relationshipLimit = roomLimit * (roomLimit - 1) / 2;
export const elementId = /^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$/;
export const uuid = /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/i;
export const relationshipKinds = { direct_door: "Direct door access", shared_wall: "Shared wall" } as const;
export const strengths = { mandatory: "Mandatory", preferred: "Preferred" } as const;

export type RoomRequirement = { id: string; type: RoomType } & Partial<Record<BoundKey, number>>;
export interface Relationship {
  roomA: string;
  roomB: string;
  kind: keyof typeof relationshipKinds;
  strength: keyof typeof strengths;
}

interface BriefFields {
  name: string;
  text: string;
  plotWidthMm: number;
  plotDepthMm: number;
}

export interface LegacyBrief extends BriefFields {
  schemaVersion?: undefined;
  requiredRoomTypes: string[];
}

export interface StructuredBrief extends BriefFields {
  schemaVersion: 1;
  rooms: RoomRequirement[];
  relationships: Relationship[];
  entranceRoomId?: string;
}

export interface BriefVersion {
  id: string;
  brief: LegacyBrief | StructuredBrief;
  confirmedAt: string;
}

export type ConfirmBrief = StructuredBrief & { confirmationId: string };

export function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

export function isRoomType(value: unknown): value is RoomType {
  return roomTypes.some(type => type === value);
}

export function isId(value: unknown, pattern = elementId): value is string {
  return typeof value === "string" && pattern.test(value);
}

export function isRelationship(value: unknown): value is Relationship {
  return isRecord(value) && typeof value.roomA === "string" && typeof value.roomB === "string"
    && typeof value.kind === "string" && Object.hasOwn(relationshipKinds, value.kind)
    && typeof value.strength === "string" && Object.hasOwn(strengths, value.strength);
}

export function pairKey(a: string, b: string) {
  return [a, b].sort().join(":");
}

export function roomCounts(types: readonly string[]) {
  const counts = new Map<string, number>();
  for (const type of types) if (type) counts.set(type, (counts.get(type) ?? 0) + 1);
  return counts;
}

export function briefRoomTypes(brief: BriefVersion["brief"]) {
  return brief.schemaVersion === 1 ? brief.rooms.map(room => room.type) : brief.requiredRoomTypes;
}

export function requirementsLink(projectId: string, versionId?: string) {
  const query = new URLSearchParams({ project: projectId });
  if (versionId) query.set("version", versionId);
  return `/requirements?${query}`;
}

function positiveInteger(value: unknown, limit = Number.MAX_SAFE_INTEGER): value is number {
  return typeof value === "number" && Number.isSafeInteger(value) && value > 0 && value <= limit;
}

function isRoom(value: unknown): value is RoomRequirement {
  if (!isRecord(value) || !isId(value.id) || !isRoomType(value.type)) return false;
  if (!boundKeys.every(key => value[key] === undefined || positiveInteger(value[key]))) return false;
  return [0, 2, 4].every(index => {
    const min = value[boundKeys[index]];
    const max = value[boundKeys[index + 1]];
    return typeof min !== "number" || typeof max !== "number" || min <= max;
  });
}

function hasBriefFields(brief: Record<string, unknown>) {
  return typeof brief.name === "string" && Boolean(brief.name.trim()) && typeof brief.text === "string"
    && positiveInteger(brief.plotWidthMm, plotLimit) && positiveInteger(brief.plotDepthMm, plotLimit);
}

export function isBriefVersion(value: unknown): value is BriefVersion {
  if (!isRecord(value) || !isId(value.id, uuid) || typeof value.confirmedAt !== "string"
      || !Number.isFinite(Date.parse(value.confirmedAt)) || !isRecord(value.brief)) return false;
  const brief = value.brief;
  if (brief.schemaVersion === undefined) {
    return hasBriefFields(brief) && Array.isArray(brief.requiredRoomTypes) && brief.requiredRoomTypes.length <= roomLimit
      && brief.requiredRoomTypes.every(type => isId(type));
  }
  return isStructuredBrief(brief);
}

export function isStructuredBrief(brief: unknown): brief is StructuredBrief {
  if (!isRecord(brief) || !hasBriefFields(brief) || brief.schemaVersion !== 1 || !Array.isArray(brief.rooms)
      || brief.rooms.length < 1 || brief.rooms.length > roomLimit || !brief.rooms.every(isRoom)
      || !Array.isArray(brief.relationships) || brief.relationships.length > relationshipLimit) return false;
  const ids = new Set(brief.rooms.map(room => room.id));
  const pairs = new Set<string>();
  if (ids.size !== brief.rooms.length) return false;
  if (brief.entranceRoomId !== undefined && (!isId(brief.entranceRoomId) || !ids.has(brief.entranceRoomId))) return false;
  return brief.relationships.every(rule => {
    if (!isRelationship(rule) || rule.roomA >= rule.roomB || !ids.has(rule.roomA) || !ids.has(rule.roomB)) return false;
    const pair = pairKey(rule.roomA, rule.roomB);
    if (pairs.has(pair)) return false;
    pairs.add(pair);
    return true;
  });
}

export function requireStructuredBrief(version: BriefVersion): BriefVersion & { brief: StructuredBrief } {
  if (version.brief.schemaVersion !== 1) throw new Error("Complete a copy of this legacy brief before using it here.");
  return { ...version, brief: version.brief };
}
