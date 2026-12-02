# Documentation index

| Document | Scope | Owner |
|---|---|---|
| [project-brief.md](project-brief.md) | The course brief merged with the lecturer's annotations: architecture zones, tasks T1-T6, team roles | whole team |
| [requirements.md](requirements.md) | Scenario, stakeholders, user stories, story map, functional and non-functional requirements, use cases, traceability to components | whole team |
| [data-flow.md](data-flow.md) | Who gives what to whom, who initiates, format, frequency, failure behaviour | whole team |
| [architecture.md](architecture.md) | Quality attributes, patterns, 4+1 views, decision log | whole team |
| [deliverables.md](deliverables.md) | What the report and the pitch must contain, and the dates | whole team |
| [workflow.md](workflow.md) | Branches, pull requests, project board, definition of done | whole team |
| [components/](components/README.md) | One folder per component and owner: scope, interfaces, contracts, decisions, report material | each owner |

Cross-cutting documents live here. Anything that belongs to one person's component (design notes, contracts,
decision outcomes, screenshots) goes in [components/](components/README.md). Add a row for a new global document.

## Policy

- `docs/` holds permanent, clean documentation only: what the system is and how it is built.
- Drafts, plans, notes and checklists stay out of git (`.docs/`, local and ignored).
- Open questions never live in documents. They are GitHub issues with the title prefix `Decision:`. A document states
  only what is decided; when a decision issue is closed, its answer is written into the right document.

## Diagrams

Diagram sources are in `diagrams/` (PlantUML, plus one Python script for the story map); images are generated
into `assets/` with `scripts/build-diagrams.sh`. Change the source, rebuild, commit both.
