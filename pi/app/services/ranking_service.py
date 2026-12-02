from __future__ import annotations


class RankingService:
    """Use case UC1: rank the free rooms for one user. TODO issues #29 and #33.

    Pipeline (docs/architecture.md section 3.2, sequence diagram 03):

    1. rooms matching required facilities, seats and accessibility (``RoomRepository``)
    2. keep rooms with a free slot of the requested length in the window (calendar, UTC)
    3. per room and criterion: the conditions for the slot (current readings now; history or prediction
       later, decision #64) and the profile (default from the criteria file, or the user's override)
    4. ``scoring.compliance`` per criterion, ``scoring.ahp`` for the weights, ``scoring.aggregate`` for the score
    5. sort, attach per-criterion contributions, ``stale`` flags and the first free slot; if empty, say which
       filter removed the most rooms

    Rules: no HTTP types, no SQL. Depends on repositories, the criteria/profile loader and ``app.scoring`` only.
    """

    def rank(self, *args, **kwargs):
        raise NotImplementedError("ranking: issues #29 and #33")
