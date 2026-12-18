"""URV decomposition computed via Householder QR with column pivoting."""

import numpy as np


def URV_factorization(A):
    """Compute a URV decomposition A = U @ R @ V.T.

    U is an m x m orthogonal matrix, R is an m x n upper trapezoidal matrix
    (upper triangular when m >= n is considered), and V is an n x n
    permutation matrix (orthogonal) produced by column pivoting.
    Returns (U, R, V).
    """
    R = np.array(A, dtype=float)
    if R.ndim != 2:
        raise ValueError("URV factorization requires a 2-D matrix")
    m, n = R.shape
    U = np.eye(m)
    perm = np.arange(n)

    for k in range(min(m, n)):
        # Column pivoting: bring the column with the largest remaining norm to position k
        norms = np.linalg.norm(R[k:, k:], axis=0)
        p = k + int(np.argmax(norms))
        if p != k:
            R[:, [k, p]] = R[:, [p, k]]
            perm[[k, p]] = perm[[p, k]]

        if k == m - 1:
            break

        x = R[k:, k]
        norm_x = np.linalg.norm(x)
        if norm_x == 0.0:
            continue
        alpha = -norm_x if x[0] >= 0 else norm_x
        v = x.copy()
        v[0] -= alpha
        vnorm = np.linalg.norm(v)
        if vnorm == 0.0:
            continue
        v /= vnorm

        R[k:, k:] -= 2.0 * np.outer(v, v @ R[k:, k:])
        U[:, k:] -= 2.0 * np.outer(U[:, k:] @ v, v)
        R[k + 1:, k] = 0.0

    R = np.triu(R)

    # Permutation matrix V with A @ V = U @ R  =>  A = U @ R @ V.T
    V = np.zeros((n, n))
    for j in range(n):
        V[perm[j], j] = 1.0

    return U, R, V
