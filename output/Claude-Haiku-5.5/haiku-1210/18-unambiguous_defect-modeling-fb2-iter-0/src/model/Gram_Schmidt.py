"""QR decomposition based on (modified) Gram-Schmidt orthogonalization."""

import numpy as np

_DEP_TOL = 1e-10
_COMPLETE_TOL = 1e-8


def _complete_basis_vector(Q_prev, m):
    """Return a unit vector orthogonal to the columns of Q_prev."""
    for i in range(m):
        e = np.zeros(m)
        e[i] = 1.0
        w = e.copy()
        for _ in range(2):  # re-orthogonalization for stability
            if Q_prev.shape[1] > 0:
                w -= Q_prev @ (Q_prev.T @ w)
        norm = np.linalg.norm(w)
        if norm > _COMPLETE_TOL:
            return w / norm
    raise ValueError("could not complete orthonormal basis")


def gram_schmidt(A):
    """Compute a reduced QR decomposition A = Q @ R using Gram-Schmidt.

    Q has orthonormal columns (m x k) and R is upper triangular (k x n),
    with k = min(m, n). Linearly dependent columns are replaced by new
    orthonormal vectors so that Q always has orthonormal columns.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("QR decomposition requires a 2-D matrix")
    m, n = A.shape
    k = min(m, n)
    Q = np.zeros((m, k))

    for j in range(k):
        v = A[:, j].copy()
        original_norm = np.linalg.norm(A[:, j])
        for i in range(j):
            v -= (Q[:, i] @ v) * Q[:, i]
        norm = np.linalg.norm(v)
        if norm > _DEP_TOL * max(original_norm, 1.0):
            Q[:, j] = v / norm
        else:
            Q[:, j] = _complete_basis_vector(Q[:, :j], m)

    R = np.triu(Q.T @ A)
    return Q, R
