"""QR decomposition based on (modified) Gram-Schmidt orthogonalization."""

import numpy as np


def gram_schmidt(A):
    """Return (Q, R) with A = Q @ R, Q having orthonormal columns (m x n)
    and R upper triangular (n x n). Requires A to have full column rank
    and m >= n.
    """
    V = np.array(A, dtype=float, copy=True)
    if V.ndim != 2:
        raise ValueError("gram_schmidt expects a 2-D matrix")
    m, n = V.shape
    if m < n:
        raise ValueError(
            "Gram-Schmidt QR requires rows >= columns (got %dx%d)" % (m, n)
        )

    Q = np.zeros((m, n))
    R = np.zeros((n, n))
    tol = 1e-12 * max(1.0, float(np.linalg.norm(V)))

    for j in range(n):
        r = float(np.linalg.norm(V[:, j]))
        if r <= tol:
            raise ValueError(
                "columns are linearly dependent (column %d); "
                "Gram-Schmidt requires full column rank" % (j + 1)
            )
        R[j, j] = r
        Q[:, j] = V[:, j] / r
        for k in range(j + 1, n):
            R[j, k] = Q[:, j] @ V[:, k]
            V[:, k] -= R[j, k] * Q[:, j]

    return Q, R
