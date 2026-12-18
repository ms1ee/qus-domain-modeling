"""URV decomposition using column-pivoted Householder reduction."""
import numpy as np


def URV_factorization(A):
    """Return (U, R, V) with A = U @ R @ V.T.

    U is orthogonal (m x m), R is upper triangular (m x n) whose rows beyond
    the numerical rank are zero, and V is a permutation matrix (n x n) produced
    by column pivoting, which makes the rank structure visible in R.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("URV factorization requires a two-dimensional matrix")
    m, n = R.shape
    U = np.eye(m)
    perm = np.arange(n)
    eps = np.finfo(float).eps
    tol = max(m, n) * eps * max(float(np.linalg.norm(R)), 1.0)

    rank = 0
    for k in range(min(m, n)):
        norms = np.linalg.norm(R[k:, k:], axis=0)
        p_local = int(np.argmax(norms))
        if norms[p_local] <= tol:
            break
        p = k + p_local
        if p != k:
            R[:, [k, p]] = R[:, [p, k]]
            perm[[k, p]] = perm[[p, k]]

        x = R[k:, k].copy()
        normx = float(np.linalg.norm(x))
        alpha = -np.copysign(normx, x[0])
        v = x.copy()
        v[0] -= alpha
        vnorm = float(np.linalg.norm(v))
        if vnorm == 0.0:
            break
        v /= vnorm
        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
        U[:, k:] -= 2.0 * np.outer(U[:, k:] @ v, v)
        R[k + 1:, k] = 0.0
        rank += 1

    R[rank:, :] = 0.0
    R = np.triu(R)
    V = np.eye(n)[:, perm]
    return U, R, V
