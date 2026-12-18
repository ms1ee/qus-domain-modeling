"""QR decomposition via (modified) Gram-Schmidt orthogonalization."""

import numpy as np

_TOL = 1e-12


def _orthonormal_complement(Q, i, m):
    """Return a unit vector orthogonal to the first i columns of Q."""
    for idx in range(m):
        e = np.zeros(m)
        e[idx] = 1.0
        if i > 0:
            e = e - Q[:, :i] @ (Q[:, :i].T @ e)
            e = e - Q[:, :i] @ (Q[:, :i].T @ e)  # re-orthogonalize
        norm = np.linalg.norm(e)
        if norm > _TOL:
            return e / norm
    raise ValueError("could not construct orthonormal complement")


def gram_schmidt(A):
    """Reduced QR decomposition A = Q @ R using modified Gram-Schmidt.

    Parameters
    ----------
    A : array_like, shape (m, n)

    Returns
    -------
    Q : ndarray, shape (m, k)   with k = min(m, n); orthonormal columns
    R : ndarray, shape (k, n)   upper trapezoidal
    """
    V = np.array(A, dtype=float, copy=True)
    if V.ndim != 2:
        raise ValueError("gram_schmidt expects a 2-D matrix")
    m, n = V.shape
    k = min(m, n)
    Q = np.zeros((m, k))
    R = np.zeros((k, n))

    for i in range(k):
        v = V[:, i].copy()
        r_ii = np.linalg.norm(v)
        R[i, i] = r_ii
        if r_ii > _TOL:
            Q[:, i] = v / r_ii
        else:
            R[i, i] = 0.0
            Q[:, i] = _orthonormal_complement(Q, i, m)
        for j in range(i + 1, n):
            R[i, j] = Q[:, i] @ V[:, j]
            V[:, j] -= R[i, j] * Q[:, i]

    return Q, R
