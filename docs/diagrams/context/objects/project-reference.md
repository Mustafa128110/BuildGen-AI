# Object diagram · Studio sample project reference

**Status:** implemented fixture, in-memory only. The purpose of this small diagram is to demonstrate instance values and a lookup. Use a separate persisted revision fixture when the revision workflow is implemented.  
**Print:** A4 portrait.

## Instances and link

- `catalogue : Record<string, ProjectReference>` is the sample project catalogue.
- Its entry with key `villa-sognate` has `name = "Villa Sognate"` and `code = "VS-049"`.
- `workspaceReference : ProjectReference` is the independent copy returned by `resolveProjectReference("villa-sognate")`. It carries the same name and code. The test mutates a returned copy and verifies that the next resolution still returns `"Villa Sognate"`.

Show the catalogue entry and the resulting object as instances. Label the lookup key and copy operation. Neither instance is a saved project row or plan revision.

## Evidence

[ProjectReference and sample catalogue](../../../../frontend/src/shared/contracts/project.ts) · [Project handoff test](../../../../tests/shared/unit/project-contract.test.mjs)
