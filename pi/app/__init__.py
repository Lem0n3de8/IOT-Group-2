"""RoomRank Pi service.

Dependency direction (enforced by tests/test_architecture.py):

    api -> services -> (ports, scoring, repositories) -> domain

* domain        plain types, no dependencies
* scoring       pure functions, no I/O, no framework (stdlib + numpy only)
* ports         interfaces the service needs from the outside world
* adapters      implementations of ports (simulator now, real transports later)
* repositories  the only code that knows about storage
* services      orchestration: one use case per method, no HTTP, no SQL
* api           FastAPI routes: parse, call a service, shape the response, nothing else
* main.py       the only place that wires everything together
"""
