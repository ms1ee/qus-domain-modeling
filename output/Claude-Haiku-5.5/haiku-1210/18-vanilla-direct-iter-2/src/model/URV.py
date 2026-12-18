"""URV decomposition via Householder QR with column pivoting."""

import numpy as np


def URV_factorization(A):
    """Compute A = U @ R @ V.T.

    U: (m, m) orthogonal
    R: (m, n) upper trapezoidal; rows beyond the numerical rank are zero and
       the leading r x r block is upper triangular and nonsingular.
    V: (n, n) permutation matrix (orthogonal)
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("URV_factorization expects a 2-D matrix.")
    m, n = R.shape
    U = np.eye(m, dtype=float)
    perm = np.arange(n)

    eps = np.finfo(float).eps
    scale = max(1.0, float(np.linalg.norm(R)))
    tol = eps * max(m, n) * scale

    r = 0
    for k in range(min(m, n)):
        norms = np.linalg.norm(R[k:, k:], axis=0)
        j = int(np.argmax(norms))
        if norms[j] <= tol:
            break

        # Column pivoting
        if j != 0:
            c = k + j
            R[:, [k, c]] = R[:, [c, k]]
            perm[[k, c]] = perm[[c, k]]

        # Householder reflection to zero R[k+1:, k]
        x = R[k:, k].copy()
        normx = float(np.linalg.norm(x))
        alpha = -normx if x[0] >= 0.0 else normx
        v = x.copy()
        v[0] -= alpha
        vn = float(np.linalg.norm(v))
        if vn > 0.0:
            v /= vn
            R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
            U[:, k:] -= 2.0 * np.outer(U[:, k:] @ v, v)
        R[k + 1:, k] = 0.0
        R[k, k] = alpha
        r += 1

    R = np.triu(R)
    R[r:, :] = 0.0

    V = np.zeros((n, n), dtype=float)
    V[perm, np.arange(n)] = 1.0
    return U, R, V
