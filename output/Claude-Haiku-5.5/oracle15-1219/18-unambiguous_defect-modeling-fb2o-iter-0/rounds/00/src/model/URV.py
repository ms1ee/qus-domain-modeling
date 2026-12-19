"""URV decomposition: A = U @ R @ V.T."""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Compute A = U @ R @ V.T.

    U (m, m) and V (n, n) are orthogonal. The first step triangularizes A
    from the left (A = U1 @ T); the second step triangularizes T^T from the
    left (T^T = V @ R2), which yields a middle factor R = R2^T whose nonzero
    entries are confined to the leading (lower-trapezoidal) part, so that the
    rank of A is revealed by the nonzero structure of R.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV_factorization expects a 2-D matrix")

    U, T = householder_reflection(A)          # A = U @ T
    V, R2 = householder_reflection(T.T)       # T^T = V @ R2
    R = R2.T                                  # T = R2^T @ V^T
    return U, R, V
