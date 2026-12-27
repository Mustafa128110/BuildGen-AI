
# State chart · Plan draft and revision save

**Status** Implemented in the Saved plans workspace.

**Print** A4 landscape.

| State | Events and guards |
| --- | --- |
| No saved revision | Select a confirmed brief and start with an empty plot or example. Create a working snapshot with null base and a draft token for validation. |
| Saved revision | Opening the saved head loads a report using its exact revision ID and linked brief. A committed edit or effective brief change creates a dirty working snapshot with the head as its base. |
| Working draft | Request validation for complete geometry, exact brief, base and optional source. Each new snapshot hides the previous report. Design findings are advisory. |
| Saving | Save the full geometry with expected base, exact brief and optional F01 source. `201` sets the new base and changes the preview to the new saved-revision report. Structural or request errors keep local geometry. `409 stale_revision` preserves local edits and appends no revision. |
| Stale draft | Keep the working report keyed to its existing base. Review latest shows a separate comparison report with its own revision and brief. Confirming discard reloads the new head. |
| Adopted recovery | Reopen the scoped candidate and validate the recovered working snapshot with its stored base. If stale, compare the latest and explicitly apply the complete adopted geometry against that head. Validate the new base before displaying the replacement report. Saving remains separate. |
| History comparison | Opens exact selected revision and its linked brief independently of the active selector and working base. Switching comparison hides the earlier report. |

Candidate adoption supplies the exact source brief and the explicitly reviewed save base. Its original base stays in candidate provenance. A second intervening write returns a further stale conflict. An independent validation request failure offers retry without rolling back a save.

[Editor](../../../../frontend/src/features/plan-revisions/plan-editor.tsx) · [Revision and F03 evidence](../../../features/F03-validation.md)
