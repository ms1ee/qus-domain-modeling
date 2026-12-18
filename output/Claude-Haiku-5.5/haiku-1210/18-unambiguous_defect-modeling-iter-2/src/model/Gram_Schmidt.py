"""QR decomposition based on (modified) Gram-Schmidt orthogonalization."""

import numpy as np


def gram_schmidt(A):
    """Compute the reduced QR decomposition of A (m >= n) via modified Gram-Schmidt.

    Returns (Q, R) with Q of shape (m, n) having orthonormal columns,
    R of shape (n, n) upper triangular, and A = Q @ R.
    Raises ValueError if A has more columns than rows or its columns are
    linearly dependent.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Gram-Schmidt QR requires a 2-D matrix.")
    m, n = A.shape
    if m < n:
        raise ValueError(
            "Gram-Schmidt QR requires a matrix with rows >= columns "
            f"(got {m} x {n})."
        )

    tol = 1e-12 * max(1.0, float(np.linalg.norm(A)))
    Q = np.zeros((m, n), dtype=float)
    R = np.zeros((n, n), dtype=float)
    V = A

    for j in range(n):
        norm_v = float(np.linalg.norm(V[:, j]))
        if norm_v <= tol:
            raise ValueError(
                f"Column {j + 1} is linearly dependent on previous columns; "
                "Gram-Schmidt QR cannot continue."
            )
        R[j, j] = norm_v
        Q[:, j] = V[:, j] / norm_v
        for k in range(j + 1, n):
            R[j, k] = float(Q[:, j] @ V[:, k])
            V[:, k] -= R[j, k] * Q[:, j]

    return Q, R
