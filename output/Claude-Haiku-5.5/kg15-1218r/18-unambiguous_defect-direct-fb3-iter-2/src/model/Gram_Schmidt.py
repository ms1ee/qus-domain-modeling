"""QR decomposition based on (modified) Gram-Schmidt orthogonalization."""

import numpy as np


def gram_schmidt(A):
    """Compute the reduced QR factorization A = Q @ R.

    Parameters
    ----------
    A : array_like, m x n matrix with m >= n and linearly independent columns

    Returns
    -------
    (Q, R) : Q is m x n with orthonormal columns, R is n x n upper triangular.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Gram-Schmidt requires a 2-D matrix")
    m, n = A.shape
    if m < n:
        raise ValueError("Gram-Schmidt QR requires rows >= columns")

    Q = np.zeros((m, n))
    R = np.zeros((n, n))
    V = A.copy()
    eps = 1e-12

    for j in range(n):
        norm = np.linalg.norm(V[:, j])
        if norm < eps:
            raise ValueError(
                f"columns are linearly dependent (column {j + 1} vanishes)"
            )
        R[j, j] = norm
        Q[:, j] = V[:, j] / norm
        for k in range(j + 1, n):
            R[j, k] = Q[:, j] @ V[:, k]
            V[:, k] = V[:, k] - R[j, k] * Q[:, j]

    return Q, R
