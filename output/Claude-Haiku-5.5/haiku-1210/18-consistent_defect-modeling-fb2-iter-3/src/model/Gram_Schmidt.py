"""QR decomposition based on (modified) Gram-Schmidt orthogonalization."""
import numpy as np


def _complement_vector(Q_prev, m):
    """Return a unit vector of length m orthogonal to the orthonormal columns of Q_prev."""
    for t in range(m):
        e = np.zeros(m)
        e[t] = 1.0
        for _ in range(2):  # re-orthogonalize for numerical stability
            for q in Q_prev.T:
                e -= (q @ e) * q
        norm = np.linalg.norm(e)
        if norm > 1e-8:
            return e / norm
    return np.zeros(m)


def gram_schmidt(A):
    """Reduced QR decomposition A = Q @ R via modified Gram-Schmidt.

    Q has shape (m, k) and R has shape (k, n), with k = min(m, n).
    Rank-deficient columns are replaced by orthonormal vectors so Q stays orthonormal
    and the factorization still satisfies A = Q @ R.
    """
    A = np.array(A, dtype=float)
    if A.ndim != 2:
        raise ValueError("QR decomposition requires a 2-D matrix")
    m, n = A.shape
    k = min(m, n)
    Q = np.zeros((m, k))
    R = np.zeros((k, n))
    tol = 1e-12 * max(1.0, np.linalg.norm(A))

    for j in range(n):
        v = A[:, j].copy()
        for i in range(min(j, k)):
            R[i, j] = Q[:, i] @ v
            v -= R[i, j] * Q[:, i]
        if j < k:
            r = np.linalg.norm(v)
            if r > tol:
                Q[:, j] = v / r
                R[j, j] = r
            else:
                R[j, j] = 0.0
                Q[:, j] = _complement_vector(Q[:, :j], m)

    return Q, R
