"""QR decomposition via the (modified) Gram-Schmidt process."""

import numpy as np

_EPS = 1e-12


def gram_schmidt(A):
    """Reduced QR decomposition A = Q R using modified Gram-Schmidt.

    Parameters
    ----------
    A : array_like, shape (m, n) with m >= n and linearly independent columns

    Returns
    -------
    (Q, R) : Q shape (m, n) with orthonormal columns, R shape (n, n) upper triangular.
    """
    A = np.array(A, dtype=float)
    if A.ndim != 2:
        raise ValueError("Gram-Schmidt requires a 2-D matrix")
    m, n = A.shape
    if m < n:
        raise ValueError("Gram-Schmidt QR requires rows >= columns")

    Q = np.zeros((m, n))
    R = np.zeros((n, n))

    for j in range(n):
        v = A[:, j].copy()
        for i in range(j):
            R[i, j] = Q[:, i] @ v
            v = v - R[i, j] * Q[:, i]
        norm = np.linalg.norm(v)
        if norm < _EPS:
            raise ValueError(
                f"columns are linearly dependent (column {j} reduces to zero)")
        R[j, j] = norm
        Q[:, j] = v / norm

    return Q, R
