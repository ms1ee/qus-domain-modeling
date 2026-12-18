import numpy as np


def LU_factorization(A):
    """LU decomposition with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where P is a permutation matrix,
    L is unit lower triangular (m x k) and U is upper triangular (k x n),
    with k = min(m, n).
    """
    U = np.array(A, dtype=float, copy=True)
    if U.ndim != 2:
        raise ValueError("LU factorization requires a 2-D matrix")
    m, n = U.shape
    k = min(m, n)
    L = np.zeros((m, m))
    perm = np.arange(m)

    for j in range(k):
        # Partial pivoting: choose the largest magnitude entry in column j
        piv = j + int(np.argmax(np.abs(U[j:, j])))
        if piv != j:
            U[[j, piv], :] = U[[piv, j], :]
            L[[j, piv], :j] = L[[piv, j], :j]
            perm[[j, piv]] = perm[[piv, j]]

        if U[j, j] != 0.0:
            for i in range(j + 1, m):
                factor = U[i, j] / U[j, j]
                L[i, j] = factor
                U[i, :] -= factor * U[j, :]
        # Entries of U below the diagonal are eliminated exactly
        U[j + 1:, j] = 0.0

    for j in range(k):
        L[j, j] = 1.0

    L_out = L[:, :k]
    U_out = np.triu(U[:k, :])
    P = np.eye(m)[perm]
    return L_out, U_out, P
