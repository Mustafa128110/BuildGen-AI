# Activity diagram · Brief to adopted plan

**Status:** F02 brief activities are implemented. Saved plans supports explicit example or empty-plot starts and revision save/reopen. Candidate generation, full validation and adoption remain planned. See the [handoff](../../../features/F02-requirements.md) for acceptance evidence.

**Print:** A4 portrait. Use Designer and BuildGen lanes where space allows.

## Brief activities

1. The designer opens an owned project through Studio or Saved plans. If none exists, Saved plans provides project creation.
2. The designer enters a name, optional notes, plot dimensions, room instances and optional bounds and relationships. After a reload, the same account and project in the same tab can resume an unconfirmed draft in the editor.
3. **Review brief** checks fields and relationships. Invalid input returns to the affected fields. Valid input opens a read-only summary, with a transition back to editing.
4. **Confirm version** sends the reviewed payload. Success displays the returned immutable version ID and confirmation time. Failure preserves input and allows retry. A retry of the same operation can recover the server-returned version after a lost response.
5. The designer may reopen any exact confirmed version and choose **Revise this brief**. The editable copy retains carried room IDs. Cancel reopens the source. Review and explicit confirmation append another version.
6. In Saved plans, a reopened plan initially selects the brief linked from its head. The designer may explicitly select another confirmed brief from that project for the next revision.

## Planned downstream activities

1. BuildGen uses the selected structured brief to attempt generation. Its planned fallback finds a compatible, labelled retrieval candidate. Report a recoverable failure if neither yields a usable candidate.
2. BuildGen validates the candidate and shows outcomes with affected elements. The designer reviews the candidate and explicitly approves adoption if the agreed guard allows it.
3. The adopted plan enters the editor. Subsequent saves follow the [revision sequence](../sequences/save-revision.md).

[Brief confirmation sequence](../sequences/confirm-brief.md) · [Generation](../../../features/F01-generation.md) · [Validation](../../../features/F03-validation.md) · [Editor](../../../features/F05-editor.md)
