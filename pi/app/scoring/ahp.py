from __future__ import annotations

import numpy as np

# Saaty's random consistency index by matrix size.
_RI = {1: 0.0, 2: 0.0, 3: 0.58, 4: 0.90, 5: 1.12, 6: 1.24, 7: 1.32, 8: 1.41, 9: 1.45}


def matrix_from_pairs(criteria: list[str], pairs: list[tuple[str, str, float]]) -> list[list[float]]:
    """Build the Saaty matrix. ``(a, b, 3)`` means a is 3 times as important as b; the reciprocal is implied.

    Pairs that are not given default to 1 (equally important). Raises ``ValueError`` for an unknown criterion, a
    criterion compared with itself, a value off the Saaty scale, or two comparisons of one pair that disagree.
    """
    index = {c: i for i, c in enumerate(criteria)}
    n = len(criteria)
    m = [[1.0] * n for _ in range(n)]
    given: set[tuple[int, int]] = set()
    for a, b, v in pairs:
        if a not in index or b not in index:
            raise ValueError(f"unknown criterion in comparison {a}:{b}")
        if not (1 / 9 - 1e-9 <= v <= 9 + 1e-9) or v <= 0:
            raise ValueError("Saaty values must be between 1/9 and 9")
        i, j = index[a], index[b]
        if i == j:
            raise ValueError(f"{a} cannot be compared with itself")
        if (i, j) in given and abs(m[i][j] - v) > 1e-6:
            raise ValueError(f"comparisons of {a} and {b} contradict each other")
        given |= {(i, j), (j, i)}
        m[i][j] = v
        m[j][i] = 1.0 / v
    return m


def priority_vector(matrix: list[list[float]]) -> tuple[list[float], float]:
    """Return (weights summing to 1, consistency ratio). Above 0.1 the comparisons are inconsistent."""
    a = np.array(matrix, dtype=float)
    n = a.shape[0]
    if a.shape != (n, n):
        raise ValueError("matrix must be square")
    values, vectors = np.linalg.eig(a)
    k = int(np.argmax(values.real))
    w = np.abs(vectors[:, k].real)
    w = w / w.sum()
    if n <= 2:
        return w.tolist(), 0.0
    ci = (values[k].real - n) / (n - 1)
    ri = _RI.get(n, 1.49)
    return w.tolist(), float(max(ci, 0.0) / ri)
