# Web services: calendar and room facilities

**Owner:** Christopher | **Code:** [`webservices/`](../../../webservices/) | **Issues:** [webservices](https://github.com/Lem0n3de8/IOT-Group-2/issues?q=is%3Aissue+label%3Awebservices)

## Scope

Serves the shared university calendar (Comm. D) and the room facilities (Comm. C) to the Raspberry Pi. Mock data first, same contract as later real data.

## Interfaces and contracts

- Comm. C: facilities per room (type, quantity, accessibility).
- Comm. D: calendar events per room and period, time and room only, no personal names.
- The Pi's own view of the same data is in [`pi/openapi.yaml`](../../../pi/openapi.yaml) (events, facilities). Recurring
  events are delivered expanded, one entry per occurrence.
- Payload contracts go in this folder once decision [#2](https://github.com/Lem0n3de8/IOT-Group-2/issues/2) is closed.

## Decisions

Transport and payloads: [#2](https://github.com/Lem0n3de8/IOT-Group-2/issues/2).

## Contribution to the report

The payload examples, how the mock data was built, and a short justification of the Comm. C and D protocols (task T1).
