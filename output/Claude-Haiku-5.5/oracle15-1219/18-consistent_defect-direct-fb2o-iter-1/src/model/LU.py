import numpy as np


def LU_factorization(A):
    """
    LU factorization with partial pivoting.

    Returns (L, U, P) such that P @ A = L @ U, where
      L is unit lower trapezoidal (m x k),
      U is upper trapezoidal (k x n),
      P is the permutation matrix (m x m), k = min(m, n).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("LU factorization requires a 2-D matrix")
    m, n = A.shape
    k = min(m, n)

    U = A.copy()
    L = np.eye(m, k)
    perm = np.arange(m)

    for j in range(k):
        p = j + int(np.argmax(np.abs(U[j:, j])))
        if p != j:
            U[[j, p], :] = U[[p, j], :]
            L[[j, p], :j] = L[[p, j], :j]
            perm[[j, p]] = perm[[p, j]]
        pivot = U[j, j]
        if pivot != 0.0:
            for i in range(j + 1, m):
                L[i, j] = U[i, j] / pivot
                U[i, j:] -= L[i, j] * U[j, j:]

    U = np.triu(U)[:k, :]
    P = np.eye(m)[perm]
    return L, U, P
