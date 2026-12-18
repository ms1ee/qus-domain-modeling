"""QR decomposition based on (modified) Gram-Schmidt orthogonalization."""
import numpy as np


def gram_schmidt(A):
    """Compute the reduced QR decomposition A = Q @ R.

    A must have full column rank and m >= n. Returns Q (m x n with
    orthonormal columns) and R (n x n upper triangular).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Gram-Schmidt QR requires a 2-D matrix")
    m, n = A.shape
    if m < n:
        raise ValueError("Gram-Schmidt QR requires rows >= columns")

    Q = A
    R = np.zeros((n, n))
    scale = max(1.0, float(np.linalg.norm(A)))
    tol = 1e-12 * scale

    for j in range(n):
        norm = float(np.linalg.norm(Q[:, j]))
        if norm <= tol:
            raise ValueError(
                "columns are linearly dependent; Gram-Schmidt QR is undefined")
        R[j, j] = norm
        Q[:, j] = Q[:, j] / norm
        for k in range(j + 1, n):
            R[j, k] = float(Q[:, j] @ Q[:, k])
            Q[:, k] = Q[:, k] - R[j, k] * Q[:, j]
    return Q, R
