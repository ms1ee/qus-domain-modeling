"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

    --model  one of LU, QR, HR, GR, URV (required)
    --input  path to a matrix TXT file (optional; defaults to ../data/matrix.txt)
"""

import argparse
import os
import sys

import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.matrixFromFile import load_array, SUPPORTED_MODELS
from utils.auxiliary import print_array, rank_of_matrix

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_DATA_PATH = os.path.normpath(os.path.join(BASE_DIR, "..", "data", "matrix.txt"))
VERIFY_TOLERANCE = 1e-8


class DecompositionResult:
    """Holds the factors produced by an algorithm and its verification status."""

    def __init__(self, algorithm_name, factors, labels, is_verified):
        self.algorithm_name = algorithm_name
        self.factors = factors
        self.labels = labels
        self.isVerified = is_verified


class DecompositionAlgorithm:
    """Describes one decomposition algorithm and how to verify it."""

    def __init__(self, name, function, labels, verify):
        self.name = name
        self.function = function
        self.labels = labels
        self.verify = verify

    def run(self, A):
        factors = self.function(A)
        verified = bool(self.verify(A, factors))
        return DecompositionResult(self.name, factors, self.labels, verified)


def _verify_lu(A, factors):
    L, U, P = factors
    return np.allclose(P @ A, L @ U, atol=VERIFY_TOLERANCE)


def _verify_qr(A, factors):
    Q, R = factors
    return np.allclose(Q @ R, A, atol=VERIFY_TOLERANCE)


def _verify_urv(A, factors):
    U, R, V = factors
    return np.allclose(U @ R @ V.T, A, atol=VERIFY_TOLERANCE)


class DecompositionService:
    """Registry and dispatcher for all decomposition algorithms."""

    def __init__(self):
        self._algorithms = {}
        self.register(DecompositionAlgorithm("LU", LU_factorization, ("L", "U", "P"), _verify_lu))
        self.register(DecompositionAlgorithm("QR", gram_schmidt, ("Q", "R"), _verify_qr))
        self.register(DecompositionAlgorithm("HR", householder_reflection, ("Q", "R"), _verify_qr))
        self.register(DecompositionAlgorithm("GR", givens_rotation, ("Q", "R"), _verify_qr))
        self.register(DecompositionAlgorithm("URV", URV_factorization, ("U", "R", "V"), _verify_urv))

    def register(self, algorithm):
        self._algorithms[algorithm.name] = algorithm

    @property
    def availableAlgorithms(self):
        return list(self._algorithms.keys())

    def decompose(self, name, A):
        if name not in self._algorithms:
            raise ValueError(
                f"Unknown algorithm '{name}'. Available: {', '.join(self.availableAlgorithms)}."
            )
        return self._algorithms[name].run(A)


def build_usage():
    return (
        "usage: python main.py [--model ALGORITHM] [--input FILE_PATH]\n"
        f"  --model  decomposition algorithm: {', '.join(SUPPORTED_MODELS)} (required)\n"
        f"  --input  matrix data file (optional, default: {DEFAULT_DATA_PATH})"
    )


def parse_arguments(argv):
    parser = argparse.ArgumentParser(
        prog="python main.py",
        description="Matrix decomposition toolkit.",
        add_help=True,
    )
    parser.add_argument("--model", default=None, help="algorithm: LU, QR, HR, GR, URV")
    parser.add_argument("--input", dest="input_path", default=None, help="matrix TXT file path")
    try:
        args = parser.parse_args(argv)
    except SystemExit:
        print(build_usage(), file=sys.stderr)
        raise
    return args


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    args = parse_arguments(argv)

    if args.model is None:
        print("Error: --model is required.", file=sys.stderr)
        print(build_usage(), file=sys.stderr)
        return 1

    model = args.model.upper()
    if model not in SUPPORTED_MODELS:
        print(f"Error: invalid model '{args.model}'.", file=sys.stderr)
        print(build_usage(), file=sys.stderr)
        return 1

    input_path = args.input_path if args.input_path is not None else DEFAULT_DATA_PATH

    try:
        A = load_array(input_path, model)
    except (OSError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if A.ndim != 2:
        print("Error: input data must form a 2-D matrix.", file=sys.stderr)
        return 1

    service = DecompositionService()
    try:
        result = service.decompose(model, A)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    print(f"Algorithm: {result.algorithm_name}")
    print(f"Input matrix ({A.shape[0]}x{A.shape[1]}):")
    print_array(A)
    for label, factor in zip(result.labels, result.factors):
        print(f"{label} ({factor.shape[0]}x{factor.shape[1]}):")
        print_array(factor)
    print(f"Rank: {rank_of_matrix(A)}")
    print(f"Verified: {'yes' if result.isVerified else 'no'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
