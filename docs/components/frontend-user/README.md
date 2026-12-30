# UI1: end-user frontend

**Owner:** Charis | **Code:** [`frontend/user/`](../../../frontend/user/) | **Issues:** [frontend](https://github.com/Lem0n3de8/IOT-Group-2/issues?q=is%3Aissue+label%3Afrontend)

## Scope

Interface for students and teachers, in the order in which it is built:

1. **Ranking** (core): needs and preferences (Saaty scale, desired profile), the ranking with scores and breakdown, and a
   second tab with the Swagger documentation ([#37](https://github.com/Lem0n3de8/IOT-Group-2/issues/37), [#39](https://github.com/Lem0n3de8/IOT-Group-2/issues/39)).
2. **Start page and login** (D24, [#99](https://github.com/Lem0n3de8/IOT-Group-2/issues/99)).
3. **Booking** from the ranking, own bookings, cancel (D25, [#94](https://github.com/Lem0n3de8/IOT-Group-2/issues/94)).
4. Rooms left out with the reason, presets and saved sets, danger warning ([#105](https://github.com/Lem0n3de8/IOT-Group-2/issues/105), [#47](https://github.com/Lem0n3de8/IOT-Group-2/issues/47), [#51](https://github.com/Lem0n3de8/IOT-Group-2/issues/51)).

## Interfaces and contracts

- Calls the ranking, criteria and latest-readings routes of the Pi API; contract:
  [`pi/openapi.yaml`](../../../pi/openapi.yaml) (review it as the client owner).
- Every call carries the token of the logged-in user, except in demo mode, where the login is off.
- The ranking works in demo mode. Worth showing to the user: `stale` (a sensor is silent), `missing` (a criterion has
  no data), `emptyReason` (including `calendar_unknown`), and that a later slot is judged by the current readings.
- Comparisons that are not sent count as 1. Ask for every pair (10 for 5 criteria) or offer presets, and warn when
  `consistencyRatio` is above 0.1.
- Stories US1 to US9, US15 to US17 and US20 to US25 in [requirements](../../requirements.md).

## Decisions

React, TypeScript and Vite, types generated from the contract ([#10](https://github.com/Lem0n3de8/IOT-Group-2/issues/10)). Login for every user: D24. Booking: D25.

## Contribution to the report

Screenshots of each screen with captions explaining what it shows and how the user interacts (required by the lecturer), the usability test notes, and the design choices that affect user experience.
