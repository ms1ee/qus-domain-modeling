"""QR decomposition based on (modified) Gram-Schmidt orthogonalization."""
import numpy as np

_EPS = 1e-12


def gram_schmidt(A):
    """Reduced QR decomposition A = Q @ R.

    A must have at least as many rows as columns. Q is m x n with
    orthonormal columns and R is n x n upper triangular. Columns that are
    linearly dependent on earlier columns yield a zero column in Q and a
    zero diagonal entry in R.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("gram_schmidt expects a 2-D matrix")
    m, n = A.shape
    if m < n:
        raise ValueError("Gram-Schmidt QR requires rows >= columns")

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
        for k in range(j + 1, n):
            R[j, k] = Q[:, j] @ V[:, k]
            V[:, k] -= R[j, k] * Q[:, j]

    return Q, R
