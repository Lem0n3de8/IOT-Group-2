# UI1: user frontend

**Owner:** Charis

End-user interface: preferences with the Saaty scale, desired-profile adjustment, ranking and scores, Swagger documentation as a second tab.

Design, contracts and decisions: [docs/components/frontend-user/](../../docs/components/frontend-user/README.md).

## Interfaces

- Calls REST API 2 (and API 1 where needed) on the Raspberry Pi ([pi/](../../pi/))

## Stack

React 19 + TypeScript + Vite, Node 22 ([#10](https://github.com/Lem0n3de8/IOT-Group-2/issues/10)). ESLint and Prettier
for lint and format. API types are generated from [`pi/openapi.yaml`](../../pi/openapi.yaml) with `openapi-typescript`.

## Run

Start the Pi service in demo mode first (see [pi/README.md](../../pi/README.md)):

```bash
cd pi && . .venv/bin/activate
PI_SIMULATOR=1 uvicorn app.main:create_app --factory
```

Then, in a second terminal:

```bash
cd frontend/user
npm install
npm run dev        # http://localhost:5173
```

The dev server forwards `/api` to the Pi at `http://localhost:8000`, so the browser only talks to one origin. To use a
Pi elsewhere, copy `.env.example` to `.env` and set `PI_URL`.

| Command                           | What it does                                                     |
| --------------------------------- | ---------------------------------------------------------------- |
| `npm run dev`                     | Development server with hot reload                               |
| `npm run build`                   | Type check and build static files into `dist/`                   |
| `npm run lint`                    | ESLint                                                           |
| `npm test`                        | Unit tests (Vitest) for the preferences and query building       |
| `npm run format` / `format:check` | Prettier                                                         |
| `npm run gen:api`                 | Regenerate `src/api/schema.d.ts` after `pi/openapi.yaml` changes |

## Layout

```
src/
  api/          client.ts (typed calls to the Pi), schema.d.ts (generated, do not edit)
  ranking/      preferences.ts: needs, ratings, Saaty comparisons, profiles, presets -> REST API 2 query (tested)
  hooks/        data loading, debounced ranking requests, refresh
  components/   preferences form, ranking results, profile chart, room card, API docs
  pages/        one per tab: Find a room, Rooms now, API docs
  labels.ts     words shown for the API's codes; format.ts: Luxembourg time (NFR14)
```

## Screens

Tabs are in the URL hash (`#/find`, `#/rooms`, `#/api`).

- **Find a room** (#37, #39). The ranking appears at once with the defaults and follows every change, without a
  submit button (NFR6). On a phone the ranking comes first; on a wide screen it stays in view while scrolling.
  - Preferences: presets "Balanced", "Lecture", "Quiet study" (placeholders until #47 and #105); facilities
    (collected from the rooms' facility lists), minimum seats, accessible; time window and slot length.
  - Importance: one simple rating per criterion (1 to 5), turned into consistent Saaty comparisons. Under
    "Advanced", one Saaty slider per pair (all 10 are sent once one is set). The weights returned by the Pi are
    shown live, with a warning when `consistencyRatio` is above 0.1 and "Set all equal".
  - Desired conditions: a, b, c, d per criterion with a small chart. Temperature is shown; the others are behind
    "Show more". An unordered profile is flagged and not sent.
  - Results: rank, score, the first free slot in Luxembourg time, current readings coloured by how well they fit,
    "Why this score" (value, fit, weight and points per criterion, adding up to the score), stale and missing
    data, the filter that removed every room when none fits (`emptyReason`), and the rooms left out with their
    reasons (`excluded`).
- **Rooms now**: one card per room with its latest readings, refreshed every 30 s.
- **API docs**: Swagger UI of both APIs from the Pi's `/openapi.json`, loaded only when the tab is opened.

Nothing is sent for settings left at their default. Screenshots: `docs/components/frontend-user/assets/ui1-*.png`.
Figures show simulated values (NFR18).
