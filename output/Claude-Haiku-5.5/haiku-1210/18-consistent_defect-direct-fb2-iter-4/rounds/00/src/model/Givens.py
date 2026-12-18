import numpy as np

EPS = 1e-12


def givens_rotation(A):
    """
    QR decomposition via Givens rotations.

    Returns (Q, R) with Q m x m orthogonal, R m x n upper triangular,
    such that A = Q @ R.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("matrix must be two-dimensional")
    m, n = R.shape
    G = np.eye(m)  # accumulated rotations: G @ A = R

    for j in range(min(m, n)):
        for i in range(m - 1, j, -1):
            b = R[i, j]
            if abs(b) < EPS:
                R[i, j] = 0.0
                continue
            a = R[i - 1, j]
            r = np.hypot(a, b)
            c = a / r
            s = b / r

            rows = R[[i - 1, i], :].copy()
            R[i - 1, :] = c * rows[0] + s * rows[1]
            R[i, :] = -s * rows[0] + c * rows[1]
            R[i, j] = 0.0

            grows = G[[i - 1, i], :].copy()
            G[i - 1, :] = c * grows[0] + s * grows[1]
            G[i, :] = -s * grows[0] + c * grows[1]

    Q = G.T
    return Q, np.triu(R)
