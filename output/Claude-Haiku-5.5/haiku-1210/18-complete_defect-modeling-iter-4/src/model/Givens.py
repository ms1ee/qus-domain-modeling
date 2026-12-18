"""Orthogonal reduction based on Givens rotations."""

import numpy as np

_TOL = 1e-14


def givens_rotation(A):
    """Compute the full QR factorization A = Q R via Givens rotations.

    Returns:
        (Q, R): Q is m x m orthogonal, R is m x n upper trapezoidal,
        and A = Q @ R.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Input must be a 2-D matrix.")
    m, n = R.shape
    Q = np.eye(m)
    tol = _TOL * max(1.0, float(np.linalg.norm(R)))

    for j in range(min(n, m - 1)):
        for i in range(m - 1, j, -1):
            a = R[j, j]
            b = R[i, j]
            if abs(b) <= tol:
                R[i, j] = 0.0
                continue
            r = float(np.hypot(a, b))
            c = a / r
            s = b / r
            G = np.array([[c, s], [-s, c]])
            # Apply G to rows j and i of R
            R[[j, i], :] = G @ R[[j, i], :]
            # Accumulate Q <- Q G^T on columns j and i
            Q[:, [j, i]] = Q[:, [j, i]] @ G.T
            R[i, j] = 0.0

    R = np.triu(R)
    return Q, R
