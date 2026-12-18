"""URV decomposition (rank-revealing style, via column-pivoted Householder QR)."""

import numpy as np


def URV_factorization(A):
    """Compute the URV decomposition A = U @ R @ V.T.

    The factorization is obtained by Householder QR with column pivoting:
    A @ P = U @ R, where R is upper trapezoidal with its largest entries
    concentrated in the leading block (rank-revealing structure), U is
    orthogonal and V = P is a permutation matrix (orthogonal).

    Parameters
    ----------
    A : array_like, matrix (m x n)

    Returns
    -------
    (U, R, V) : U is m x m orthogonal, R is m x n upper trapezoidal,
                V is n x n orthogonal, and A = U @ R @ V.T.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("URV_factorization requires a 2-D matrix")

    m, n = R.shape
    U = np.eye(m)
    perm = np.arange(n)

    for k in range(min(m, n)):
        # Column pivoting: bring the column with the largest remaining norm to position k.
        sub = R[k:, k:]
        col_norms = np.sum(sub * sub, axis=0)
        p = k + int(np.argmax(col_norms))
        if p != k:
            R[:, [k, p]] = R[:, [p, k]]
            perm[[k, p]] = perm[[p, k]]

        if m - k >= 2:
            x = R[k:, k]
            norm_x = float(np.linalg.norm(x))
            if norm_x > 0.0:
                sign = 1.0 if x[0] >= 0 else -1.0
                alpha = -sign * norm_x
                v = x.copy()
                v[0] -= alpha
                norm_v = float(np.linalg.norm(v))
                if norm_v > 0.0:
                    v /= norm_v
                    R[k:, k:] -= 2.0 * np.outer(v, v @ R[k:, k:])
                    U[:, k:] -= 2.0 * np.outer(U[:, k:] @ v, v)
        R[k + 1:, k] = 0.0

    V = np.eye(n)[:, perm]
    return U, R, V
