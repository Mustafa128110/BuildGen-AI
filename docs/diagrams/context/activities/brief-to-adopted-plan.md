
# Activity diagram · Brief to adopted plan

**Status** F02 confirmation, F01 generation and F03 inline validation are implemented in Saved plans.

**Print** A4 portrait.

1. In Studio, choose **Generate floor plan** to open Saved plans, then select or create an owned project and choose a plan. Alternatively choose **Draft with chat**, describe the brief, and select **Open brief in Requirements**. A chat suggestion arrives as an unconfirmed draft. The structured route is available when chat is unavailable.
2. Open F02 and enter the fields or resume the chat draft. Choose **Review brief**, then explicitly choose **Confirm version**. For changes, revise the existing brief and confirm a new version. Return to Saved plans.
3. Select the exact brief version and request a candidate. Resolve unsupported inputs in Requirements or retry temporary failures.
4. The provider branch adapts rectangle output or ResPlan room and entrance footprints according to the configured provider. The fallback branch evaluates the authored catalogue with exact plot and room mix, room bounds and modeled mandatory relationships. If neither succeeds, choose retry, another version, or a manual draft.
5. Open the immutable candidate and automatically validate against its exact brief. Review current findings and provenance. Commit a room, wall or opening edit to validate the edited snapshot with a new draft token. A temporary report failure offers retry.
6. Reject, retry with replacement confirmation, or acknowledge the current findings and choose adoption. If the saved head advanced, compare that revision and its linked brief independently. Renew acknowledgement and explicitly apply the layout against the reviewed head. Confirm replacement of a dirty draft when needed.
7. The adopted working snapshot automatically validates with the exact source brief and selected save base. Choose Save draft separately. A successful save opens a revision report. A stale save keeps the working snapshot and offers comparison and recovery.
8. Refresh or open history to recompute a report for the exact saved geometry and linked brief. The candidate source remains available as provenance.

The browser fixture generates a courtyard candidate, moves a room 1 mm outside its plot, acknowledges the revised findings, adopts and saves. PostgreSQL retains the source and stores the edited geometry separately. The comparison shows an earlier two-room revision against its own confirmed brief.

[F02 confirmation](../../../features/F02-requirements.md) · [F01 generation](../../../features/F01-generation.md) · [F03 verification](../../../features/F03-validation.md)
