"""QR decomposition based on the (modified) Gram-Schmidt process."""

import numpy as np


def gram_schmidt(A):
    """Compute a reduced QR decomposition of A via modified Gram-Schmidt.

    Returns (Q, R) with A = Q @ R, where Q is m x k with orthonormal columns
    (k = min(m, n)) and R is k x n upper-trapezoidal. Columns corresponding to
    linearly dependent input columns are left as zero vectors in Q.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("gram_schmidt expects a 2-D matrix")
    m, n = A.shape
    k = min(m, n)
    Q = np.zeros((m, k), dtype=float)
    R = np.zeros((k, n), dtype=float)
    eps = 1e-12

    for j in range(n):
        v = A[:, j].copy()
        for i in range(min(j, k)):
            R[i, j] = Q[:, i] @ v
            v -= R[i, j] * Q[:, i]
        if j < k:
            nrm = np.linalg.norm(v)
            R[j, j] = nrm
            if nrm > eps:
                Q[:, j] = v / nrm

    return Q, R
