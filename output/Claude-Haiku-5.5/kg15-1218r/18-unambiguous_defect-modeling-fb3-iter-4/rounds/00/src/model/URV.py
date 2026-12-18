"""URV decomposition with column pivoting (rank-revealing ordering)."""

import numpy as np


def URV_factorization(A):
    """Compute a URV decomposition A = U @ R @ V.T.

    U is orthogonal (m x m) and built from Householder reflections,
    R is upper trapezoidal (m x n), and V is an n x n permutation matrix
    produced by column pivoting, which orders columns so that the
    largest remaining norms come first (rank-revealing structure).

    Returns (U, R, V).
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("URV factorization requires a 2-D matrix.")
    m, n = R.shape
    U = np.eye(m)
    perm = np.arange(n)

    for k in range(min(m, n)):
        # Column pivoting on the trailing block
        norms = np.linalg.norm(R[k:, k:], axis=0)
        j = k + int(np.argmax(norms))
        if j != k:
            R[:, [k, j]] = R[:, [j, k]]
            perm[[k, j]] = perm[[j, k]]

        if m - k <= 1:
            continue

        x = R[k:, k]
        normx = np.linalg.norm(x)
        if normx == 0.0:
            continue
        alpha = -normx if x[0] >= 0 else normx
        v = x.copy()
        v[0] -= alpha
        vnorm = np.linalg.norm(v)
        if vnorm == 0.0:
            continue
        v /= vnorm

        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
        U[:, k:] -= 2.0 * np.outer(U[:, k:] @ v, v)
        R[k + 1:, k] = 0.0

    V = np.eye(n)[:, perm]
    return U, R, V
