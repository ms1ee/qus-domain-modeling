"""QR decomposition based on (modified) Gram-Schmidt orthogonalization."""
import numpy as np


def gram_schmidt(A):
    """Return (Q, R) with A = Q @ R.

    Q has orthonormal columns spanning the column space of A and R is upper
    trapezoidal. The number of columns of Q equals the numerical rank of A,
    so rank-deficient inputs are handled without division by zero.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Gram-Schmidt requires a two-dimensional matrix")
    m, n = A.shape
    k = min(m, n)
    eps = np.finfo(float).eps
    tol = max(m, n) * eps * max(float(np.linalg.norm(A)), 1.0)

    Q = np.zeros((m, k))
    R = np.zeros((k, n))
    r = 0
    for j in range(n):
        v = A[:, j].copy()
        # Modified Gram-Schmidt with one re-orthogonalization pass for stability.
        for _ in range(2):
            for i in range(r):
                c = Q[:, i] @ v
                v -= c * Q[:, i]
                R[i, j] += c
        nv = float(np.linalg.norm(v))
        if nv > tol and r < k:
            Q[:, r] = v / nv
            R[r, j] = nv
            r += 1
    return Q[:, :r].copy(), R[:r, :].copy()
