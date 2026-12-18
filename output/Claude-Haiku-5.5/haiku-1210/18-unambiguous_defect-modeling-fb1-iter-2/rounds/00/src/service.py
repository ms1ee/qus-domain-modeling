import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.auxiliary import rank_of_matrix

VERSION_TAG = "1.0"


class DecompositionAlgorithm:
    def __init__(self, code, fullName, function, factor_names, reconstruct):
        self.code = code
        self.fullName = fullName
        self.function = function
        self.factor_names = tuple(factor_names)
        self.reconstruct = reconstruct

    def run(self, A):
        return self.function(A)


class DecompositionResult:
    def __init__(self, algorithmCode, rank, factors, reconstruction_error, verified):
        self.algorithmCode = algorithmCode
        self.rank = rank
        self.factors = factors  # list of (name, numpy.ndarray)
        self.reconstruction_error = reconstruction_error
        self.verified = verified


class VerificationTest:
    def __init__(self, tolerance=1e-8):
        self.tolerance = tolerance
        self.passed = False

    def run(self, algorithm, A, factor_values):
        reconstructed = algorithm.reconstruct(factor_values)
        error = float(np.max(np.abs(reconstructed - A))) if A.size else 0.0
        self.passed = bool(error <= self.tolerance * max(1.0, float(np.max(np.abs(A))) if A.size else 1.0))
        return self.passed, error


def _reconstruct_lu(f):
    L, U, P = f
    return P.T @ L @ U


def _reconstruct_qr(f):
    Q, R = f
    return Q @ R


def _reconstruct_urv(f):
    U, R, V = f
    return U @ R @ V.T


class DecompositionService:
    serviceName = "Matrix Decomposition Service"

    def __init__(self):
        self._algorithms = {}
        self.verifier = VerificationTest()
        self.register(DecompositionAlgorithm(
            "LU", "LU decomposition with partial pivoting", LU_factorization,
            ("L", "U", "P"), _reconstruct_lu))
        self.register(DecompositionAlgorithm(
            "QR", "QR decomposition based on Gram-Schmidt", gram_schmidt,
            ("Q", "R"), _reconstruct_qr))
        self.register(DecompositionAlgorithm(
            "HR", "Orthogonal reduction based on Householder Reduction", householder_reflection,
            ("Q", "R"), _reconstruct_qr))
        self.register(DecompositionAlgorithm(
            "GR", "Orthogonal reduction based on Givens Reduction", givens_rotation,
            ("Q", "R"), _reconstruct_qr))
        self.register(DecompositionAlgorithm(
            "URV", "URV decomposition", URV_factorization,
            ("U", "R", "V"), _reconstruct_urv))

    def register(self, algorithm):
        """Adds an algorithm; existing codes are unaffected by new registrations."""
        self._algorithms[algorithm.code.upper()] = algorithm

    def available_codes(self):
        return list(self._algorithms.keys())

    def get_algorithm(self, code):
        key = str(code).upper()
        if key not in self._algorithms:
            raise ValueError(f"unknown algorithm: {code}")
        return self._algorithms[key]

    def decompose(self, code, A):
        algorithm = self.get_algorithm(code)
        A = np.asarray(A, dtype=float)
        values = algorithm.run(A)
        factors = [(name, np.asarray(m)) for name, m in zip(algorithm.factor_names, values)]
        verified, error = self.verifier.run(algorithm, A, [m for _, m in factors])
        rank = rank_of_matrix(A)
        return DecompositionResult(algorithm.code, rank, factors, error, verified)
