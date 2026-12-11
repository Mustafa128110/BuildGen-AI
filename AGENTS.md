# BuildGen repository instructions

## Branch and release workflow

- Start each feature or shared foundation change on its own `feature/<name>` branch from the latest `origin/dev`. Verify the current branch and working-tree status before editing. Keep unrelated work out of the feature branch.
- Open a pull request from the feature branch into `dev`. Include acceptance evidence and the documentation handoff. Use a merge commit. After the PR is merged and the feature branch tip is contained in `dev`, delete the remote and local feature branches.
- Promote tested milestones through a separate `dev` → `main` pull request using a merge commit. Keep `dev` and `main` as permanent branches. Do not push changes directly to either branch after the initial `dev` baseline push or force-push shared branches. Leave commits, pushes, merges, and branch deletion to the user unless they explicitly authorize the action.

## Start a feature chat

1. Read [project context](docs/project-context.md), [architecture](docs/architecture.md), and the [progress overview](docs/progress/README.md). Use the [feature index](docs/features/index.md) to open the assigned feature record and its linked decisions.
2. Use the user's feature brief or approved SRS as acceptance authority. Confirm the scope, prerequisite contracts, and expected behavior before changing them. Follow the handoff's code map to verify the relevant implementation.
3. Before feature implementation, agree with the user on the exact diagram-context paths to create or update. List each path, its action, and why the feature affects it. Record the approved list, or an explicit agreement that no diagram changes are needed, in the feature handoff. An approved brief may already supply this agreement.
4. If evidence differs from the plan, label the gap and continue with the approved scope. Record missing decisions and proposed refinements in the feature record. A feature chat starts from its checkout and assigned brief. The brief should link or attach external references that are not in the repository.

## Deliver a complete feature

- Implement and verify the assigned behavior end to end. Start at the normal React entry point and follow it through the versioned FastAPI contract, domain behavior, and PostgreSQL persistence or the existing data it consumes. Cover UI feedback and failure paths. Use actionable user-facing error text and keep diagnostics in server logs. Preserve existing behavior outside the requested scope.
- For persistent changes, add or update a versioned migration. Record affected tables, keys, constraints, access rules, and how existing data is handled. For derived views or transient actions, reuse the existing data contract and record why the feature needs no new table.
- Put each business or geometry rule in its owning feature. Reuse existing logic and shared contracts first. Share code when the same rule has more than one consumer. Keep separate rules separate even if their current implementations look similar.
- Keep rendering, domain rules, and persistence separate. Import another feature through its public contract or use case. The application workflow coordinates multiple features. Use interfaces where a boundary has interchangeable implementations or needs a test substitute.
- Explain why each new or changed contract exists, who owns it, who consumes it, and how it handles errors and versioning. Follow the [architecture boundary rules](docs/architecture.md).
- Follow the [source-comment and maintenance policy](docs/progress/maintenance.md). Keep rule implementations and dependency declarations in their owning modules.
- When a feature changes dependencies, update the owning manifest and lockfile where applicable. Change Dockerfiles for runtime or OS packages and Compose for service, environment or volume changes. Verify the relevant build and run path with those changes.

## Complete the handoff

1. Verify feature-specific rules, the HTTP and storage behavior when applicable, and the user-visible workflow through its normal entry point. See the [test guide](tests/README.md). Record exact commands and results, including anything unverified.
2. Update the assigned [feature record](docs/features/index.md) using the [handoff format](docs/features/_handoff.md). Record shared fixes in [maintenance](docs/progress/maintenance.md), architecture decisions and their rationale in [decisions](docs/progress/decisions.md), and changed system entry points in the [code map](docs/progress/codebase.md). Update the [progress overview](docs/progress/README.md) when milestone status changes. Keep one copy of each explanation and link to it.
3. Update only the approved [diagram context files](docs/diagrams/index.md) from implemented code, migrations, and fixtures. If findings call for a different or additional file, including the diagram index, explain why and wait for the user's approval before changing it. Keep each prompt self-contained and mark planned versus verified behavior. PlantUML and SVG generation belong in the separate diagram chats. Document scope changes and unresolved issues in the handoff.
