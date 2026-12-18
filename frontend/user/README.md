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
| `npm run format` / `format:check` | Prettier                                                         |
| `npm run gen:api`                 | Regenerate `src/api/schema.d.ts` after `pi/openapi.yaml` changes |

## Layout

```
src/
  api/          client.ts (typed calls to the Pi), schema.d.ts (generated, do not edit)
  hooks/        data loading and refresh
  components/   UI pieces
```

## Screens so far

- **Rooms right now:** one card per room with its latest readings (`GET /api/v1/rooms`, then
  `/rooms/{id}/readings/latest`), refreshed every 30 s. Stale sensors are marked; if the Pi is unreachable, a banner
  says so and the last values stay on screen. Screenshots: `docs/components/frontend-user/assets/ui1-room-cards-*.png`.
