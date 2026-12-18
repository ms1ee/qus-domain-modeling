"""URV decomposition: A = U @ R @ V.T.

U and V are orthogonal, and R is block lower-triangular with the leading
r x r block (r = numerical rank) lower triangular and all other entries zero.
"""

import numpy as np

from model.HouseHold import householder_reflection, householder_vector


def URV_factorization(A):
    """Return (U, R, V) such that A = U @ R @ V.T."""
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV factorization requires a 2-D matrix.")
    m, n = A.shape
    if m == 0 or n == 0:
        raise ValueError("URV factorization requires a non-empty matrix.")
    k = min(m, n)

    # Step 1: Householder QR with column pivoting: A P = U T
    T = A.copy()
    U = np.eye(m)
    perm = np.arange(n)
    for j in range(k):
        norms = np.linalg.norm(T[j:, j:], axis=0)
        p = j + int(np.argmax(norms))
        if p != j:
            T[:, [j, p]] = T[:, [p, j]]
            perm[[j, p]] = perm[[p, j]]
        v, beta = householder_vector(T[j:, j])
        if beta != 0.0:
            T[j:, j:] -= beta * np.outer(v, v @ T[j:, j:])
            U[:, j:] -= beta * np.outer(U[:, j:] @ v, v)
        T[j + 1:, j] = 0.0

    # Step 2: numerical rank from the pivoted diagonal
    norm_A = float(np.linalg.norm(A))
    tol = max(m, n) * np.finfo(float).eps * norm_A
    r = 0
    while r < k and abs(T[r, r]) > tol:
        r += 1

    R = np.zeros((m, n))
    if r == 0:
        Q2 = np.eye(n)
    else:
        # M = T[:r, :] = [L 0] Q2^T, obtained from QR of M^T
        M = T[:r, :]
        Q2, R2 = householder_reflection(M.T)
        L = R2[:r, :r].T
        R[:r, :r] = L

    # Step 3: assemble V so that A = U R V^T with V = P Q2
    Pm = np.zeros((n, n))
    Pm[perm, np.arange(n)] = 1.0
    V = Pm @ Q2
    return U, R, V
