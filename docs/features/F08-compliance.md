# F08 · Building-rule compliance checking

**Milestone:** FYP-I sample-rule preview / FYP-II completion  
**Status:** Planned.

## Current code map

[Sample checks](../../frontend/src/features/drafting/data/checks.ts) support existing drafting presentation. They do not establish which Karachi building rules apply.

## Target user workflow

Evaluate one configurable, labelled example rule for FYP-I. Show rule identity/version, outcome, measured value and threshold when available. Add verified jurisdiction, plot category, exceptions and reviewer evidence before presenting full local rule coverage.

## Contracts and PostgreSQL

F08 owns rule applicability and thresholds. Consume F07/shared metric measurements and the plan/revision identity. Reuse validation evidence where compatible while preserving a distinct rule-set version. Review report and rule-set storage needs before writing the standalone PostgreSQL migration.

## Acceptance and follow-up

Test a passing case, a failing case, the boundary value, and inapplicable or unknown input. Keep the demo label in the UI and the source/version evidence in the feature record.
