# Web services: calendar and room facilities

**Owner:** Christopher | **Code:** [`webservices/`](../../../webservices/) | **Issues:** [webservices](https://github.com/Lem0n3de8/IOT-Group-2/issues?q=is%3Aissue+label%3Awebservices)

## Scope

Serves the shared university calendar (Comm. D) and the room facilities (Comm. C) to the Raspberry Pi. The data is the provided room file and generated bookings, behind the interface a real agenda could offer.

## Interfaces and contracts

- Comm. C: facilities per room (type, quantity, accessibility).
- Comm. D: calendar events per room and period, time and room only, no personal names.
- The Pi's own view of the same data is in [`pi/openapi.yaml`](../../../pi/openapi.yaml) (events, facilities). Recurring
  events are delivered expanded, one entry per occurrence.
- Contract: [comm-c-d-contract.md](../../comm-c-d-contract.md), reasons: [comm-c-d-protocols.md](../../comm-c-d-protocols.md).
- The write routes serve booking (D25, [#94](https://github.com/Lem0n3de8/IOT-Group-2/issues/94)) and room editing ([#91](https://github.com/Lem0n3de8/IOT-Group-2/issues/91)). Only the Pi calls them.

## Decisions

REST with JSON, pulled by the Pi: D22 ([#2](https://github.com/Lem0n3de8/IOT-Group-2/issues/2)).

## Contribution to the report

The payload examples, how the mock data was built, and a short justification of the Comm. C and D protocols (task T1).
