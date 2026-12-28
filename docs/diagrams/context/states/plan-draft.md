# State chart · Plan draft and revision save

**Status** Implemented in Saved plans and in the saved-plan Studio sheet.

**Print** A4 landscape.

| State | Events and guards |
| --- | --- |
| No saved revision | Start with a confirmed brief in Saved plans. A new working snapshot has a null base and a draft token. Studio opens a plan once it has a saved head. |
| Saved revision | Opening the plan loads its current head and requests F03 findings by revision ID. A valid committed edit creates a dirty working snapshot with the saved head as its base. |
| Studio gesture preview | Capture the original geometry, pointer and inverse sheet transform. Preview the total snapped displacement. A valid nonzero pointer-up commits one snapshot. Cancellation, rejection and zero displacement return to the original geometry and history. Preview keeps findings keyed to the committed snapshot. |
| Working draft | Undo and redo restore whole snapshots. A new commit after undo drops redo. When geometry equals the saved head, return to the saved revision and its report. Camera and selection stay outside history. Warn before leaving a dirty page. |
| Validating | Request validation for committed geometry, exact brief, base, draft token and optional source. A changed subject hides the previous report. Ignore late responses and retry the same captured request. Design findings are advisory. |
| Saving | Capture the full geometry, expected base, exact brief and optional candidate. Studio blocks edits while the request is pending. A `201` sets the new head, resets Studio history and requests findings for the saved revision. Request or structural errors preserve local work. |
| Stale draft | A `409 stale_revision` appends no row. Preserve the local geometry, base and history, and block a repeat save. Review latest loads a read-only comparison with its own revision and brief. Cancelling navigation or discard leaves the draft and history intact. Confirming discard reloads the current head and allows the designer to reapply edits. |
| Saved plans adopted recovery | Reopen the scoped candidate and validate the recovered snapshot against its stored base. When stale, compare latest and explicitly apply the adopted geometry against the reviewed head. Saving remains separate. |
| History comparison | The comparison uses the selected revision and linked brief independently of the working snapshot. Switching comparison hides the earlier comparison report. |

[Studio controller](../../../../frontend/src/features/studio/use-saved-studio.ts) · [Gesture preview](../../../../frontend/src/features/studio/canonical-sheet.tsx) · [Saved plans editor](../../../../frontend/src/features/plan-revisions/plan-editor.tsx) · [F05 evidence](../../../features/F05-editor.md)
