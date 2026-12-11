# F09 · IFC/BIM export

**Milestone:** FYP-I basic handoff / FYP-II completion  
**Status:** Planned.

## Current code map

The [FastAPI route inventory](../../backend/buildgen_api/api.py) currently contains the unavailable-auth compatibility routes. Artifact metadata and an export endpoint remain planned.

## Target user workflow

Export one checked revision as a supported IFC4 model for FYP-I. Display the source revision and expose an authorized download. Verify units and selected dimensions in an independent IFC viewer. IfcOpenShell is the planned exporter.

## Contracts and PostgreSQL

Consume the [plan/revision decision](../progress/decisions/0001-plan-revision-contract.md) and applicable check results. F09 owns export mapping and artifact metadata. Reuse revision and authorization services; define when and how artifact metadata and file storage are committed or cleaned up.

## Acceptance and follow-up

Test geometry-to-IFC mapping, revision binding, access control, exporter failure, and unsupported geometry. Record the viewer, fixture and observed dimensions for the demo artifact.
