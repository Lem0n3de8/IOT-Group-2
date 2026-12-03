from __future__ import annotations

import logging

from app.domain.criteria import CriteriaError, Criterion
from app.ports.sources import CriteriaSource

log = logging.getLogger(__name__)


class CriteriaService:
    """Holds the criteria in use (flow F8). An invalid delivery is refused and the previous one stays (data-flow.md).

    The first load must succeed: with no valid criteria the service cannot rank, so it fails fast at start-up.
    """

    def __init__(self, source: CriteriaSource) -> None:
        self._source = source
        self._criteria: list[Criterion] = source.load()  # raises CriteriaError: refuse to start without criteria
        self._fingerprint = source.fingerprint()

    def criteria(self) -> list[Criterion]:
        return list(self._criteria)

    def reload_if_changed(self) -> bool:
        """Reload when the delivered file changed. Returns True if new criteria are now in use."""
        fingerprint = self._source.fingerprint()
        if fingerprint == self._fingerprint:
            return False
        self._fingerprint = fingerprint  # do not retry the same broken file every minute
        try:
            self._criteria = self._source.load()
        except CriteriaError as exc:
            log.error("criteria file refused, keeping the previous criteria: %s", exc)
            return False
        log.info("criteria reloaded: %s", ", ".join(c.name.value for c in self._criteria))
        return True
