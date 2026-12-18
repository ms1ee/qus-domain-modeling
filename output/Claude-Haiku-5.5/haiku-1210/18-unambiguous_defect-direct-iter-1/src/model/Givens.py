"""Orthogonal reduction based on Givens rotations."""

import numpy as np


def givens_rotation(A):
    """Compute the full QR decomposition A = Q @ R via Givens rotations.

    Parameters
    ----------
    A : array_like, shape (m, n)

    Returns
    -------
    (Q, R) : Q is (m, m) orthogonal, R is (m, n) upper trapezoidal,
        such that A = Q @ R.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Givens reduction requires a 2-D matrix")

    m, n = R.shape
    Q = np.eye(m)

    for j in range(min(m, n)):
        # Zero out entries below the diagonal in column j, bottom-up.
        for i in range(m - 1, j, -1):
            a = R[i - 1, j]
            b = R[i, j]
            if b == 0.0:
                continue
            r = np.hypot(a, b)
            c = a / r
            s = b / r
            # Rotate rows i-1 and i of R.
            row1 = R[i - 1, :].copy()
            row2 = R[i, :].copy()
            R[i - 1, :] = c * row1 + s * row2
            R[i, :] = -s * row1 + c * row2
            R[i, j] = 0.0
            # Accumulate Q = Q @ G^T on columns i-1 and i.
            qa = Q[:, i - 1].copy()
            qb = Q[:, i].copy()
            Q[:, i - 1] = c * qa + s * qb
            Q[:, i] = -s * qa + c * qb

    R = np.triu(R)
    return Q, R
