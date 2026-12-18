"""QR decomposition based on (modified) Gram-Schmidt orthogonalization."""

import numpy as np


def gram_schmidt(A):
    """Compute the thin QR decomposition of A (m >= n) via modified Gram-Schmidt.

    Returns (Q, R) with Q of shape (m, n) having orthonormal columns,
    R of shape (n, n) upper triangular, and A = Q @ R.
    """
    V = np.array(A, dtype=float, copy=True)
    if V.ndim != 2:
        raise ValueError("Gram-Schmidt requires a two-dimensional matrix.")
    m, n = V.shape
    if m < n:
        raise ValueError("Gram-Schmidt QR requires a matrix with rows >= columns.")

    Q = np.zeros((m, n))
    R = np.zeros((n, n))
    tol = 1e-12 * max(1.0, float(np.linalg.norm(V)))

    for j in range(n):
        norm_v = float(np.linalg.norm(V[:, j]))
        if norm_v <= tol:
            raise ValueError(
                f"Column {j} is linearly dependent on previous columns; "
                "Gram-Schmidt QR cannot proceed."
            )
        R[j, j] = norm_v
        Q[:, j] = V[:, j] / norm_v
        for k in range(j + 1, n):
            R[j, k] = Q[:, j] @ V[:, k]
            V[:, k] -= R[j, k] * Q[:, j]

    return Q, R
