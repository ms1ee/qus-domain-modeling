"""QR decomposition based on (modified) Gram-Schmidt orthogonalisation."""

import numpy as np

_EPS = 1e-12


def gram_schmidt(A):
    """Compute A = Q @ R using modified Gram-Schmidt.

    Parameters
    ----------
    A : array_like, shape (m, n)

    Returns
    -------
    Q : ndarray, shape (m, n)  columns are orthonormal (zero for dependent columns)
    R : ndarray, shape (n, n)  upper triangular
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("gram_schmidt expects a 2-D matrix")
    m, n = A.shape
    Q = np.zeros((m, n))
    R = np.zeros((n, n))
    V = A.copy()

    for j in range(n):
        norm = np.linalg.norm(V[:, j])
        R[j, j] = norm
        if norm > _EPS:
            Q[:, j] = V[:, j] / norm
        else:
            Q[:, j] = 0.0
            R[j, j] = 0.0
        for k in range(j + 1, n):
            R[j, k] = Q[:, j] @ V[:, k]
            V[:, k] -= R[j, k] * Q[:, j]

    return Q, R
