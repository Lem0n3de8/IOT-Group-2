# Component documentation

One folder per component, owned by one person. It holds what that person produces and keeps: design notes,
contracts, decision outcomes, test results, screenshots and pseudocode for the report. Cross-cutting documents
(brief, requirements, architecture, deliverables, workflow) stay one level up in `docs/`.

| Folder | Owner | Code | Scope |
|---|---|---|---|
| [pi/](pi/) | Erikas | [`pi/`](../../pi/) | Database, scoring logic, REST API, Pi hardware and setup |
| [sensors/](sensors/) | Misael | [`sensors/`](../../sensors/) | Arduino, sensors, Comm. A and B |
| [webservices/](webservices/) | Christopher | [`webservices/`](../../webservices/) | Calendar and facilities services, Comm. C and D |
| [ml/](ml/) | Daniel | [`ml/`](../../ml/) | Criteria, regulations, desired profiles, decision model |
| [frontend-user/](frontend-user/) | Charis | [`frontend/user/`](../../frontend/user/) | UI1 for end users |
| [frontend-admin/](frontend-admin/) | Grégoire | [`frontend/admin/`](../../frontend/admin/) | UI2 for administrators, security |

## Rules

- Each folder has a `README.md` with scope, interfaces, contracts, decisions and the material the component
  contributes to the report. Add more files next to it as needed (`hardware.md`, `criteria.md`, `schema.md`).
- A document states what is decided. Open questions are `Decision:` issues; link the issue until it closes, then
  write the answer here.
- A contract between two components lives next to the code that serves it (for example `pi/openapi.yaml`) or, for
  a message schema, in the producer's folder. The component README links to it.
- Images and screenshots go in an `assets/` folder inside the component folder.
- The code folders at the repository root keep a short `README.md` (how to run, stack) and link here for the design.
