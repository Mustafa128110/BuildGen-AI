# State chart · Plan draft and revision save

**Status:** implemented in the Saved plans workspace.

**Print:** A4 landscape.

| State | Events and guards |
| --- | --- |
| No saved revision | Selecting a confirmed brief and starting an empty plot or example creates an unsaved draft with null base. |
| Saved draft revision | Opening a saved plan loads its head. Applying an edit or selecting a different brief creates a dirty working draft with that head as its base. |
| Unsaved draft | Save is available with a confirmed brief and geometry. Sending the request enters saving. |
| Saving | `201` sets the new base and returns to saved, even with draft warnings. Request or structural errors return to the unsaved state with the local copy retained. `409 stale_revision` enters stale draft. |
| Stale draft | The working draft remains visible and Save is blocked. Review latest loads a separate comparison. Declining discard stays stale. Confirming discard reloads the latest head as a saved draft revision. |

History preview is read-only and can be shown alongside the working or saved geometry. It does not change the base ID.

[Editor state and controls](../../../../frontend/src/features/plan-revisions/plan-editor.tsx) · [Two-tab browser test](../../../../tests/plan-revisions/postgres/browser.test.mjs)
