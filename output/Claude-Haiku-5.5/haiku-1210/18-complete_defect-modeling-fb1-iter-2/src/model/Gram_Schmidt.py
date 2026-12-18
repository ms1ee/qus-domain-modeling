"""QR decomposition based on (modified) Gram-Schmidt orthogonalization."""

import numpy as np


def _orthonormal_complement(Q_prev, m):
    """Return a unit vector in R^m orthogonal to the orthonormal columns of Q_prev."""
    if Q_prev.shape[1] == 0:
        P = np.zeros((m, m))
    else:
        P = Q_prev @ Q_prev.T
    best = None
    best_norm = -1.0
    for t in range(m):
        e = np.zeros(m)
        e[t] = 1.0
        w = e - P[:, t]
        nw = np.linalg.norm(w)
        if nw > best_norm:
            best_norm = nw
            best = w
    return best / best_norm


def gram_schmidt(A):
    """Compute a QR factorization A = Q @ R using modified Gram-Schmidt.

    For an m x n matrix with k = min(m, n):
        Q: m x k with orthonormal columns
        R: k x n upper trapezoidal
    If m < n, Q is square and R is m x n. Columns that are linearly dependent
    are replaced by orthonormal vectors so Q always has orthonormal columns.

    Returns:
        (Q, R)
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("matrix must be two-dimensional")
    if not np.all(np.isfinite(A)):
        raise ValueError("matrix contains non-finite values")

    m, n = A.shape
    k = min(m, n)
    Q = np.zeros((m, k))
    R = np.zeros((k, n))
    W = A.copy()

    for j in range(k):
        norm0 = np.linalg.norm(A[:, j])
        for i in range(j):
            R[i, j] = Q[:, i] @ W[:, j]
            W[:, j] -= R[i, j] * Q[:, i]
        norm = np.linalg.norm(W[:, j])
        tol = 1e-12 * max(norm0, 1.0)
        if norm > tol:
            R[j, j] = norm
            Q[:, j] = W[:, j] / norm
        else:
            R[j, j] = 0.0
            Q[:, j] = _orthonormal_complement(Q[:, :j], m)

    if n > k:
        # Here k == m and Q is a complete orthonormal basis of R^m.
        R[:, k:] = Q.T @ A[:, k:]
    return Q, R
