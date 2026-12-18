import numpy as np


def givens_rotation(A):
    """QR decomposition via Givens rotations.

    Returns (Q, R) with A = Q @ R, Q orthogonal (m x m), R upper trapezoidal (m x n).
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("matrix must be two-dimensional")
    m, n = R.shape
    Q = np.eye(m)

    for j in range(min(n, m - 1)):
        for i in range(m - 1, j, -1):
            b = R[i, j]
            if b == 0.0:
                continue
            a = R[j, j]
            r = float(np.hypot(a, b))
            c = a / r
            s = b / r
            G = np.array([[c, s], [-s, c]])
            idx = [j, i]
            R[idx, :] = G @ R[idx, :]
            R[i, j] = 0.0
            Q[:, idx] = Q[:, idx] @ G.T

    R = np.triu(R)
    return Q, R
