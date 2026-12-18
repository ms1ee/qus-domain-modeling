"""URV decomposition computed with column-pivoted Householder QR."""
import numpy as np


def URV_factorization(A):
    """Compute A = U @ R @ V.T.

    U (m x m) is orthogonal, R (m x n) is upper triangular with the column
    norms ordered so that the leading diagonal entries reveal the rank, and
    V (n x n) is an orthogonal permutation matrix.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("URV_factorization expects a 2-D matrix")
    m, n = R.shape
    U = np.eye(m, dtype=float)
    perm = np.arange(n)

    for k in range(min(m, n)):
        # Pivot: bring the column with largest remaining norm to position k
        norms = np.linalg.norm(R[k:, k:], axis=0)
        p = k + int(np.argmax(norms))
        if p != k:
            R[:, [k, p]] = R[:, [p, k]]
            perm[[k, p]] = perm[[p, k]]

        if k >= m - 1:
            break
        x = R[k:, k]
        sign = 1.0 if x[0] >= 0 else -1.0
        alpha = -sign * np.linalg.norm(x)
        v = x.copy()
        v[0] -= alpha
        vnorm = np.linalg.norm(v)
        if vnorm < 1e-300:
            continue
        v /= vnorm
        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
        U[:, k:] -= 2.0 * np.outer(U[:, k:] @ v, v)
        R[k + 1:, k] = 0.0

    R = np.triu(R)
    V = np.eye(n, dtype=float)[:, perm]
    return U, R, V
