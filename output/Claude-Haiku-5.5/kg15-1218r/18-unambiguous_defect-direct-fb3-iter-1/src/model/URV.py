"""URV decomposition (complete orthogonal decomposition).

A = U @ R @ V.T, where U and V are orthogonal and R has its nonzero
(upper triangular) block in the top-right corner, with rank(A) nonzero rows.
"""

import numpy as np


def URV_factorization(A):
    """Compute A = U @ R @ V.T.

    Steps:
      1. Column-pivoted Householder QR: A @ Pi = Q @ [R1; 0]
         with rank-revealing column pivoting.
      2. Row-wise Householder reduction (RQ style) of R1 so that
         R1 @ Vr = [0, T] with T upper triangular.

    Parameters
    ----------
    A : array_like, shape (m, n)

    Returns
    -------
    (U, R, V) : U (m, m) orthogonal, R (m, n) with nonzero block only in
                the first rank(A) rows, V (n, n) orthogonal.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV_factorization requires a two-dimensional matrix")
    m, n = A.shape

    eps = np.finfo(float).eps
    scale = max(1.0, float(np.max(np.abs(A)))) if A.size else 1.0
    tol = max(m, n) * eps * scale

    # Step 1: column-pivoted Householder QR.
    Q = np.eye(m)
    R = A.copy()
    perm = np.arange(n)
    r = 0

    for k in range(min(m, n)):
        col_norms = np.linalg.norm(R[k:, k:], axis=0)
        j = int(np.argmax(col_norms))
        if col_norms[j] <= tol:
            break
        j += k
        if j != k:
            R[:, [k, j]] = R[:, [j, k]]
            perm[[k, j]] = perm[[j, k]]

        x = R[k:, k].copy()
        nx = np.linalg.norm(x)
        alpha = -nx if x[0] >= 0 else nx
        v = x
        v[0] -= alpha
        vn = np.linalg.norm(v)
        if vn > 0.0:
            v /= vn
            R[k:, k:] -= 2.0 * np.outer(v, v @ R[k:, k:])
            Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)
        R[k + 1:, k] = 0.0
        r += 1

    R[r:, :] = 0.0

    Rfull = np.zeros((m, n))
    if r == 0:
        Pi = np.eye(n)[:, perm]
        return Q, Rfull, Pi

    # Step 2: RQ-style reduction of the top r rows, from the right.
    B = R[:r, :].copy()
    Vr = np.eye(n)
    for i in range(r - 1, -1, -1):
        k = n - r + i
        x = B[i, :k + 1].copy()
        nx = np.linalg.norm(x)
        if nx == 0.0:
            continue
        alpha = -nx if x[k] >= 0 else nx
        v = x.copy()
        v[k] -= alpha
        vn = np.linalg.norm(v)
        if vn == 0.0:
            continue
        v /= vn
        # B <- B H, Vr <- Vr H on the first k+1 columns
        B[:, :k + 1] -= 2.0 * np.outer(B[:, :k + 1] @ v, v)
        Vr[:, :k + 1] -= 2.0 * np.outer(Vr[:, :k + 1] @ v, v)

    B[:, :n - r] = 0.0
    Rfull[:r, :] = B

    # A @ Pi = Q @ Rfull @ Vr.T  =>  A = Q @ Rfull @ (Pi @ Vr).T
    Pi = np.eye(n)[:, perm]
    V = Pi @ Vr
    return Q, Rfull, V
