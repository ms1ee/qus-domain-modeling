"""QR decomposition based on (modified) Gram-Schmidt orthogonalization."""

import numpy as np


def gram_schmidt(A):
    """Compute the reduced QR decomposition of A via modified Gram-Schmidt.

    Args:
        A: matrix of shape (m, n) with m >= n.

    Returns:
        (Q, R) with Q of shape (m, n) and R of shape (n, n) upper triangular,
        such that A = Q @ R. Columns that are numerically linearly dependent
        are represented by zero columns in Q.

    Raises:
        ValueError: if A is not 2-D or has fewer rows than columns.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError(f"Gram-Schmidt requires a 2-D matrix, got ndim={A.ndim}.")
    m, n = A.shape
    if m < n:
        raise ValueError("Gram-Schmidt QR requires rows >= columns, "
                         f"got shape ({m}, {n}).")

    eps = 1e-12 * max(1.0, float(np.max(np.abs(A)))) if A.size else 0.0
    Q = np.zeros((m, n), dtype=float)
    R = np.zeros((n, n), dtype=float)
    V = A.copy()

    for j in range(n):
        norm = float(np.linalg.norm(V[:, j]))
        R[j, j] = norm
        if norm > eps:
            Q[:, j] = V[:, j] / norm
        else:
            Q[:, j] = 0.0
        for k in range(j + 1, n):
            R[j, k] = float(Q[:, j] @ V[:, k])
            V[:, k] -= R[j, k] * Q[:, j]

    return Q, R
