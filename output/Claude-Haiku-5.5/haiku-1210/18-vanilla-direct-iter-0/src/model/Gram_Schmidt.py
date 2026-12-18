"""QR decomposition based on (modified) Gram-Schmidt orthogonalization."""

import numpy as np


def gram_schmidt(A):
    """Compute A = Q @ R using modified Gram-Schmidt.

    Returns
    -------
    (Q, R) : Q has orthonormal columns for every non-dependent column of A
             (columns that are numerically dependent on earlier ones are zero),
             R is upper triangular.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("gram_schmidt requires a 2-D matrix")
    m, n = A.shape

    Q = np.zeros((m, n))
    R = np.zeros((n, n))
    V = A.copy()
    scale = max(1.0, float(np.max(np.abs(A)))) if A.size else 1.0
    eps = 1e-12 * scale

    for j in range(n):
        norm = float(np.linalg.norm(V[:, j]))
        R[j, j] = norm
        if norm > eps:
            Q[:, j] = V[:, j] / norm
        else:
            R[j, j] = 0.0
            Q[:, j] = 0.0
        for k in range(j + 1, n):
            R[j, k] = float(Q[:, j] @ V[:, k])
            V[:, k] -= R[j, k] * Q[:, j]

    return Q, R
