import numpy as np


def gram_schmidt(A):
    """Reduced QR decomposition via modified Gram-Schmidt.

    A is m x n with m >= n and linearly independent columns.
    Returns (Q, R) with Q of shape m x n (orthonormal columns),
    R of shape n x n (upper triangular), and A = Q @ R.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Gram-Schmidt requires a 2-D matrix.")
    m, n = A.shape
    if m < n:
        raise ValueError("Gram-Schmidt QR requires rows >= columns.")

    tol = 1e-12 * max(1.0, float(np.linalg.norm(A)))
    Q = np.zeros((m, n), dtype=float)
    R = np.zeros((n, n), dtype=float)
    V = A.copy()

    for j in range(n):
        norm_v = float(np.linalg.norm(V[:, j]))
        if norm_v <= tol:
            raise ValueError(
                f"Columns are linearly dependent (column {j + 1}); "
                "Gram-Schmidt QR cannot proceed."
            )
        R[j, j] = norm_v
        Q[:, j] = V[:, j] / norm_v
        for k in range(j + 1, n):
            R[j, k] = float(Q[:, j] @ V[:, k])
            V[:, k] -= R[j, k] * Q[:, j]

    return Q, R
