# UI2: admin frontend and security

**Owner:** Grégoire | **Code:** [`frontend/admin/`](../../../frontend/admin/) | **Issues:** [frontend](https://github.com/Lem0n3de8/IOT-Group-2/issues?q=is%3Aissue+label%3Afrontend)

## Scope

Administrator dashboard: sensor plots, disconnection periods, stale sensors, room facilities and calendar events. Login and API security (JWT).

## Interfaces and contracts

- Calls the history routes of the Pi API (readings, gaps, sensor status), which are admin-only once token protection is on.
- Stories US10 to US14, US17, US18 in [requirements](../../requirements.md).

Contract with the Pi: [`pi/openapi.yaml`](../../../pi/openapi.yaml).

## Decisions

Authentication: [#7](https://github.com/Lem0n3de8/IOT-Group-2/issues/7). Frontend stack: [#10](https://github.com/Lem0n3de8/IOT-Group-2/issues/10).

## Contribution to the report

Screenshots of the dashboard with captions, the security design and test results (401 tests, secret scan), and the design choices behind the admin UX.
