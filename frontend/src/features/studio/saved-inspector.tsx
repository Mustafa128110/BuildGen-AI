import { PlanPreview, ValidationFindings } from "@/features/plan-revisions/studio-api";
import { measureRoom } from "./model/room-measurements";
import { formatRoomMeasurements } from "./room-measurement-display";
import type { SavedStudio } from "./use-saved-studio";

const action = "border border-[#212121]/30 bg-[#FDF8F0] px-2 py-1 hover:bg-white disabled:opacity-50";

export function SavedInspector({ editor }: { editor: SavedStudio }) {
  const { snapshot, load, head, selectedRoom, conflict, readingLatest, comparison, error } = editor;
  if (!snapshot || !head || load?.status !== "ready") return null;
  const measurements = selectedRoom && formatRoomMeasurements(measureRoom(selectedRoom.polygon));
  return (
    <div className="flex-1 min-h-0 overflow-y-auto p-3.5 space-y-4 text-xs text-[#212121]">
      <section className="space-y-1 break-words" aria-label="Plan inspector">
        <h2 className="font-mono font-bold uppercase">Inspector</h2>
        <p>{load.projectName} / {load.plan.name}</p>
        <p>Project {snapshot.projectId}</p>
        <p>Plan {snapshot.planId}</p>
        <p>{snapshot.kind === "draft" ? `Draft based on revision ${head.revisionNumber}` : `Revision ${head.revisionNumber}`} · {head.id}</p>
        {snapshot.kind === "draft" && <p>Draft token {snapshot.draftToken}</p>}
        {snapshot.candidateId && <p>Candidate {snapshot.candidateId}</p>}
        <p>{selectedRoom ? `${selectedRoom.type} · ${selectedRoom.id}` : "Select a room to inspect it."}</p>
        {measurements && <>
          <p>Width: {measurements.width}</p>
          <p>Depth: {measurements.depth}</p>
          <p>Floor area: {measurements.area}</p>
        </>}
      </section>
      {conflict && <section className="space-y-2 border border-red-700 bg-red-50 p-2 text-red-900">
        <p role="alert">A newer revision was saved. Your edits are still here.</p>
        <div className="flex flex-wrap gap-2">
          <button type="button" className={action} disabled={readingLatest} onClick={() => void editor.review()}>
            {readingLatest ? "Opening latest revision…" : "Review latest revision"}
          </button>
          <button type="button" className={action} disabled={readingLatest} onClick={editor.discard}>
            Discard draft and reopen latest
          </button>
        </div>
        <p>Compare the two versions before discarding the draft, then reapply your edits on the latest revision.</p>
      </section>}
      {conflict && error && <p role="alert" className="text-red-800">{error}</p>}
      <section className="space-y-2">
        <h2 className="font-mono font-bold uppercase">Findings</h2>
        <ValidationFindings validation={editor.validation} briefVersionId={snapshot.briefVersionId}
          label={editor.dirty ? "Working draft" : `Saved revision ${head.revisionNumber}`} />
      </section>
      {comparison && <section aria-label="Latest revision comparison" className="space-y-2 border-t border-[#212121]/25 pt-3">
        <h2 className="font-mono font-bold">Latest revision {comparison.revisionNumber} · Read-only comparison</h2>
        <p className="break-words">Revision {comparison.id}</p>
        <PlanPreview geometry={comparison.geometry} label="Comparison revision geometry" />
        <ValidationFindings validation={editor.comparisonValidation} briefVersionId={comparison.briefVersionId}
          label={`Compared revision ${comparison.revisionNumber}`} />
      </section>}
    </div>
  );
}
