# 0001 · Canonical plan and revision contract

**Status:** agreed direction. Schema details and persistence design are open until the foundation or first consuming feature chat.

## Direction

Use one versioned metric plan representation for the plot, room polygons, walls, openings, adjacency requirements, and stable element IDs. Keep view coordinates and camera state in their respective presentations. Transform from the shared representation at each renderer boundary.

- A confirmed brief is the generation input and supplies the associated requirements version.
- Candidate and repair proposals carry provenance and the appropriate base identity. User approval is explicit before adoption.
- Saved revisions are immutable. Saving from an older base must leave the current revision intact and report a recoverable conflict. Verify concurrent save behavior in PostgreSQL.
- Derived results identify the saved revision or draft geometry they consumed. Pending edits must not be presented as an already saved result.

## Evidence and decisions to complete

The [drafting model](../../../frontend/src/features/drafting/model/types.ts) describes existing UI types. The active checkout has no canonical schema or revision migrations. Define and test these with the standalone PostgreSQL connection after the contract is approved.

The first implementation must record the authoritative schema location, coordinate origin and axes, canonical units and rounding, geometric tolerance, stable ID lifecycle, empty or partial input rules, and a representative fixture. Also specify the transaction boundary and public conflict/error contract that keep revision writes safe. Consumers should use that schema or fixtures that verify compatibility across Python and TypeScript.

Separate research thresholds, regulatory limits, and renderer scale from geometry tolerance. Approve a change here when a consumer needs new shared data or semantics. Link the implemented schema, migration, and verification from this decision once available.
