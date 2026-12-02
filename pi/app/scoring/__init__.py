"""Scoring engine: the pipeline of pure steps (decision D5).

    filter rooms -> map readings to compliance -> derive weights -> aggregate -> rank

Belongs here: pure functions over plain values. Every step is unit-testable alone and replaceable
(AHP weighted sum now, TOPSIS later: issue #5).
Must not be here: database access, HTTP, clocks, files, anything that imports the rest of ``app``
except ``app.domain``. The profile reaches this package as plain data (the file Daniel delivers), so
the file format is the only coupling to the decision-model work.
"""
