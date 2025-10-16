# Repository Guidelines

## Project Structure & Module Organization
- `docs/` is the single source of truth; keep narrative, process, and technical assets aligned with their numbered domain folders (`01-product` … `07-project`).
- Place BPMN workflows in `docs/02-process/workflow-bpmn/`, RPA and automation playbooks under `docs/05-automation/`, and architecture artifacts (PlantUML, SQL schemas, integration notes) inside `docs/03-architecture/`.
- Release collateral (runbooks, change notes, testing strategies) lives in `docs/06-delivery/`; update the relevant subsection instead of duplicating content elsewhere.

## Build, Test, and Development Commands
- `npx markdownlint "docs/**/*.md"` — run before opening a PR to keep Markdown formatting consistent (install globally or use `npm exec`).
- `plantuml -checkonly docs/03-architecture/sequence-diagrams/*.puml docs/03-architecture/data-model/*.puml` — validates PlantUML diagrams referenced in architecture docs.
- `camunda-bpmn-lint docs/02-process/workflow-bpmn/tender_lifecycle.bpmn` — ensures BPMN models still conform to modeling rules prior to publishing revisions.

## Coding Style & Naming Conventions
- Follow concise, action-focused prose; prefer ordered lists for workflows and numbered section prefixes already in place.
- Keep filenames lowercase with hyphens, maintain the two-digit directory prefixes, and mirror existing naming like `rpa/platform_playbooks/<platform>.md`.
- Embed commands and config keys in backticks, add callout blocks only when summarizing escalation paths or SLAs.

## Testing Guidelines
- When documenting new functionality, extend the relevant scenarios in `docs/06-delivery/testing/strategy.md` and note required unit/integration/E2E coverage.
- Reference sandbox data or fixtures the product team should use, and document any manual verification steps so RPA and compliance checks remain reproducible.

## Commit & Pull Request Guidelines
- Follow Conventional Commits (`feat:`, `docs:`, `fix:`) as seen in `git log`; scope optional but encouraged for folder names (e.g., `docs(process): update sla playbook`).
- Each PR must describe the intent, list impacted documents, and link supporting issues or roadmap items; attach screenshots for diagram diffs or mention validation command outputs.
- Respect the docs owner review rule from `docs/README.md`, and update `docs/06-delivery/release-notes/CHANGELOG.md` whenever a change affects delivery procedures or production behavior.

## Security & Compliance Tips
- Reconfirm updates against `docs/04-security-compliance/` (RBAC, privacy, audit logging) before merging; flag deviations explicitly in the PR summary.
- Never commit real credentials or platform artifacts—use the redaction templates in `docs/05-automation/document-templates/` when sharing examples.
