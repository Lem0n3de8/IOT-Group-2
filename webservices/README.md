# Web services (calendar and room facilities)

**Owner:** Christopher

Services that expose the shared university agenda (Comm. D) and the room facilities (Comm. C) to the Raspberry Pi.

Design, contracts and decisions: [docs/components/webservices/](../docs/components/webservices/README.md).

## Interfaces

- Comm. C and D: served to the Raspberry Pi ([pi/](../pi/))

## Stack and run instructions

Python with FastAPI and SQLite. How to run and test: [RUNNING.md](RUNNING.md).
