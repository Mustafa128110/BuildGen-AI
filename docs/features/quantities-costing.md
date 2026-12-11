# Preliminary quantities and costing

**Milestone:** FYP-II.  
**Status:** existing static quantities presentation. Revision-backed takeoff and costing are planned.

## Current code map

[QuantitiesModal](../../frontend/src/features/drafting/components/QuantitiesModal.tsx) reads [sample items](../../frontend/src/features/drafting/data/items.ts). Rate-set and quantity-report persistence remain planned.

## Target contracts and data

Derive quantities for selected walls, finishes and openings from a specific saved revision. Reuse metric calculations from [F07](F07-measurements.md). Apply a versioned rate set with unit, specification, location, effective date and source. Store report inputs/identity and preserve assumptions, exclusions and unpriced items.

## Acceptance and follow-up

Verify a hand-calculated takeoff fixture, unit conversion, rate-set selection, missing rates and an explicitly partial total. Confirm approved sources, scope and review references before displaying an estimate. The output is for preliminary review.
