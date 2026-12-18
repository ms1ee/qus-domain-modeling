"""Orthogonal reduction based on Givens rotations."""

import numpy as np


def givens_rotation(A):
    """Compute a full QR decomposition of A using Givens rotations.

    Args:
        A: matrix of shape (m, n).

    Returns:
        (Q, R) with Q orthogonal of shape (m, m), R of shape (m, n)
        upper triangular, such that A = Q @ R.

    Raises:
        ValueError: if A is not 2-D.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError(f"Givens reduction requires a 2-D matrix, got ndim={R.ndim}.")
    m, n = R.shape
    Q = np.eye(m, dtype=float)

    for j in range(min(n, m - 1)):
        for i in range(m - 1, j, -1):
            a = R[i - 1, j]
            b = R[i, j]
            if b == 0.0:
                continue
            r = float(np.hypot(a, b))
            c = a / r
            s = b / r
            G = np.array([[c, s], [-s, c]], dtype=float)
            idx = [i - 1, i]
            # Apply rotation to rows of R: R <- G R
            R[idx, :] = G @ R[idx, :]
            # Accumulate Q <- Q G^T
            Q[:, idx] = Q[:, idx] @ G.T
            R[i, j] = 0.0

    R = np.triu(R)
    return Q, R
