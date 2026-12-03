# Web services: calendar and room facilities

**Owner:** Christopher | **Code:** [`webservices/`](../../../webservices/) | **Issues:** [webservices](https://github.com/Lem0n3de8/IOT-Group-2/issues?q=is%3Aissue+label%3Awebservices)

## Scope

Serves the shared university calendar (Comm. D) and the room facilities (Comm. C) to the Raspberry Pi. Mock data first, same contract as later real data.

## Interfaces and contracts

- Comm. C: facilities per room (type, quantity, accessibility).
- Comm. D: calendar events per room and period, time and room only, no personal names.
- Payload contracts go in this folder once decision [#2](https://github.com/Lem0n3de8/IOT-Group-2/issues/2) is closed.

Contract: the Pi's view of the same data is in `pi/openapi.yaml` (events, facilities); the payload contracts of Comm. C and D follow decision #2.

## Decisions

Transport and payloads: [#2](https://github.com/Lem0n3de8/IOT-Group-2/issues/2).

## Contribution to the report

The payload examples, how the mock data was built, and a short justification of the Comm. C and D protocols (task T1).
