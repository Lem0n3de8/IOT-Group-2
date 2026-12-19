# UI2: admin frontend and security

**Owner:** Grégoire

Administrator dashboard: sensor status, plots of the readings over time with disconnection periods, room facilities and
bookings. Login and API security (JWT, decision [#7](https://github.com/Lem0n3de8/IOT-Group-2/issues/7)).

Design, contracts and decisions: [docs/components/frontend-admin/](../../docs/components/frontend-admin/README.md).

## Interfaces

- Reads REST API 1 from the Raspberry Pi ([pi/](../../pi/)): rooms, sensor status, readings history, gaps, facilities,
  events. Contract: [`pi/openapi.yaml`](../../pi/openapi.yaml).
- Logs in through `POST /api/v1/auth/login` and sends the token as `Authorization: Bearer` (#7, #45).

## Stack

React 19 + TypeScript 5.9 + Vite, Node 22, the same setup as UI1 ([#10](https://github.com/Lem0n3de8/IOT-Group-2/issues/10)).
Apache ECharts for the plots. ESLint and Prettier for lint and format. API types are generated from
[`pi/openapi.yaml`](../../pi/openapi.yaml) with `openapi-typescript`.

## Run

Start the Pi service in demo mode first (see [pi/README.md](../../pi/README.md)):

```bash
cd pi && . .venv/bin/activate
PI_SIMULATOR=1 uvicorn app.main:create_app --factory
```

Then, in a second terminal:

```bash
cd frontend/admin
npm install
npm run dev        # http://localhost:5174
```

The dev server forwards `/api` to the Pi at `http://localhost:8000`, so the browser only talks to one origin. To use a
Pi elsewhere, set `PI_URL` when starting the dev server, for example the team Pi over Tailscale:
`PI_URL=http://iot-pi:8000 npm run dev`.
UI2 runs on port 5174, so it can run next to UI1 (5173).

| Command                           | What it does                                                     |
| --------------------------------- | ---------------------------------------------------------------- |
| `npm run dev`                     | Development server with hot reload                               |
| `npm run build`                   | Type check and build static files into `dist/`                   |
| `npm run lint`                    | ESLint                                                           |
| `npm run format` / `format:check` | Prettier                                                         |
| `npm run gen:api`                 | Regenerate `src/api/schema.d.ts` after `pi/openapi.yaml` changes |
| `npm test` / `test:watch`         | Unit tests (Vitest), once or on every change                     |

The tests sit next to the code they test (`*.test.ts`) and need no Pi: the API is mocked. They cover the Luxembourg-time
helpers (including both daylight-saving days), the line breaks for missing data, the API client (token header, error
messages, which `401` ends a session) and the session rules of decision #7 (demo session on `501`, token in memory,
logout on `401` and on expiry).

## Login

The token is kept in memory only, never in `localStorage` (#7): reloading the page means logging in again. A `401` on a
protected route, or the token's expiry time, returns to the login screen.

Until the Pi's login route exists (#45) it answers `501`, and **any username opens a demo session**, marked as such in
the header. Nothing changes in UI2 when the real login arrives.

## Layout

```
src/
  api/          client.ts (typed calls, token handling), schema.d.ts (generated, do not edit)
  auth/         session state: login, logout, expiry
  hooks/        usePolled: load and refresh data, keep the last good values on error
  components/   login page, dashboard, status table, charts, facilities and bookings
  format.ts     Luxembourg time, value rounding, quantity names
  series.ts     prepares readings for the plots (breaks where data is missing)
  periods.ts    plot periods and their bucket sizes
```

## Screens so far

- **Login:** username and password; demo session while the Pi has no login.
- **Sensor status** (US14): one row per room, one column per quantity, OK or stale and when the sensor last
  reported. Refreshed every 15 s. Clicking a room selects it below.
- **Readings** (US10, US11): one plot per quantity for the selected room and period (last hour to 30 days, averaged
  into buckets). Periods when a sensor was disconnected are shaded, and missing data breaks the line instead of
  being drawn across. Refreshed every minute.
- **Facilities and bookings** (US12): what the ranking uses for this room; bookings for today and the next 7 days.

Times are shown in Luxembourg time; the API works in UTC (NFR14).
