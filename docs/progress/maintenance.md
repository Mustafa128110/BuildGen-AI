# Shared maintenance record

Do not add comments to source code. Use clear names and straightforward code. Preserve required tooling directives and license notices. Explain feature changes in the relevant [feature record](../features/index.md), and record fixes with no single feature owner here.

For each entry record the issue or change, a short explanation of the solution and why it works, the relevant file paths and symbols, and the verification result. Link an issue, test, commit, or PR when available. If a feature handoff needs the context, link to the entry from that handoff.

## Progress records and dependency handoff

Moved the maintenance policy and plan decision into the progress folder and routed the [repository instructions](../../AGENTS.md) through the overview, decisions, and code map. Agents now document infrastructure dependency changes and update only the affected diagram contexts. Verified relative Markdown links after the move.

## Git exclusions for local data and generated files

The [root ignore rules](../../.gitignore) exclude local credentials, database backups, raw and processed datasets, generated model files, and workstation artifacts. The setup scratch file and local scripts are scoped so shared scripts stay publishable. Verified the rules against 12 local paths and 13 publishable paths, including migrations, environment examples, and test fixtures.
