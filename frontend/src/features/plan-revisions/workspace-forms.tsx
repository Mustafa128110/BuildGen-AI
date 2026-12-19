import { useState, type FormEvent } from "react";
import { PlanRequestError } from "./client";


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
