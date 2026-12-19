"""Decomposition service: maps algorithm codes to implementations."""

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization


# Registry: code -> (display name, implementation, output factor names).
# New algorithms can be added here without changing the CLI interface.
ALGORITHM_REGISTRY = {
    "LU": ("LU decomposition", LU_factorization, ("L", "U", "P")),
    "QR": ("QR decomposition (Gram-Schmidt)", gram_schmidt, ("Q", "R")),
    "HR": ("Orthogonal reduction (Householder)", householder_reflection, ("Q", "R")),
    "GR": ("Orthogonal reduction (Givens)", givens_rotation, ("Q", "R")),
    "URV": ("URV decomposition", URV_factorization, ("U", "R", "V")),
}


class DecompositionService:
    """Runs decomposition algorithms by code."""

    def __init__(self, default_data_path):
        self.default_data_path = default_data_path

    @staticmethod
    def available_algorithms():
        return list(ALGORITHM_REGISTRY.keys())

    @staticmethod
    def algorithm_name(code):
        return ALGORITHM_REGISTRY[code][0]

    @staticmethod
    def decompose(code, A):
        """Return a dict mapping factor names to matrices for algorithm `code`."""
        if code not in ALGORITHM_REGISTRY:
            raise ValueError(f"Unknown algorithm '{code}'.")
        _, func, factor_names = ALGORITHM_REGISTRY[code]
        factors = func(A)
        return dict(zip(factor_names, factors))
