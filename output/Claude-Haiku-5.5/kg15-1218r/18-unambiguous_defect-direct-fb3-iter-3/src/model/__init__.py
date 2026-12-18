"""Matrix decomposition algorithms.

Each algorithm lives in its own module and exposes a single public function:
    LU.LU_factorization(A)              -> (L, U, P)
    Gram_Schmidt.gram_schmidt(A)        -> (Q, R)
    HouseHold.householder_reflection(A) -> (Q, R)
    Givens.givens_rotation(A)           -> (Q, R)
    URV.URV_factorization(A)            -> (U, R, V)
"""
