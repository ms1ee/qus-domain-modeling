"""URV decomposition: A = U @ R @ V.T with U, V orthogonal and R upper triangular."""

import numpy as np

from model.HouseHold import householder_reflection


def _pivoted_householder_qr(A):
    """Column-pivoted Householder QR: A[:, perm] = Q @ R1, R1 upper trapezoidal."""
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

        if m - k > 1:
            x = R[k:, k]
            norm_x = float(np.linalg.norm(x))
            if norm_x == 0.0:
                continue
            alpha = -np.copysign(norm_x, x[0])
            v = x.copy()
            v[0] -= alpha
            v_norm = float(np.linalg.norm(v))
            if v_norm == 0.0:
                continue
            v /= v_norm
            R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
            R[k + 1:, k] = 0.0
            Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)

    return Q, np.triu(R), perm


def URV_factorization(A):
    """Compute the URV factorization A = U @ R @ V.T.

    Returns (U, R, V) where U (m x m) and V (n x n) are orthogonal and
    R (m x n) is upper trapezoidal. The pivoted QR step places the numerically
    significant part of the matrix in the leading rows of R.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("matrix must be two-dimensional")
    n = A.shape[1]

    # Step 1: A P = Q1 R1 (column-pivoted QR).
    Q1, R1, perm = _pivoted_householder_qr(A)
    P = np.eye(n)[:, perm]

    # Step 2: RQ-style decomposition of R1 via QR of the flipped transpose:
    # R1 = Rup @ Z.T, with Rup upper trapezoidal and Z orthogonal.
    Qa, Ra = householder_reflection(np.flip(R1.T))
    Rup = np.triu(np.flip(Ra.T))
    Z = np.flip(Qa)

    U = Q1
    R = Rup
    V = P @ Z
    return U, R, V
