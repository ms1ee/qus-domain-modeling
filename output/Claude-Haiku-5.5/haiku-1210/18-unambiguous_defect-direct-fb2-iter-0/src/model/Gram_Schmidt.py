"""QR decomposition based on (modified) Gram-Schmidt orthogonalization."""

import numpy as np


def gram_schmidt(A):
    """Compute the reduced QR decomposition of A using modified Gram-Schmidt.

    Returns (Q, R) with A = Q @ R, Q having orthonormal columns (m x n)
    and R upper triangular (n x n).
    Raises ValueError if the columns of A are linearly dependent or m < n.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Input must be a 2-D matrix.")
    m, n = A.shape
    if m < n:
        raise ValueError("gram_schmidt requires a matrix with rows >= columns.")

    Q = np.zeros((m, n), dtype=float)
    R = np.zeros((n, n), dtype=float)
    V = A.copy()
    tol = 1e-12 * max(1.0, float(np.linalg.norm(A)))

    for j in range(n):
        norm_v = float(np.linalg.norm(V[:, j]))
        if norm_v <= tol:
            raise ValueError("Columns of the matrix are linearly dependent; "
                             "Gram-Schmidt QR cannot proceed.")
        R[j, j] = norm_v
        Q[:, j] = V[:, j] / norm_v
        for k in range(j + 1, n):
            R[j, k] = float(Q[:, j] @ V[:, k])
            V[:, k] -= R[j, k] * Q[:, j]

    return Q, R
