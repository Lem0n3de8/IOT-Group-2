"""Repositories: the only code that knows how data is stored.

Belongs here: interfaces (``base.py``) and implementations (``memory.py`` for tests and the simulator,
``postgres.py`` for the Pi). Services depend on the interfaces only.
Must not be here: business rules, scoring, HTTP.
"""
