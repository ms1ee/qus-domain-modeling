"""QR decomposition based on (modified) Gram-Schmidt orthogonalization."""

import numpy as np


def _complete_vector(Q_part, m):
    """Return a unit vector orthogonal to the columns of Q_part."""
    for t in range(m):
        e = np.zeros(m)
        e[t] = 1.0
        v = e.copy()
        for _ in range(2):  # re-orthogonalize for numerical stability
            v = v - Q_part @ (Q_part.T @ v)
        nrm = np.linalg.norm(v)
        if nrm > 1e-8:
            return v / nrm
    raise RuntimeError("could not complete orthonormal basis")


def gram_schmidt(A):
    """Compute the reduced QR decomposition A = Q @ R via Gram-Schmidt.

    Parameters
    ----------
    A : array_like, shape (m, n)

    Returns
    -------
    (Q, R) : Q is (m, k) with orthonormal columns, R is (k, n) upper
        trapezoidal, where k = min(m, n). A = Q @ R.
        For rank-deficient input, Q is completed to an orthonormal set.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("QR decomposition requires a 2-D matrix")

    m, n = A.shape
    k = min(m, n)
    Q = np.zeros((m, k))
    R = np.zeros((k, n))
    tol = 1e-12 * max(1.0, np.linalg.norm(A))

    count = 0  # number of orthonormal vectors accepted so far
    for j in range(n):
        v = A[:, j].copy()
        # Modified Gram-Schmidt projections
        for i in range(count):
            R[i, j] = Q[:, i] @ v
            v -= R[i, j] * Q[:, i]
        # Second pass for numerical stability
        for i in range(count):
            c = Q[:, i] @ v
            R[i, j] += c
            v -= c * Q[:, i]

        if count < k:
            nrm = np.linalg.norm(v)
            if nrm > tol:
                R[count, j] = nrm
                Q[:, count] = v / nrm
                count += 1

    # Complete Q with orthonormal vectors if the input was rank-deficient.
    for c in range(count, k):
        Q[:, c] = _complete_vector(Q[:, :c], m)

    return Q, R
