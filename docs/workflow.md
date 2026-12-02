# Team Workflow

Adapted from the workflow used in the Software Engineering 1 project. Scaled down for a six-person
course project with a mid-January deadline.

## Project board

GitHub Project: https://github.com/users/erikonis/projects/3

Every piece of work is an issue on the board with these fields:

| Field | Values |
|---|---|
| Status | Pre-relevant, Backlog, Ready, In Progress, Review, Done |
| Stage | MVP (end-to-end data flow), Release I (ranking, both APIs, both UIs), Final (security, report, presentation) |
| Kind | Story, Task, Mismatch, Blocker, Process, Decision |
| Priority | High, Medium, Low |

Set Kind and Stage when creating an issue. Use the *Decision* kind for open choices (protocols, database,
criteria); write the outcome into `docs/` when the issue is closed.

## Branches and pull requests

- `main` always stays in a working state. Work happens on short-lived branches cut from `main`, named
  `<type>/<component>-<topic>`, e.g. `feature/pi-rest-api`, `docs/protocols`.
- One concern per pull request, linked to its issue (`Closes #12`). One teammate reviews.
- An interface change (message format, REST contract, database schema) needs a reviewer from the other side of the
  boundary: the Pi owner with the sensor owner for Comm. B, with the web-service owner for Comm. C/D, and with
  the frontend owners for the REST API.
- Small commits, imperative subject line.

## Definition of Done

1. It does what the issue says and was tested (on the Pi, or against a simulator if the hardware is elsewhere).
2. A teammate reviewed the pull request.
3. The matching document in `docs/` is updated, including interface contracts.
4. It runs from a clean checkout following the documented steps.
5. Any known problem that is not fixed is its own issue.

## Documentation

- `docs/` holds only clean, structured documentation.
- `.docs/` is local and gitignored: temporary or unstructured material, never committed.
- The final report needs the architecture choices with justification, screenshots of each requirement working,
  and the team organisation (who did what, milestones, Gantt real vs. planned). Keep the board history and
  milestone dates so the Gantt can be reconstructed.
