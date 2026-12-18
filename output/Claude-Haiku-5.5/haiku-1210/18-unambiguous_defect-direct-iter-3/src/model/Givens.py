"""QR decomposition based on Givens rotations."""

import numpy as np


def givens_rotation(A):
    """Compute the full QR decomposition of A using Givens rotations.

    Returns (Q, R) with Q of shape (m, m) orthogonal, R of shape (m, n)
    upper triangular, and A = Q @ R.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("input must be a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m)

    for j in range(n):
        for i in range(m - 1, j, -1):
            a = R[j, j]
            b = R[i, j]
            if b == 0.0:
                continue
            r = float(np.hypot(a, b))
            c = a / r
            s = b / r
            G = np.array([[c, s], [-s, c]])
            # Apply rotation to rows j and i of R: G @ [R_j; R_i]
            R[[j, i], :] = G @ R[[j, i], :]
            R[i, j] = 0.0
            # Accumulate Q <- Q @ G^T on columns j and i
            Q[:, [j, i]] = Q[:, [j, i]] @ G.T

    return Q, R
