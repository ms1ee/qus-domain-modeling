"""QR decomposition based on the modified Gram-Schmidt process."""

import numpy as np

_RANK_TOL = 1e-10


def gram_schmidt(A):
    """Compute a reduced QR decomposition A = Q @ R using modified Gram-Schmidt.

    A must have shape (m, n) with m >= n and linearly independent columns.
    Returns (Q, R) with Q of shape (m, n) and R of shape (n, n).
    """
    A = np.asarray(A, dtype=float)
    if A.ndim != 2:
        raise ValueError("Gram-Schmidt QR requires a two-dimensional matrix")
    m, n = A.shape
    if m < n:
        raise ValueError("Gram-Schmidt QR requires rows >= columns")

    original_norms = np.linalg.norm(A, axis=0)
    V = A.copy()
    Q = np.zeros((m, n))
    R = np.zeros((n, n))

    for j in range(n):
        norm = np.linalg.norm(V[:, j])
        if original_norms[j] == 0.0 or norm <= _RANK_TOL * original_norms[j]:
            raise ValueError(
                f"column {j} is linearly dependent on previous columns"
            )
        R[j, j] = norm
        Q[:, j] = V[:, j] / norm
        R[j, j + 1:] = Q[:, j] @ V[:, j + 1:]
        V[:, j + 1:] -= np.outer(Q[:, j], R[j, j + 1:])

    return Q, R
