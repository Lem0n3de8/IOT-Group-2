# UI2: admin frontend and security

**Owner:** Grégoire | **Code:** [`frontend/admin/`](../../../frontend/admin/) | **Issues:** [frontend](https://github.com/Lem0n3de8/IOT-Group-2/issues?q=is%3Aissue+label%3Afrontend)

## Scope

Administrator dashboard: sensor plots, disconnection periods, stale sensors, room facilities and calendar events. Login and API security (JWT).
Planned: week calendar of all bookings ([#89](https://github.com/Lem0n3de8/IOT-Group-2/issues/89)), accounts and overall look ([#97](https://github.com/Lem0n3de8/IOT-Group-2/issues/97)), room editing ([#91](https://github.com/Lem0n3de8/IOT-Group-2/issues/91)), alerts ([#51](https://github.com/Lem0n3de8/IOT-Group-2/issues/51)).

**State on 2026-12-21:** first version of the dashboard ([#26](https://github.com/Lem0n3de8/IOT-Group-2/issues/26)),
built and tested against the Pi simulator, not yet against the Pi with real sensors. Admin login with a token works
end to end with the Pi service ([#45](https://github.com/Lem0n3de8/IOT-Group-2/issues/45), [security.md](security.md)).

## Interfaces and contracts

- Calls API 1 of the Pi; contract: [`pi/openapi.yaml`](../../../pi/openapi.yaml), types generated from it.

  | Route | Used for | Access |
  |---|---|---|
  | `GET /api/v1/rooms` | Room list and selector | user |
  | `GET /api/v1/sensors/status` | Sensor status table | admin |
  | `GET /api/v1/rooms/{id}/readings?from&to&bucketMinutes` | Plots | admin |
  | `GET /api/v1/rooms/{id}/gaps?from&to` | Shaded disconnection periods | admin |
  | `GET /api/v1/rooms/{id}/facilities` | Facilities list | user |
  | `GET /api/v1/rooms/{id}/events?from&to` | Bookings list | user |
  | `POST /api/v1/auth/login` | Login | public |

- Every call except the login carries the token as `Authorization: Bearer`; routes marked admin reject a `user` token. The Pi checks it unless it runs in simulator mode.
- Stories US10 to US14, US18, US19 and US26 to US28 in [requirements](../../requirements.md).

## Screens

Screenshots taken against the Pi simulator (`PI_SIMULATOR=1`).

![Login](assets/ui2-login.png)
*Login. The administrator enters a username and password. A Pi in simulator mode without an admin account answers
`501`; any username then opens a demo session, which the dashboard header marks as such.*

![Dashboard with all sensors reporting](assets/ui2-dashboard-desktop.png)
*Dashboard. Top: the sensor status of every room, one column per measured quantity, with OK or Stale and when the
sensor last reported; refreshed every 15 s. Clicking a room, or choosing it in the selector, shows its plots below.
The period buttons switch between the last hour and 30 days. Bottom: the facilities and the bookings of the room for
today and the next 7 days, the input data the ranking uses.*

![Dashboard with stale sensors](assets/ui2-dashboard-stale.png)
*The same dashboard after the sensor node stopped sending. Every sensor is marked Stale, each plot shades the
disconnection period, and the last value is labelled "last reading" with its time instead of being shown as current.*

![Dashboard on a phone](assets/ui2-dashboard-phone.png)
*On a phone the plots stack in one column and the status table scrolls sideways.*

## Design choices

| Choice | Why | Trade-off |
|---|---|---|
| Custom React app on API 1, not Grafana ([#10](https://github.com/Lem0n3de8/IOT-Group-2/issues/10)) | Goes through the documented API like every other client (architecture 3.3), so the demo exercises API 1; one login (#7); one look with UI1; no extra service in the Pi's 4 GB | More work than a Grafana board |
| One plot per quantity | Units differ and several are relative or raw values (D18), so a shared axis would mislead | More vertical space |
| Readings averaged into buckets, sized per period (1 min for the last hour, 4 h for 30 days) | A few hundred points per plot at most; the API requires buckets above 24 h | Short peaks are smoothed out on long periods |
| Missing data breaks the line, disconnection periods are shaded | Missing data is shown as missing, never invented ([data-flow.md](../../data-flow.md) rule 5, D9) | None worth noting |
| A stale sensor's last value carries its time | Without it, an old value next to "Stale" reads as current | — |
| Times shown in Luxembourg time, whatever the browser's zone; "today" is the Luxembourg day | NFR14; the API stays in UTC | Date arithmetic helpers, tested across both daylight-saving days |
| Polling: status every 15 s, plots every minute, facilities and bookings every 5 minutes | The Pi has no push channel to browsers; the simulator sends a round per minute and a sensor turns stale after two missed rounds | Up to 15 s delay before a sensor shows as stale |
| Token in memory only; `401` or expiry returns to the login screen (#7) | A token in `localStorage` outlives the session and is easier to steal | A page reload means logging in again |
| Dev server proxies `/api` to the Pi | The browser sees one origin, as it does behind Caddy on the Pi, so CORS never comes into play | — |

## Tests

`npm test` in `frontend/admin/` runs 36 unit tests (Vitest), with the API mocked: Luxembourg-time helpers including
both daylight-saving days, line breaks for missing data, the API client (token header, error messages, which `401`
ends a session), the session rules of #7 (demo session on `501`, token kept in memory, logout on `401` and on expiry)
and the polling hook (keeps the last good data on error, no overlapping requests). They pass with the browser set to
UTC, New York and Tokyo. The screens themselves are checked by hand (screenshots above). Frontend CI is not set up
yet: run the tests locally before a pull request.

## Known limits

- Not yet run against the Pi with the real sensor node and the real web services.
- Bookings were only seen empty: the simulator's calendar had none for the demo room.
- Refresh by polling, not live updates.
- The production bundle is about 250 kB gzipped, mostly ECharts. Acceptable for an admin page.

## Decisions

Authentication: D21 and D24, booking rules: D25, rules in [security.md](security.md). Frontend stack: [#10](https://github.com/Lem0n3de8/IOT-Group-2/issues/10).

## Contribution to the report

Screenshots of the dashboard with captions (above), the security design ([security.md](security.md)) and test results (401 tests, secret scan), and the design choices behind the admin UX (above).
