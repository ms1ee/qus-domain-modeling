"""QR decomposition based on (modified) Gram-Schmidt orthogonalization."""
import numpy as np

_EPS = 1e-12


def gram_schmidt(A):
    """Compute A = Q R using modified Gram-Schmidt.

    With k = min(m, n): Q is m x k with orthonormal columns (zero columns
    for numerically dependent input columns), R is k x n upper triangular.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("input must be a 2-D matrix")
    m, n = A.shape
    k = min(m, n)
    Q = np.zeros((m, k), dtype=float)
    R = np.zeros((k, n), dtype=float)

    for j in range(n):
        v = A[:, j].copy()
        for i in range(min(j, k)):
            R[i, j] = Q[:, i] @ v
            v = v - R[i, j] * Q[:, i]
        if j < k:
            nrm = np.linalg.norm(v)
            R[j, j] = nrm
            if nrm > _EPS:
                Q[:, j] = v / nrm
            else:
                Q[:, j] = 0.0
    return Q, R
