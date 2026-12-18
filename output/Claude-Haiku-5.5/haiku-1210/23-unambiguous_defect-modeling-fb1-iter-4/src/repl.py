"""Interactive read-eval-print loop for PyCombinator.

Usage:
    python -m src.repl            # evaluate expressions
    python -m src.repl --read     # show the Python repr of parsed expressions
    python -m src.repl --debug    # show repr of expression and its result
"""

import sys

try:
    import readline  # noqa: F401  (enables line editing and history when available)
    _HISTORY_AVAILABLE = True
except ImportError:
    _HISTORY_AVAILABLE = False

from src.evaluator import Evaluator
from src.expr import global_env
from src.reader import read_strict

MODE_EVAL = "eval"
MODE_READ = "read"
MODE_DEBUG = "debug"
_VALID_MODES = (MODE_EVAL, MODE_READ, MODE_DEBUG)

ERROR_LABELS = {
    "TypeError": "类型错误",
    "NameError": "未定义名称",
    "ZeroDivisionError": "除零错误",
    "ValueError": "数值错误",
    "RecursionError": "递归错误",
    "RuntimeError": "运行时错误",
}

EXIT_COMMANDS = (":quit", ":exit")


class REPL:
    """Interactive environment. Constructing it does not start the loop."""

    def __init__(self, prompt="PyCombinator> ", mode=MODE_EVAL, history_enabled=None):
        if mode not in _VALID_MODES:
            raise ValueError(f"无效的模式: {mode}")
        self.prompt = prompt
        self.mode = mode
        self.history_enabled = _HISTORY_AVAILABLE if history_enabled is None else history_enabled
        self.env = global_env.copy()
        self.evaluator = Evaluator()

    def process_line(self, line):
        """Parse and (unless in read mode) evaluate one line; return output text."""
        if self.mode == MODE_DEBUG:
            sys.stderr.write("解析中...\n")
        try:
            expr = read_strict(line)
        except SyntaxError as e:
            return f"语法错误: {e}"

        if self.mode == MODE_READ:
            return repr(expr)

        result = self.evaluator.evaluate(expr, self.env)
        if not result.success:
            label = ERROR_LABELS.get(result.error_type, "运行时错误")
            text = f"{label}: {result.reason}"
        else:
            text = str(result.value)

        if self.mode == MODE_DEBUG:
            return f"{expr!r}\n{text}"
        return text

    def run(self):
        """Start the interactive loop. Ctrl-D or Ctrl-C at the prompt exits."""
        print("PyCombinator 解释器")
        if self.mode == MODE_READ:
            print("只读模式：显示表达式的 Python 表示")
        elif self.mode == MODE_DEBUG:
            print("调试模式：显示表达式的 Python 表示与结果")
        print("输入 :quit 退出，按 Ctrl-D 或 Ctrl-C 退出程序")

        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break

            stripped = line.strip()
            if not stripped:
                continue
            if stripped in EXIT_COMMANDS:
                break

            try:
                output = self.process_line(stripped)
            except KeyboardInterrupt:
                print("\n已中断当前输入")
                continue
            except Exception as e:  # defensive: never crash the loop
                output = f"运行时错误: {e}"
            print(output)


def main(argv=None):
    """Entry point for `python -m src.repl`. Returns an exit status."""
    args = list(sys.argv[1:] if argv is None else argv)
    mode = MODE_EVAL
    for arg in args:
        if arg == "--read":
            mode = MODE_READ
        elif arg == "--debug":
            mode = MODE_DEBUG
        else:
            print(f"无效参数: {arg}", file=sys.stderr)
            print("用法: python -m src.repl [--read | --debug]", file=sys.stderr)
            return 2
    REPL(mode=mode).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
