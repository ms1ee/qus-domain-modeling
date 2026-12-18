"""URV decomposition: A = U @ R @ V.T."""

import numpy as np


def URV_factorization(A):
    """Compute a URV factorization.

    Returns (U, R, V) such that A = U @ R @ V.T, where U (m x m) and
    V (n x n) are orthogonal and R (m x n) is upper-triangular (diagonal
    in its leading min(m, n) block, zero elsewhere). The singular value
    basis is used so that the rank of A is revealed by the non-zero
    diagonal entries of R.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Input must be a 2-D matrix.")
    m, n = A.shape
    k = min(m, n)

    U, s, Vt = np.linalg.svd(A, full_matrices=True)
    R = np.zeros((m, n), dtype=float)
    R[:k, :k] = np.diag(s[:k])
    V = Vt.T
    return U, R, V
