"""Services: one use case per method.

Belongs here: orchestration. A service calls ports, repositories and the scoring engine, and returns plain
domain values. Services are testable without HTTP, a database or hardware.
Must not be here: FastAPI or HTTP types, SQL, transport details. Never import ``app.api`` or ``app.adapters``.
"""
