import { Plus, Trash2 } from "lucide-react";
import { useEffect, useRef } from "react";
import {
  boundKeys, isRoomType, relationshipKinds, roomTypes, strengths, type BoundKey,
} from "@/shared/contracts/brief";
import type { Draft, DraftRelationship, summarizeDraft } from "./model/draft";

export const card = "min-w-0 border border-[#212121]/20 bg-[#FFFBF3] p-4 sm:p-5 shadow-[3px_3px_0px_rgba(33,33,33,0.06)] space-y-3";
export const control = "block w-full min-w-0 max-w-full border border-[#212121]/25 bg-[#FDF8F0] p-2 font-mono text-xs text-[#212121] focus-visible:outline-2 focus-visible:outline-[#3B60C5] aria-invalid:border-red-800";
export const heading = "font-sans font-bold text-sm text-[#212121] uppercase";
export const secondary = "px-3 py-1.5 border border-[#212121]/25 bg-[#FFFBF3] text-[#212121] hover:border-[#212121] transition-colors disabled:opacity-50";
const smallAction = "flex items-center gap-1 px-2.5 py-1 bg-[#EAE0CE] hover:bg-[#212121] hover:text-[#FFFBF3] text-[#212121] border border-[#212121]/30 text-xs font-bold transition-colors cursor-pointer disabled:opacity-50";
const iconAction = "p-1 text-[#5B5B5B] hover:text-[#EC633D] transition-colors cursor-pointer disabled:opacity-50";

function ErrorText({ path, message }: { path: string; message?: string }) {
  return message ? <p id={`brief-${path}-error`} className="text-red-800 text-xs">{message}</p> : null;
}

export function Field({ path, label, value, onChange, inputMode, error, required }: {
  path: string; label: string; value: string; onChange: (value: string) => void;
  inputMode?: "numeric" | "decimal"; error?: string; required?: boolean;
}) {
  return (
    <div className="space-y-1 text-xs">
      <label htmlFor={`brief-${path}`} className="block font-bold text-[#5B5B5B]">{label}</label>
      <input id={`brief-${path}`} className={control} value={value} inputMode={inputMode}
        required={required} aria-invalid={Boolean(error)} aria-describedby={error ? `brief-${path}-error` : undefined}
        onChange={event => onChange(event.target.value)} />
      <ErrorText path={path} message={error} />
    </div>
  );
}

function SelectField({ path, label, value, change, options, error }: {
  path: string; label: string; value: string; change: (value: string) => void;
  options: Array<[string, string]>; error?: string;
}) {
  return (
    <div className="space-y-1">
      <label className="block font-bold" htmlFor={`brief-${path}`}>{label}</label>
      <select id={`brief-${path}`} className={control} value={value}
        aria-invalid={Boolean(error)} aria-describedby={error ? `brief-${path}-error` : undefined}
        onChange={event => change(event.target.value)}>
        {options.map(([key, title]) => <option key={key} value={key}>{title}</option>)}
      </select>
      <ErrorText path={path} message={error} />
    </div>
  );
}

const boundLabels: Record<BoundKey, string> = {
  minWidthMm: "Min width (mm)", maxWidthMm: "Max width (mm)",
  minDepthMm: "Min depth (mm)", maxDepthMm: "Max depth (mm)",
  minAreaMm2: "Min area (m²)", maxAreaMm2: "Max area (m²)",
};

const displayType = (type: string) => type.charAt(0).toUpperCase() + type.slice(1);
const relationshipTitle = (rule: DraftRelationship, labels: Map<string, string>) =>
  `${labels.get(rule.roomA) ?? "Unselected room"} ↔ ${labels.get(rule.roomB) ?? "Unselected room"}`;

interface CardFields {
  draft: Draft; readonly: boolean; disabled: boolean; canAdd: boolean;
  issue: (path: string) => string | undefined; update: (draft: Draft) => void; add: () => void;
}

export function RoomsCard({ draft, summary, readonly, disabled, canAdd, issue, update, add, remove,
  removing, affected, cancelRemove, confirmRemove }: CardFields & {
  summary: ReturnType<typeof summarizeDraft>; remove: (id: string) => void;
  removing: string | null; affected: DraftRelationship[]; cancelRemove: () => void; confirmRemove: () => void;
}) {
  const removePrompt = useRef<HTMLDivElement>(null);
  const removalTrigger = useRef<HTMLButtonElement | null>(null);
  useEffect(() => {
    if (removing) removePrompt.current?.focus();
  }, [removing]);

  return (
    <section className={card} aria-labelledby="brief-rooms-heading">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className={heading} id="brief-rooms-heading">3. Room Instances &amp; Dimensional Bounds</h2>
        {!readonly && <button className={smallAction} type="button" id="brief-rooms" disabled={disabled || !canAdd} onClick={add}>
          <Plus aria-hidden="true" className="w-3.5 h-3.5" /> Add room
        </button>}
      </div>
      <ErrorText path="rooms" message={issue("rooms")} />
      <p className="text-xs">
        <strong>{draft.rooms.length} {draft.rooms.length === 1 ? "room instance" : "room instances"}</strong>
        {Array.from(summary.counts, ([type, count]) => ` · ${displayType(type)} × ${count}`)}
      </p>
      <div className="overflow-x-auto -mx-4 px-4 sm:mx-0 sm:px-0" tabIndex={0} role="region" aria-label="Room table">
        <table className="w-full min-w-[600px] font-mono text-xs border border-[#212121]/20">
          <thead><tr className="bg-[#EAE0CE]/70 text-[#212121] text-left border-b border-[#212121]/20 text-[10px]">
            <th scope="col" className="p-2">INSTANCE</th>
            <th scope="col" className="p-2">TYPE</th>
            <th scope="col" className="p-2">DIMENSIONAL BOUNDS</th>
            {!readonly && <th scope="col" className="p-2">ACTION</th>}
          </tr></thead>
          <tbody>
            {draft.rooms.map((room, index) => {
              const path = `rooms.${index}`;
              const label = summary.labels.get(room.id) ?? room.id;
              const bounds = boundKeys.filter(key => room[key]);
              return (
                <tr key={room.id} className="border-b border-[#212121]/10 hover:bg-[#FDF8F0] align-top">
                  <th scope="row" className="p-2 text-left font-bold text-[#212121]">
                    {label}
                    <span className="block text-[10px] font-normal break-all">{room.id}</span>
                    <ErrorText path={`${path}.id`} message={issue(`${path}.id`)} />
                  </th>
                  <td className="p-2 text-[#3B60C5] font-bold">
                    {readonly ? room.type : <fieldset disabled={disabled}>
                      <SelectField path={`${path}.type`} label={`Type for ${label}`} value={room.type} error={issue(`${path}.type`)}
                        options={[["", "Select type"], ...roomTypes.map(type => [type, displayType(type)] as [string, string]),
                          ...(room.type && !isRoomType(room.type) ? [[room.type, `Legacy type (${room.type})`] as [string, string]] : [])]}
                        change={type => update({ ...draft, rooms: draft.rooms.map(item => item.id === room.id ? { ...item, type } : item) })} />
                    </fieldset>}
                  </td>
                  <td className="p-2">
                    {readonly ? (bounds.length ? <dl className="grid gap-1">
                      {bounds.map(key => <div className="flex flex-wrap gap-2" key={key}>
                        <dt>{boundLabels[key]}</dt><dd className="font-bold">{room[key]}</dd>
                      </div>)}
                    </dl> : <span>Unbounded</span>) : <details>
                      <summary className="cursor-pointer text-[#26499f]">
                        Bounds for {label} {bounds.length > 0 && `(${bounds.length} entered)`}
                        {boundKeys.some(key => issue(`${path}.${key}`)) && <span className="text-red-800"> · Check bounds</span>}
                      </summary>
                      <fieldset disabled={disabled} className="mt-2 grid grid-cols-2 gap-2">
                        {boundKeys.map(key => <Field key={key} path={`${path}.${key}`} label={boundLabels[key]}
                          inputMode={key.endsWith("Mm2") ? "decimal" : "numeric"} value={room[key]} error={issue(`${path}.${key}`)}
                          onChange={value => update({ ...draft, rooms: draft.rooms.map(item =>
                            item.id === room.id ? { ...item, [key]: value } : item) })} />)}
                      </fieldset>
                    </details>}
                  </td>
                  {!readonly && <td className="p-2"><button className={iconAction} type="button" disabled={disabled}
                    aria-label={`Remove ${label}`} onClick={event => {
                      removalTrigger.current = event.currentTarget;
                      remove(room.id);
                    }}>
                    <Trash2 aria-hidden="true" className="w-3.5 h-3.5" />
                  </button></td>}
                </tr>
              );
            })}
            {!draft.rooms.length && <tr><td className="p-2" colSpan={readonly ? 3 : 4}>No room instances.</td></tr>}
          </tbody>
        </table>
      </div>
      {readonly
        ? draft.entranceRoomId && <p className="text-xs">Entrance opens into {summary.labels.get(draft.entranceRoomId)}</p>
        : <fieldset disabled={disabled || !draft.rooms.length}>
          <SelectField path="entranceRoomId" label="Entrance opens into (optional)" value={draft.entranceRoomId ?? ""}
            error={issue("entranceRoomId")}
            options={[["", "No entrance requested"], ...summary.labels]}
            change={entranceRoomId => update({ ...draft, entranceRoomId })} />
        </fieldset>}
      {removing && <div className="border border-red-800 p-3 text-xs space-y-2" role="group"
        aria-labelledby="remove-room-title" ref={removePrompt} tabIndex={-1}>
        <p id="remove-room-title"><strong>Remove {summary.labels.get(removing)} and these relationships?</strong></p>
        <ul className="list-disc pl-5">
          {affected.map(rule => <li key={rule.id}>
            {relationshipTitle(rule, summary.labels)} · {relationshipKinds[rule.kind]} · {strengths[rule.strength]}
          </li>)}
        </ul>
        <div className="flex flex-wrap gap-2">
          <button className={secondary} type="button" onClick={() => {
            cancelRemove();
            requestAnimationFrame(() => removalTrigger.current?.focus());
          }}>Keep room</button>
          <button className={secondary} type="button" onClick={() => {
            confirmRemove();
            requestAnimationFrame(() => document.getElementById("brief-rooms")?.focus());
          }}>Remove room and relationships</button>
        </div>
      </div>}
    </section>
  );
}

export function RelationshipsCard({ draft, labels, readonly, disabled, canAdd, issue, update, add }: CardFields & {
  labels: Map<string, string>;
}) {
  const options: Array<[string, string]> = [["", "Select room"], ...labels];
  return (
    <section className={card} aria-labelledby="brief-relationships-heading">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className={heading} id="brief-relationships-heading">4. Spatial Adjacency &amp; Access Constraints</h2>
        {!readonly && <button type="button" className={smallAction} disabled={disabled || !canAdd} onClick={add}>
          <Plus aria-hidden="true" className="w-3.5 h-3.5" /> Add relationship
        </button>}
      </div>
      {!draft.relationships.length && <p className="text-xs">No relationship preferences.</p>}
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
        {draft.relationships.map((rule, index) => {
          const path = `relationships.${index}`;
          const change = (next: Partial<DraftRelationship>) => update({
            ...draft, relationships: draft.relationships.map(item => item.id === rule.id ? { ...item, ...next } : item),
          });
          return (
            <div key={rule.id} id={`brief-${path}`} tabIndex={-1} className="min-w-0 p-2.5 border border-[#212121]/15 bg-[#FDF8F0] space-y-2">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div>
                  <p className="font-bold">{relationshipTitle(rule, labels)}</p>
                  {readonly && <p className="text-[10px] text-[#5B5B5B]">{relationshipKinds[rule.kind]}</p>}
                </div>
                {readonly && <span className={`px-1.5 py-0.5 text-[9px] font-bold border uppercase ${rule.strength === "mandatory"
                  ? "bg-[#3B60C5]/10 text-[#3B60C5] border-[#3B60C5]/30" : "bg-[#EAE0CE] text-[#212121] border-[#212121]/20"}`}>
                  {strengths[rule.strength]}
                </span>}
              </div>
              {!readonly && <fieldset disabled={disabled} className="space-y-2">
                <legend className="sr-only">Relationship {index + 1}</legend>
                <div className="grid grid-cols-2 gap-2">
                  <SelectField path={`${path}.roomA`} label="First room" value={rule.roomA} options={options}
                    change={roomA => change({ roomA })} error={issue(`${path}.roomA`)} />
                  <SelectField path={`${path}.roomB`} label="Second room" value={rule.roomB} options={options}
                    change={roomB => change({ roomB })} error={issue(`${path}.roomB`)} />
                  <SelectField path={`${path}.kind`} label="Relationship" value={rule.kind} options={Object.entries(relationshipKinds)}
                    change={kind => change({ kind: kind as DraftRelationship["kind"] })} />
                  <SelectField path={`${path}.strength`} label="Strength" value={rule.strength} options={Object.entries(strengths)}
                    change={strength => change({ strength: strength as DraftRelationship["strength"] })} />
                </div>
                {rule.kind === "shared_wall" && <p className="text-[#5B5B5B]">A door is permitted in the shared wall.</p>}
                <ErrorText path={path} message={issue(path)} />
                <button className={secondary} type="button" onClick={() => update({
                  ...draft, relationships: draft.relationships.filter(item => item.id !== rule.id),
                })}>Remove relationship {index + 1}</button>
              </fieldset>}
            </div>
          );
        })}
      </div>
    </section>
  );
}
