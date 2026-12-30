import {
  boundKeys, briefRoomTypes, isId, isRelationship, isRoomType, pairKey, plotLimit, roomCounts, roomLimit,
  type BoundKey, type BriefVersion, type Relationship, type RoomRequirement, type StructuredBrief,
} from "../../../shared/contracts/brief";

export type DraftRoom = { id: string; type: string } & Record<BoundKey, string>;
export interface DraftRelationship extends Relationship { id: string }
export interface Draft {
  name: string;
  text: string;
  plotWidthMm: string;
  plotDepthMm: string;
  rooms: DraftRoom[];
  relationships: DraftRelationship[];
  entranceRoomId?: string;
}
export interface FieldIssue { path: string; message: string }

export function blankDraft(): Draft {
  return { name: "", text: "", plotWidthMm: "", plotDepthMm: "", rooms: [], relationships: [] };
}

export function newRoom(type = "", id: string = crypto.randomUUID()): DraftRoom {
  return { id, type, minWidthMm: "", maxWidthMm: "", minDepthMm: "", maxDepthMm: "", minAreaMm2: "", maxAreaMm2: "" };
}

export function newRelationship(): DraftRelationship {
  return { id: crypto.randomUUID(), roomA: "", roomB: "", kind: "direct_door", strength: "mandatory" };
}

export function parseMetric(raw: string, area = false, limit = Number.MAX_SAFE_INTEGER): number | undefined {
  const value = raw.trim();
  if (!value) return undefined;
  const match = (area ? /^([0-9]*)(?:\.([0-9]{1,6}))?$/ : /^([0-9]+)$/).exec(value);
  if (!match) return NaN;
  const digits = (match[1] + (area ? (match[2] ?? "").padEnd(6, "0") : "")).replace(/^0+/, "");
  if (digits.length > 16) return NaN;
  const result = Number(digits);
  return Number.isSafeInteger(result) && result > 0 && result <= limit ? result : NaN;
}

export function formatMetric(value: number, digits = 6) {
  const scale = 10n ** BigInt(digits);
  const integer = BigInt(value);
  const fraction = (integer % scale).toString().padStart(digits, "0").replace(/0+$/, "");
  return fraction ? `${integer / scale}.${fraction}` : String(integer / scale);
}

export function draftFromVersion({ brief }: BriefVersion): Draft {
  return draftFromBrief(brief);
}

export function draftFromBrief(brief: BriefVersion["brief"]): Draft {
  return {
    name: brief.name, text: brief.text, plotWidthMm: String(brief.plotWidthMm), plotDepthMm: String(brief.plotDepthMm),
    rooms: brief.schemaVersion === 1 ? brief.rooms.map(room => {
      const draftRoom = newRoom(room.type, room.id);
      for (const key of boundKeys) {
        const value = room[key];
        if (value !== undefined) draftRoom[key] = key.endsWith("Mm2") ? formatMetric(value) : String(value);
      }
      return draftRoom;
    }) : briefRoomTypes(brief).map((type, index) => newRoom(type, `legacy-${index + 1}`)),
    relationships: brief.schemaVersion === 1 ? brief.relationships.map(rule => ({
      ...rule, id: `${rule.roomA}:${rule.roomB}`,
    })) : [],
    ...(brief.schemaVersion === 1 && brief.entranceRoomId ? { entranceRoomId: brief.entranceRoomId } : {}),
  };
}

export function roomLabels(rooms: readonly { id: string; type: string }[]) {
  const counts = new Map<string, number>();
  return new Map(rooms.map(({ id, type }, index) => {
    if (!type) return [id, `Room ${index + 1}`];
    const number = (counts.get(type) ?? 0) + 1;
    counts.set(type, number);
    return [id, `${type.charAt(0).toUpperCase()}${type.slice(1)} ${number}`];
  }));
}

export function summarizeDraft(draft: Draft) {
  const width = parseMetric(draft.plotWidthMm, false, plotLimit);
  const depth = parseMetric(draft.plotDepthMm, false, plotLimit);
  return {
    width: width || undefined,
    depth: depth || undefined,
    footprint: width && depth ? width * depth : undefined,
    counts: roomCounts(draft.rooms.map(room => room.type)),
    labels: roomLabels(draft.rooms),
  };
}

export function removeRoom(draft: Draft, id: string) {
  return {
    ...draft,
    rooms: draft.rooms.filter(room => room.id !== id),
    relationships: draft.relationships.filter(rule => rule.roomA !== id && rule.roomB !== id),
    entranceRoomId: draft.entranceRoomId === id ? undefined : draft.entranceRoomId,
  };
}

export function reviewDraft(draft: Draft): { brief: StructuredBrief | null; issues: FieldIssue[] } {
  const issues: FieldIssue[] = [];
  const add = (path: string, message: string) => issues.push({ path, message });
  const name = draft.name.trim();
  const text = draft.text.trim();
  const plotWidthMm = parseMetric(draft.plotWidthMm, false, plotLimit);
  const plotDepthMm = parseMetric(draft.plotDepthMm, false, plotLimit);
  if (!name || [...name].length > 120 || /[\p{C}\p{Z}]/u.test(name.replaceAll(" ", ""))) {
    add("name", "Enter a printable name of 1–120 characters.");
  }
  if ([...text].length > 4000 || text.includes("\0")) add("text", "Use up to 4,000 characters without null characters.");
  if (!plotWidthMm) add("plotWidthMm", "Enter a whole width from 1 to 1,000,000 mm.");
  if (!plotDepthMm) add("plotDepthMm", "Enter a whole depth from 1 to 1,000,000 mm.");
  if (!draft.rooms.length || draft.rooms.length > roomLimit) add("rooms", "Add 1–100 required rooms.");

  const ids = new Set<string>();
  const rooms: RoomRequirement[] = [];
  draft.rooms.forEach((room, index) => {
    const path = `rooms.${index}`;
    if (!isId(room.id) || ids.has(room.id)) add(`${path}.id`, "Room IDs must be valid and unique.");
    ids.add(room.id);
    const normalized: Partial<Record<BoundKey, number>> = {};
    for (const key of boundKeys) {
      const area = key.endsWith("Mm2");
      const value = parseMetric(room[key], area);
      if (Number.isNaN(value)) {
        add(`${path}.${key}`, area
          ? "Use a positive area in m² with at most six decimal places, within the supported range."
          : "Use a positive whole length in mm within the supported range.");
      } else if (value !== undefined) normalized[key] = value;
    }
    for (const [minKey, maxKey] of [["minWidthMm", "maxWidthMm"], ["minDepthMm", "maxDepthMm"], ["minAreaMm2", "maxAreaMm2"]] as const) {
      const min = normalized[minKey];
      const max = normalized[maxKey];
      if (min !== undefined && max !== undefined && min > max) {
        add(`${path}.${minKey}`, "Minimum must be less than or equal to maximum.");
      }
    }
    if (isRoomType(room.type)) rooms.push({ id: room.id, type: room.type, ...normalized });
    else add(`${path}.type`, "Choose a supported room type.");
  });

  const relationships: Relationship[] = [];
  const pairs = new Set<string>();
  draft.relationships.forEach((rule, index) => {
    const path = `relationships.${index}`;
    if (!ids.has(rule.roomA)) add(`${path}.roomA`, "Choose the first room in this brief.");
    if (!ids.has(rule.roomB)) add(`${path}.roomB`, "Choose the second room in this brief.");
    if (!isRelationship(rule)) add(path, "Choose a relationship and strength.");
    if (!ids.has(rule.roomA) || !ids.has(rule.roomB)) return;
    if (rule.roomA === rule.roomB) {
      add(`${path}.roomB`, "Choose two different rooms.");
      return;
    }
    const pair = pairKey(rule.roomA, rule.roomB);
    if (pairs.has(pair)) add(path, "Edit the existing rule for this pair.");
    pairs.add(pair);
    const [roomA, roomB] = [rule.roomA, rule.roomB].sort();
    relationships.push({ roomA, roomB, kind: rule.kind, strength: rule.strength });
  });

  if (draft.entranceRoomId && !ids.has(draft.entranceRoomId)) {
    add("entranceRoomId", "Choose an existing room for the entrance.");
  }
  return { issues, brief: issues.length || !plotWidthMm || !plotDepthMm ? null : {
    schemaVersion: 1, name, text, plotWidthMm, plotDepthMm, rooms, relationships,
    ...(draft.entranceRoomId ? { entranceRoomId: draft.entranceRoomId } : {}),
  } };
}
