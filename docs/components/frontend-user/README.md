# UI1: end-user frontend

**Owner:** Charis | **Code:** [`frontend/user/`](../../../frontend/user/) | **Issues:** [frontend](https://github.com/Lem0n3de8/IOT-Group-2/issues?q=is%3Aissue+label%3Afrontend)

## Scope

Interface for students and teachers: needs and preferences (Saaty scale, desired profile), the ranking with scores and breakdown, and a second tab with the Swagger documentation.

## Interfaces and contracts

- Calls the ranking, criteria and latest-readings routes of the Pi API; contract:
  [`pi/openapi.yaml`](../../../pi/openapi.yaml) (review it as the client owner).
- The ranking works in demo mode. Worth showing to the user: `stale` (a sensor is silent), `missing` (a criterion has
  no data), `emptyReason` (including `calendar_unknown`), and that a later slot is judged by the current readings.
- Comparisons that are not sent count as 1. Ask for every pair (10 for 5 criteria) or offer presets, and warn when
  `consistencyRatio` is above 0.1.
- Stories US1 to US9 in [requirements](../../requirements.md).

## Decisions

Frontend stack: [#10](https://github.com/Lem0n3de8/IOT-Group-2/issues/10).

## Contribution to the report

Screenshots of each screen with captions explaining what it shows and how the user interacts (required by the lecturer), the usability test notes, and the design choices that affect user experience.
