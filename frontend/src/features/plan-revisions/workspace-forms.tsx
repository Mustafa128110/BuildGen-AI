import { useState, type FormEvent } from "react";
import { PlanRequestError } from "./client";
import type { BriefInput } from "./contracts";

const input = "block w-full border border-slate-400 bg-white px-2 py-1";
const button = "border border-[#212121]/60 bg-white px-3 py-1.5 hover:bg-blue-50 disabled:opacity-50";

function useSubmit(action: (fields: FormData) => Promise<void>) {
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (pending) return;
    const form = event.currentTarget;
    setPending(true);
    setError("");
    try {
      await action(new FormData(form));
      form.reset();
    } catch (cause) {
      setError(cause instanceof PlanRequestError
        ? cause.body.issues?.map(issue => issue.message).join(" ") || cause.message
        : "The request failed. Try again.");
    } finally {
      setPending(false);
    }
  }
  return { submit, pending, error };
}

export function NamedForm({ label, actionLabel, onCreate }: {
  label: string; actionLabel: string; onCreate: (name: string) => Promise<void>;
}) {
  const { submit, pending, error } = useSubmit(fields => onCreate(String(fields.get("name"))));
  return (
    <form onSubmit={submit} className="grid gap-2">
      <div className="flex items-end gap-2">
        <label className="flex-1">{label}<input className={input} name="name" required maxLength={120} /></label>
        <button className={button} type="submit" disabled={pending}>{actionLabel}</button>
      </div>
      {error && <p role="alert" className="text-red-800">{error}</p>}
    </form>
  );
}

export function BriefForm({ onConfirm }: { onConfirm: (brief: BriefInput) => Promise<void> }) {
  const { submit, pending, error } = useSubmit(fields => onConfirm({
    name: String(fields.get("briefName")),
    text: String(fields.get("briefText")),
    plotWidthMm: Number(fields.get("width")),
    plotDepthMm: Number(fields.get("depth")),
    requiredRoomTypes: String(fields.get("rooms")).split(",").map(room => room.trim()).filter(Boolean),
  }));
  return (
    <form onSubmit={submit} className="grid gap-2">
      <h2 className="font-semibold">Confirm a brief</h2>
      <label>Brief name<input className={input} name="briefName" required maxLength={120} /></label>
      <div className="grid grid-cols-2 gap-2">
        <label>Plot width (mm)<input className={input} type="number" name="width" min={1} max={1000000} required /></label>
        <label>Plot depth (mm)<input className={input} type="number" name="depth" min={1} max={1000000} required /></label>
      </div>
      <label>Required room types (comma separated)<input className={input} name="rooms" placeholder="living, kitchen" /></label>
      <label>Brief notes<textarea className={input} name="briefText" maxLength={4000} rows={2} /></label>
      <button className={button + " justify-self-start"} type="submit" disabled={pending}>Confirm brief version</button>
      {error && <p role="alert" className="text-red-800">{error}</p>}
    </form>
  );
}
