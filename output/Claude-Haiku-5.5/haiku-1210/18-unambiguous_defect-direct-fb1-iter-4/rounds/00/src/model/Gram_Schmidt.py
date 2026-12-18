"""QR decomposition based on (modified) Gram-Schmidt orthogonalization."""
import numpy as np

_EPS = 1e-12


def gram_schmidt(A):
    """Compute A = Q @ R using modified Gram-Schmidt.

    Returns:
        Q: m x k matrix with orthonormal columns (k = min(m, n))
        R: k x n upper-triangular matrix
    """
    A = np.array(A, dtype=float)
    if A.ndim != 2:
        raise ValueError("QR decomposition requires a 2-D matrix")
    m, n = A.shape
    k = min(m, n)
    Q = np.zeros((m, k), dtype=float)
    R = np.zeros((k, n), dtype=float)
    V = A.copy()

    for j in range(k):
        nrm = float(np.linalg.norm(V[:, j]))
        R[j, j] = nrm
        if nrm > _EPS:
            Q[:, j] = V[:, j] / nrm
        else:
            Q[:, j] = 0.0
        for c in range(j + 1, n):
            R[j, c] = Q[:, j] @ V[:, c]
            V[:, c] -= R[j, c] * Q[:, j]

    return Q, R
