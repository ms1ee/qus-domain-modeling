"""Command-line interface for the Matrix Decomposition Toolkit."""
import argparse
import sys

from service import DecompositionService, DecompositionResult
from utils.auxiliary import MatrixFormatter, RankCalculator
from utils.data_manager import DataManager
from utils.matrixFromFile import load_array, SUPPORTED_MODELS


class ErrorReport:
    """Carries an error message and whether usage instructions should be shown."""

    def __init__(self, message: str, isUsageInstruction: bool = False):
        self.message = message
        self.isUsageInstruction = isUsageInstruction


class CommandLineInterface:
    """Parses command-line arguments and drives the decomposition service."""

    EXIT_OK = 0
    EXIT_FAILURE = 1
    EXIT_USAGE = 2

    def __init__(self, service=None, data_manager=None, formatter=None, rank_calculator=None):
        self.service = service or DecompositionService()
        self.data_manager = data_manager or DataManager()
        self.formatter = formatter or MatrixFormatter()
        self.rank_calculator = rank_calculator or RankCalculator()
        self.modelOption = None
        self.inputFilePath = None
        self.parser = self._build_parser()

    def _build_parser(self) -> argparse.ArgumentParser:
        parser = argparse.ArgumentParser(
            prog="main.py",
            description="Matrix decomposition toolkit.",
            epilog=(
                "Examples:\n"
                "  python main.py --model LU --input matrix.txt\n"
                "  python main.py --input matrix.txt\n"
                "If --model is omitted, every supported algorithm is run."
            ),
            formatter_class=argparse.RawDescriptionHelpFormatter,
        )
        parser.add_argument(
            "--model",
            type=str.upper,
            choices=SUPPORTED_MODELS,
            default=None,
            help="Decomposition algorithm: LU, QR, HR, GR or URV (default: all).",
        )
        parser.add_argument(
            "--input",
            dest="input",
            type=str,
            default=None,
            help="Path to a TXT matrix file (space-separated values; '#' lines are comments). "
                 "Defaults to the data/matrix.txt file in the default storage path.",
        )
        return parser

    def _report(self, report: ErrorReport) -> int:
        print(f"Error: {report.message}", file=sys.stderr)
        if report.isUsageInstruction:
            print(self.parser.format_usage(), file=sys.stderr, end="")
            print("Run 'python main.py -h' for help.", file=sys.stderr)
            return self.EXIT_USAGE
        return self.EXIT_FAILURE

    def _print_result(self, code: str, result: DecompositionResult) -> None:
        algorithm = self.service.get_algorithm(code)
        full_name = algorithm.fullName if algorithm else code
        print(f"=== {code}: {full_name} ===")
        if not result.isSuccessful:
            print(f"Decomposition failed: {result.message}")
            print()
            return
        for name, matrix in result.factors:
            rows, cols = matrix.shape
            print(f"{name} ({rows}x{cols}):")
            print(self.formatter.format_array(matrix))
            print()

    def run(self, argv=None) -> int:
        args = self.parser.parse_args(argv)
        self.modelOption = args.model
        self.inputFilePath = args.input

        path = self.data_manager.resolve_input_path(args.input)
        try:
            A = load_array(path, args.model or "GR")
        except OSError as exc:
            reason = exc.strerror or str(exc)
            return self._report(ErrorReport(f"Cannot read matrix file '{path}': {reason}"))
        except ValueError as exc:
            return self._report(ErrorReport(f"Invalid matrix file '{path}': {exc}"))

        rows, cols = A.shape
        print(f"Input matrix: {rows}x{cols}")
        print(f"Rank: {self.rank_calculator.rank(A)}")
        print(self.formatter.format_array(A))
        print()

        codes = [args.model] if args.model else self.service.supported_codes()
        all_ok = True
        for code in codes:
            result = self.service.run(code, A)
            if not result.isSuccessful:
                all_ok = False
            self._print_result(code, result)

        return self.EXIT_OK if all_ok else self.EXIT_FAILURE
