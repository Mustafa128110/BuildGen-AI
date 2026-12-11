# Activity diagram · Brief to adopted plan

**Status:** planned FYP-I demo workflow. The separate Saved plans workspace already supports basic brief confirmation and [revision save/reopen](../sequences/save-revision.md).

**Print:** A4 portrait. Use Designer and BuildGen lanes where space allows.

## Activities and decisions

1. Designer enters requirements and reviews the brief. BuildGen validates the input. Invalid or incomplete fields return to editing.
2. Designer confirms the approved brief. BuildGen attempts generation using that confirmed version.
3. If generation fails or is unavailable, BuildGen tries compatible retrieval and labels the candidate accordingly. If neither path produces a usable candidate, report the failure and allow the designer to review the brief or retry.
4. BuildGen validates the candidate and shows the outcomes with affected elements.
5. Designer reviews the candidate. Rejection leaves the active plan untouched. Approval proceeds through the adoption workflow when the agreed guard allows it.
6. The adopted plan enters the editor. Subsequent editing and saving are covered by [the revision sequence](../sequences/save-revision.md).

Use decision diamonds for valid brief, available candidate, and user approval. The exact adoption guard and recovery rules are open. Mark retrieval visibly so the FYP demo can distinguish the two generation methods.

## Evidence

[Requirements](../../../features/F02-requirements.md) · [Generation](../../../features/F01-generation.md) · [Validation](../../../features/F03-validation.md) · [Editor](../../../features/F05-editor.md)
