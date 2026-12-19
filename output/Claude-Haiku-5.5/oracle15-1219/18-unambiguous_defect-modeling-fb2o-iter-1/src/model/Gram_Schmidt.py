"""QR decomposition based on the modified Gram-Schmidt process."""

import numpy as np


def gram_schmidt(A):
    """Compute a QR decomposition of A using modified Gram-Schmidt.

    Returns (Q, R) with A = Q @ R.
    For an m x n matrix with k = min(m, n):
        Q is m x k with orthonormal columns (zero columns for dependent inputs),
        R is k x n upper trapezoidal.
    """
    W = np.array(A, dtype=float, copy=True)
    if W.ndim != 2:
        raise ValueError("Gram-Schmidt requires a 2-D matrix.")
    m, n = W.shape
    r = min(m, n)
    Q = np.zeros((m, r))
    R = np.zeros((r, n))
    eps = 1e-12

    for j in range(r):
        nrm = float(np.linalg.norm(W[:, j]))
        R[j, j] = nrm
        if nrm > eps:
            Q[:, j] = W[:, j] / nrm
        else:
            Q[:, j] = 0.0
        for k in range(j + 1, n):
            R[j, k] = Q[:, j] @ W[:, k]
            W[:, k] -= R[j, k] * Q[:, j]

    return Q, R
