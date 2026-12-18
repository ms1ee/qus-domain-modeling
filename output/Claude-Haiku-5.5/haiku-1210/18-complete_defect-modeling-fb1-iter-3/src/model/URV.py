"""URV decomposition based on column-pivoted Householder QR."""

import numpy as np

from model.HouseHold import householder_step, householder_reflection


def _pivoted_qr(A):
    """Column-pivoted Householder QR: A[:, perm] = Q @ R."""
    R = np.array(A, dtype=float, copy=True)
    m, n = R.shape
    Q = np.eye(m)
    perm = np.arange(n)
    for k in range(min(m, n)):
        norms = np.sum(R[k:, k:] ** 2, axis=0)
        p = k + int(np.argmax(norms))
        if p != k:
            R[:, [k, p]] = R[:, [p, k]]
            perm[[k, p]] = perm[[p, k]]
        if k < m - 1:
            householder_step(R, Q, k)
    R = np.triu(R)
    return Q, R, perm


def URV_factorization(A):
    """Compute the URV factorization A = U @ R @ V.T.

    U (m x m) and V (n x n) are orthogonal and R (m x n) is lower
    triangular (the rank-revealing ordering comes from column pivoting).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV factorization requires a 2-D matrix")
    m, n = A.shape

    # Step 1: A[:, perm] = Q1 @ R1 (R1 upper trapezoidal)
    Q1, R1, perm = _pivoted_qr(A)

    # Step 2: R1.T = Q2 @ R2  =>  R1 = R2.T @ Q2.T
    Q2, R2 = householder_reflection(R1.T)

    U = Q1
    R = R2.T.copy()  # m x n, lower triangular

    # Permutation matrix P with (A @ P)[:, j] = A[:, perm[j]]
    P = np.zeros((n, n))
    P[perm, np.arange(n)] = 1.0

    V = P @ Q2
    return U, R, V
