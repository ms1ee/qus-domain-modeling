import numpy as np


def URV_factorization(A):
    """URV decomposition using Householder QR with column pivoting.

    Returns (U, R, V) such that A = U @ R @ V.T, where U (m x m) and
    V (n x n) are orthogonal and R (m x n) is upper triangular with the
    column norms pivoted so that the rank is revealed.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("matrix must be two-dimensional")
    m, n = R.shape
    U = np.eye(m)
    perm = np.arange(n)

    for k in range(min(m, n)):
        sub = R[k:, k:]
        col_norms = np.sum(sub * sub, axis=0)
        p_local = int(np.argmax(col_norms))
        p = k + p_local
        if p != k:
            R[:, [k, p]] = R[:, [p, k]]
            perm[[k, p]] = perm[[p, k]]

        x = R[k:, k].copy()
        norm_x = float(np.linalg.norm(x))
        if norm_x == 0.0:
            continue
        sign = 1.0 if x[0] >= 0 else -1.0
        alpha = -sign * norm_x
        v = x
        v[0] -= alpha
        norm_v = float(np.linalg.norm(v))
        if norm_v == 0.0:
            continue
        v /= norm_v

        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
        U[:, k:] -= 2.0 * np.outer(U[:, k:] @ v, v)

    R = np.triu(R)

    # Permutation matrix V: A @ V = U @ R  =>  A = U @ R @ V.T
    V = np.zeros((n, n))
    V[perm, np.arange(n)] = 1.0
    return U, R, V
