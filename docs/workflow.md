# Team Workflow

Adapted from the workflow used in the Software Engineering 1 project, scaled down for a six-person course project.
Dates: [deliverables.md](deliverables.md).

## Project board

GitHub Project: https://github.com/users/Lem0n3de8/projects/12

Every piece of work is an issue on the board with these fields:

| Field | Values |
|---|---|
| Status | Backlog, Ready, In progress, In review, Done |
| Stage | MVP (end-to-end data flow), Release I (ranking, both APIs, both UIs), Final (login, booking and other extensions, security, report, presentation) |
| Kind | Story, Task, Decision, Process, Milestone (roadmap marker) |
| Priority | P0, P1, P2 |

Set Kind and Stage when creating an issue. Keep the backlog small: add an issue only when no existing one covers the
work. Use the *Decision* kind for open choices and write the outcome into `docs/` when the issue is closed.
Move your card when you start and when you open the pull request, and close the issue when it is merged
(`Closes #n` in the pull request does it).

## Branches and pull requests

- `main` is protected: no direct push, force-push or deletion. Every change arrives by pull request.
- `main` always stays in a working state: **do not merge a pull request whose CI is red.** CI runs for changes under
  `pi/`, `ml/`, `sensors/`, `webservices/` and `frontend/`, not for documentation.
- Work happens on short-lived branches cut from `main`, named
  `<type>/<component>-<topic>`, e.g. `feature/pi-rest-api`, `docs/protocols`.
- One concern per pull request, linked to its issue (`Closes #12`). One teammate reviews.
- An interface change (message format, REST contract, database schema) needs a reviewer from the other side of the
  boundary: the Pi owner with the sensor owner for Comm. B, with the web-service owner for Comm. C/D, and with
  the frontend owners for the REST API.
- Small commits, imperative subject line.
- Do not stack a branch on another open branch if you can avoid it: deleting the base closes the stacked pull request.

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
