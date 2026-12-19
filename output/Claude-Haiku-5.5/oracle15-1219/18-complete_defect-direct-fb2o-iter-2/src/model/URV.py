"""URV decomposition: A = U @ R @ V.T with R upper trapezoidal.

Construction:
1. Column-pivoted Householder QR:  A @ P = Q1 @ B   (B upper trapezoidal)
2. Complete the orthogonal decomposition of B with a row-and-column
   reversed Householder QR (an RQ-type factorization):  B = R @ Z.T
3. Combine: U = Q1, R = R (upper trapezoidal), V = P @ Z.
"""

import numpy as np

from model.HouseHold import householder_qr, householder_step


def URV_factorization(A):
    """Compute the URV decomposition of A.

    Returns (U, R, V) with U (m x m) and V (n x n) orthogonal,
    R (m x n) upper trapezoidal, and A = U @ R @ V.T.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV decomposition requires a 2-D matrix")
    m, n = A.shape

    # Step 1: column-pivoted Householder QR.
    B = A.copy()
    Q1 = np.eye(m, dtype=float)
    perm = np.arange(n)
    for k in range(min(m, n)):
        norms = np.sum(B[k:, k:] ** 2, axis=0)
        p = k + int(np.argmax(norms))
        if p != k:
            B[:, [k, p]] = B[:, [p, k]]
            perm[[k, p]] = perm[[p, k]]
        householder_step(B, Q1, k)

    # Permutation matrix: A @ Pmat == A[:, perm]
    Pmat = np.zeros((n, n), dtype=float)
    Pmat[perm, np.arange(n)] = 1.0

    # Step 2: complete the orthogonal decomposition B = R @ Z.T.
    if m >= n:
        # B's bottom m-n rows are zero; work on the square upper triangular block.
        S = B[:n, :n]
        Qp, Rp = householder_qr(S.T[::-1, ::-1])
        Ts = Rp.T[::-1, ::-1]
        Z = Qp[::-1, ::-1]
        R_out = np.zeros((m, n), dtype=float)
        R_out[:n, :] = Ts
    else:
        # Wide case: RQ-type factorization of the full m x n trapezoidal block.
        Qp, Rp = householder_qr(B.T[::-1, ::-1])
        R_out = Rp.T[::-1, ::-1]
        Z = Qp[::-1, ::-1]

    # Clean up numerically negligible entries outside the trapezoidal structure.
    R_out = np.triu(R_out) if m >= n else R_out
    R_out = np.where(np.abs(R_out) < 1e-14 * max(1.0, float(np.max(np.abs(A)))), 0.0, R_out)

    V = Pmat @ Z
    return Q1, R_out, V
