"""QR decomposition based on (modified) Gram-Schmidt orthogonalization."""

import numpy as np


def _as_matrix(A):
    arr = np.asarray(A, dtype=float)
    if arr.ndim != 2 or arr.size == 0:
        raise ValueError("A must be a non-empty 2-D matrix")
    return arr


def _orthonormal_complement(B, m):
    """Return a unit vector of length m orthogonal to the orthonormal columns of B."""
    for idx in range(m):
        e = np.zeros(m)
        e[idx] = 1.0
        w = e.copy()
        for _ in range(2):  # re-orthogonalize for numerical stability
            w -= B @ (B.T @ w)
        nrm = np.linalg.norm(w)
        if nrm > 1e-8:
            return w / nrm
    raise RuntimeError("could not construct an orthonormal vector")


def gram_schmidt(A):
    """Return (Q, R) with A = Q @ R.

    For an m x n input, Q is m x k with orthonormal columns and R is k x n
    upper-trapezoidal, where k = min(m, n). Columns that are numerically
    dependent on earlier ones are replaced by an orthonormal completion, so
    Q always has orthonormal columns.
    """
    A = _as_matrix(A)
    m, n = A.shape
    k = min(m, n)
    tol = 1e-12 * max(1.0, float(np.linalg.norm(A)))

    Q = np.zeros((m, k))
    R = np.zeros((k, n))

    for j in range(n):
        v = A[:, j].copy()
        for i in range(min(j, k)):
            R[i, j] = Q[:, i] @ v
            v -= R[i, j] * Q[:, i]

        if j < k:
            r = float(np.linalg.norm(v))
            if r > tol:
                R[j, j] = r
                Q[:, j] = v / r
            else:
                R[j, j] = 0.0
                Q[:, j] = _orthonormal_complement(Q[:, :j], m)
    return Q, R
