"""URV decomposition: A = U @ R @ V.T."""

import numpy as np

from .HouseHold import householder_reflection


def URV_factorization(A):
    """Compute the URV decomposition A = U @ R @ V.T.

    The factorization is obtained in two steps:
      1. Householder QR: A = Q1 @ R1 (R1 upper trapezoidal).
      2. Right-side Householder reduction (RQ-type) of R1 to an upper
         trapezoidal T with orthogonal V: R1 = T @ V.T.

    Parameters
    ----------
    A : array_like, shape (m, n)

    Returns
    -------
    (U, R, V) : U is (m, m) orthogonal, R is (m, n) upper trapezoidal,
        V is (n, n) orthogonal, such that A = U @ R @ V.T.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV decomposition requires a 2-D matrix")

    m, n = A.shape
    k = min(m, n)

    U, R1 = householder_reflection(A)
    T = R1[:k, :].copy()
    V = np.eye(n)

    # Process rows bottom-up; each row is reduced using columns 0..i only,
    # which keeps previously zeroed entries zero.
    for i in range(k - 1, -1, -1):
        L = i + 1
        r = T[i, :L].copy()
        nr = np.linalg.norm(r)
        if nr == 0.0:
            continue
        alpha = -np.sign(r[-1]) * nr if r[-1] != 0.0 else -nr
        v = r.copy()
        v[-1] -= alpha
        vn = v @ v
        if vn == 0.0:
            continue
        w = 2.0 * v / vn
        # Right-multiply T and V by H = I - 2 v v^T / (v^T v) on columns 0..i.
        T[:, :L] -= np.outer(T[:, :L] @ v, w)
        V[:, :L] -= np.outer(V[:, :L] @ v, w)

    T = np.triu(T)
    R = np.zeros((m, n))
    R[:k, :] = T
    return U, R, V
