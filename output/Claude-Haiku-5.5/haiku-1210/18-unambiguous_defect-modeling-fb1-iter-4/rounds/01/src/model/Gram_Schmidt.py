"""QR decomposition based on the (modified) Gram-Schmidt process."""

import numpy as np

_EPS = 1e-12


def _complete_basis_vector(Q_prev, m):
    """Return a unit vector orthogonal to the columns of Q_prev."""
    for idx in range(m):
        e = np.zeros(m)
        e[idx] = 1.0
        w = e - Q_prev @ (Q_prev.T @ e)
        norm = np.linalg.norm(w)
        if norm > 1e-10:
            return w / norm
    raise RuntimeError("Could not construct an orthonormal basis vector")


def gram_schmidt(A):
    """Compute a reduced QR factorization A = Q @ R using modified Gram-Schmidt.

    For an m x n matrix, Q is m x k with orthonormal columns and R is k x n
    upper-trapezoidal, where k = min(m, n).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("gram_schmidt expects a 2-D matrix")
    m, n = A.shape
    k = min(m, n)
    Q = np.zeros((m, k))
    R = np.zeros((k, n))

    for j in range(n):
        v = A[:, j].copy()
        for i in range(min(j, k)):
            R[i, j] = Q[:, i] @ v
            v -= R[i, j] * Q[:, i]
        if j < k:
            r = np.linalg.norm(v)
            R[j, j] = r
            if r > _EPS:
                Q[:, j] = v / r
            else:
                Q[:, j] = _complete_basis_vector(Q[:, :j], m)
    return Q, R
</content>
