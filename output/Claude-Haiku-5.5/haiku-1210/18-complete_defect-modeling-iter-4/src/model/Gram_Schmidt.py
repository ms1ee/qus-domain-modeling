"""QR decomposition based on (modified) Gram-Schmidt orthogonalization."""

import numpy as np

_TOL = 1e-12


def gram_schmidt(A):
    """Compute the reduced QR factorization A = Q R.

    Args:
        A: m x n matrix with m >= n.

    Returns:
        (Q, R): Q is m x n with orthonormal columns (zero columns for
        linearly dependent input), R is n x n upper triangular.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Input must be a 2-D matrix.")
    m, n = A.shape
    if m < n:
        raise ValueError("Gram-Schmidt QR requires rows >= columns.")

    tol = _TOL * max(1.0, float(np.linalg.norm(A)))
    Q = np.zeros((m, n))
    R = np.zeros((n, n))
    V = A

    for j in range(n):
        norm = float(np.linalg.norm(V[:, j]))
        if norm > tol:
            R[j, j] = norm
            Q[:, j] = V[:, j] / norm
        else:
            R[j, j] = 0.0
            Q[:, j] = 0.0
        for k in range(j + 1, n):
            R[j, k] = Q[:, j] @ V[:, k]
            V[:, k] -= R[j, k] * Q[:, j]

    return Q, R
