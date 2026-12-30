# Component diagram · Current BuildGen runtime

**Status** Current runtime. The signed-in workflow uses PostgreSQL. Qwen chat and ResPlan inference are optional services. See the feature handoffs for their separate verification evidence.

**Print** A4 landscape.

- **Browser SPA, React/Vite.** Renders public and member views. Saved plans links to the project-scoped requirements editor, the exact selected brief, and Studio for a persisted plan head. Studio and the `/cad` alias open canonical revisions via the project client. The Studio SVG uses the Saved plans drawing projection and keeps committed geometry and edit history in the tab. Both views show F03 validation through the same browser request controller.
- **Frontend web server, Express.** Serves assets and HTML, forwards `/api/*` and `/auth/confirm` to FastAPI, and gates member pages through `HEAD /api/auth/session`.
- **FastAPI.** Auth routes issue and revoke sessions. The revision router resolves the account through the auth service, validates brief and geometry JSON, and calls the revision store. F03 validates exact confirmed briefs and canonical revision or working snapshots using the existing owner-scoped paths. The API connects to PostgreSQL as the limited `buildgen_app` role.
- **PostgreSQL.** Stores authentication, projects, confirmed briefs, immutable candidates and immutable revisions on the named volume. A one-shot migration container applies the schema as the administrator before API startup.

Connect browser → Express → FastAPI → PostgreSQL and migration service → PostgreSQL. Connect FastAPI separately to the optional Qwen chat service and the optional ResPlan layout worker. The worker loads a configured model bundle and serves HTTP outside the default Compose stack. Neither model service writes to PostgreSQL. Show denied member requests redirecting to sign-in. The brief confirmation and exact read path is detailed in the [confirmation sequence](../sequences/confirm-brief.md).

[React entry](../../../../frontend/src/main.tsx) · [Frontend server](../../../../frontend/serve.mjs) · [FastAPI routes](../../../../backend/buildgen_api/api.py) · [Compose](../../../../compose.yaml) · [Studio evidence](../../../features/F05-editor.md)

## F06 saved-plan visualization

Inside the React browser boundary, show `useSavedStudio` supplying the active committed `StudioPlanSnapshot` to both the F05 canonical SVG sheet and the F06 scene builder. Connect the F06 scene builder to the lazy-loaded WebGL 2 viewer, with its local orthographic orbit camera, zoom and reset. The snapshot carries a saved revision ID or an unsaved draft token and base revision ID. Preview geometry stays in the SVG sheet until a gesture commits.

Show open and save from the Studio controller through the revision client, Express, FastAPI and PostgreSQL. Label open `GET /api/v1/plans/{id}` and save `POST /api/v1/plans/{id}/revisions`. PostgreSQL stores the canonical revision snapshots and plan head. The scene and camera are browser-local.

[Snapshot controller](../../../../frontend/src/features/studio/use-saved-studio.ts) · [Scene builder](../../../../frontend/src/features/studio/scene-builder.ts) · [Viewer](../../../../frontend/src/features/studio/axo-renderer.ts) · [F06 evidence](../../../features/F06-visualization.md)

## F07 selected-room measurements

Inside the React browser boundary, show the canonical SVG sheet supplying the selected room ID to `useSavedStudio`. The controller resolves that ID against the committed `StudioPlanSnapshot` shared by 2D and 3D. Connect the selected zone to `measureZone`, then connect its derived mm and mm² values through `formatRoomMeasurements` to `SavedInspector`. Imported polygon and multipolygon zones use bounding dimensions and area with holes subtracted. The same inspector renders on desktop and in the mobile Findings drawer with the snapshot's saved revision ID or draft token and base revision ID.

Label this path browser-local. Preview geometry stays in the SVG sheet. Committing an edit, restoring history, or adopting a returned saved revision refreshes the readings. Open and save use the existing revision path above. PostgreSQL stores the canonical geometry and revision identity from which the measurements are derived.

[Selection and snapshot](../../../../frontend/src/features/studio/use-saved-studio.ts) · [Measurement model](../../../../frontend/src/features/studio/model/room-measurements.ts) · [Display formatter](../../../../frontend/src/features/studio/room-measurement-display.ts) · [Inspector](../../../../frontend/src/features/studio/saved-inspector.tsx) · [F07 evidence](../../../features/F07-measurements.md)

## F01 candidate creation

**Generate floor plan** opens Saved plans. **Draft with chat** calls the member design-chat route via Express and stages the returned draft for the same F02 Requirements editor. F02 confirms the brief before F01 generation. The React review uses the F01 controller and typed client through Express to the authenticated FastAPI candidate routes. The candidate provider can use the authored fixture or prompted rectangle path, or call the ResPlan worker and adapt polygon footprints. The fallback catalogue evaluates frozen geometry against the confirmed brief. F01 writes an immutable source. F03 evaluates that source against the exact brief. The designer acknowledges findings and adopts it through Saved plans, then explicitly saves a candidate-linked revision. The revision store owns its source reference and head transaction.

[F01 evidence](../../../features/F01-generation.md) · [F03 evidence](../../../features/F03-validation.md)
