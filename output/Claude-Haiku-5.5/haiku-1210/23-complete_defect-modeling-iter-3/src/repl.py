"""Interactive read-eval-print loop for PyCombinator."""

import argparse
import sys
from datetime import datetime

try:
    import readline  # noqa: F401  (enables history and line editing if available)
except ImportError:
    pass

from src.reader import read
from src.evaluator import Evaluator, EvaluationResult
from src.errors import PyCombinatorError


class HistoryEntry:
    """A record of one line of user input."""

    def __init__(self, inputText, timestamp):
        self.inputText = inputText
        self.timestamp = timestamp

    def __repr__(self):
        return f"HistoryEntry({self.inputText!r}, {self.timestamp!r})"


class REPL:
    """Interactive environment. Constructing it does not start the loop."""

    def __init__(self):
        self.prompt = "PyCombinator> "
        self.readOnlyMode = False
        self.debugMode = False
        self.history = []
        self.evaluator = Evaluator()

    def _format_syntax_error(self, err, text):
        message = err.args[0] if err.args else str(err)
        column = err.offset if err.offset else 0
        line = err.lineno if err.lineno else 1
        error = PyCombinatorError("语法错误", message, line, column)
        if column:
            pointer = " " * max(column - 1, 0) + "^"
            return f"{error}\n  {text}\n  {pointer}"
        return str(error)

    def process_line(self, line):
        """Process one line of input and return the text to display (or None)."""
        text = line.strip()
        if not text:
            return None
        self.history.append(HistoryEntry(text, datetime.now()))

        if self.debugMode:
            print("正在解析...")
        try:
            expr = read(text)
        except SyntaxError as e:
            return self._format_syntax_error(e, text)

        if self.readOnlyMode:
            return repr(expr)

        output = []
        if self.debugMode:
            output.append(f"AST: {expr!r}")
        result = self.evaluator.evaluate(expr)
        if result.status == EvaluationResult.SUCCESS:
            output.append(str(result.value))
        else:
            output.append(f"错误: {result.errorMessage}")
        return "\n".join(output)

    def run(self):
        """Start the interactive loop until the user exits."""
        print("PyCombinator 解释器 (按 Ctrl-D 或 Ctrl-C 退出)")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            try:
                output = self.process_line(line)
            except KeyboardInterrupt:
                print("\n解析已被用户中断")
                continue
            if output is not None:
                print(output)
        print("再见!")


def main(argv=None):
    parser = argparse.ArgumentParser(description="PyCombinator 解释器")
    parser.add_argument("--read", action="store_true",
                        help="只读模式: 显示表达式的 Python repr 表示, 不执行")
    parser.add_argument("--debug", action="store_true",
                        help="调试模式: 显示解析状态和语法树")
    args = parser.parse_args(argv)

    repl = REPL()
    repl.readOnlyMode = args.read
    repl.debugMode = args.debug
    repl.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
