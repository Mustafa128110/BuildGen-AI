
import type { ValidationState } from "./validation-request";

function FindingsList({ findings }: {
  findings: Extract<ValidationState, { status: "ready" }>["report"]["findings"];
}) {
  return (
    <ul className="list-disc pl-5">
      {findings.map(item => (
        <li key={`${item.checkId}:${item.subjectKey}`}>
          <strong>{item.applicability === "applicable" ? item.outcome : item.applicability}</strong> · {item.message}
          {item.strength && ` · ${item.strength}`}
          {item.threshold && item.unit && item.measuredValue !== null
            && (item.threshold.min !== undefined || item.threshold.max !== undefined)
            && ` · Bounds ${Object.entries(item.threshold).map(([key, value]) => `${key} ${value.toLocaleString()}`).join(", ")} ${item.unit}`}
          {item.evidenceIds.length > 0 && ` · Evidence ${item.evidenceIds.join(", ")}`}
        </li>
      ))}
    </ul>
  );
}

export function ValidationFindings({ validation, label, briefVersionId }: {
  validation: { state: ValidationState; retry: () => void };
  label: string;
  briefVersionId: string;
}) {
  const { state, retry } = validation;
  const report = state.status === "ready" ? state.report : null;
  const attention = report?.findings.filter(item => item.applicability === "applicable" && item.outcome !== "pass") ?? [];
  const other = report?.findings.filter(item => item.applicability !== "applicable" || item.outcome === "pass") ?? [];
  return (
    <div className="grid min-w-0 gap-2 break-words" aria-label={`Validation for ${label}`}>
      {briefVersionId && <p className="break-all">{label} · Brief version {briefVersionId}</p>}
      {state.status === "checking" && <p role="status">Checking validation…</p>}
      {state.status === "unavailable" && <p role="status">Select a confirmed brief version to see validation findings.</p>}
      {state.status === "error" && <>
        <p role="alert" className="text-red-800">Validation unavailable. {state.message}</p>
        <button type="button" className="w-fit border border-slate-500 bg-white px-3 py-1.5 hover:bg-blue-50"
          onClick={retry}>Retry validation</button>
      </>}
      {report && <>
        <p role="status" className="font-semibold">
          Validation · {report.totals.pass} pass · {report.totals.fail} fail · {report.totals.unknown} unknown
        </p>
        {attention.length > 0 && <div className="text-amber-900"><FindingsList findings={attention} /></div>}
        {other.length > 0 && <details>
          <summary>All other checks · Validator {report.validatorVersion}</summary>
          <FindingsList findings={other} />
        </details>}
      </>}
    </div>
  );
}
