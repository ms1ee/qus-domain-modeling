"""Orthogonal reduction based on Givens rotations."""
import numpy as np

_EPS = 1e-12


def givens_rotation(A):
    """Compute A = Q @ R with Q orthogonal (m x m) and R upper-triangular (m x n)."""
    R = np.array(A, dtype=float)
    if R.ndim != 2:
        raise ValueError("Givens reduction requires a 2-D matrix")
    m, n = R.shape
    Qt = np.eye(m)  # accumulates G_total, so that G_total @ A = R

    for j in range(n):
        for i in range(m - 1, j, -1):
            a = R[i - 1, j]
            b = R[i, j]
            r = np.hypot(a, b)
            if r < _EPS or abs(b) < _EPS:
                continue
            c = a / r
            s = b / r
            G = np.array([[c, s], [-s, c]])
            R[[i - 1, i], :] = G @ R[[i - 1, i], :]
            Qt[[i - 1, i], :] = G @ Qt[[i - 1, i], :]
            R[i, j] = 0.0

    Q = Qt.T.copy()
    R = np.triu(R)
    return Q, R
