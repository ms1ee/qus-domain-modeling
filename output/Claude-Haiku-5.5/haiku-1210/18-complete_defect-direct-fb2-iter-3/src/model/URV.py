"""URV decomposition: A = U @ R @ V.T using column-pivoted Householder QR."""

import numpy as np

from .HouseHold import householder_vector


def _column_pivoted_qr(A):
    """Return (Q, R, perm) with A[:, perm] = Q @ R, Q orthogonal, R upper trapezoidal."""
    R = np.array(A, dtype=float, copy=True)
    m, n = R.shape
    Q = np.eye(m)
    perm = np.arange(n)

    for k in range(min(m, n)):
        norms = np.sum(R[k:, k:] ** 2, axis=0)
        j = k + int(np.argmax(norms))
        if j != k:
            R[:, [k, j]] = R[:, [j, k]]
            perm[[k, j]] = perm[[j, k]]

        x = R[k:, k]
        if np.all(x[1:] == 0.0):
            continue
        v = householder_vector(x)
        R[k:, k:] -= 2.0 * np.outer(v, v @ R[k:, k:])
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)
        R[k + 1:, k] = 0.0

    return Q, R, perm


def URV_factorization(A):
    """Compute the URV decomposition A = U @ R @ V.T.

    Steps:
      1. Column-pivoted QR: A[:, perm] = Q1 @ R1 (rank-revealing).
      2. Determine numerical rank r from the diagonal of R1.
      3. QR of the leading r rows of R1 transposed, which makes the leading
         r x r block of R lower triangular and the top-right block zero.

    Returns (U, R, V) with U (m x m) and V (n x n) orthogonal, R (m x n)
    having a lower triangular leading r x r block, and A = U @ R @ V.T.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2 or A.size == 0:
        raise ValueError("URV decomposition requires a non-empty 2-D matrix.")

    m, n = A.shape
    Q1, R1, perm = _column_pivoted_qr(A)
    E = np.eye(n)[:, perm]  # A @ E == A[:, perm]

    diag = np.abs(np.diag(R1))
    if diag.size == 0 or diag[0] == 0.0:
        r = 0
    else:
        tol = max(m, n) * np.finfo(float).eps * diag[0]
        r = int(np.sum(diag > tol))

    if r == 0:
        Q2 = np.eye(n)
        M = R1
    else:
        T = R1[:r, :]
        Q2, _ = np.linalg.qr(T.T, mode="complete")  # Q2: n x n
        M = R1 @ Q2

    U = Q1
    R = M
    V = E @ Q2
    return U, R, V
