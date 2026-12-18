"""Interactive read-eval-print loop for PyCombinator.

Run with:
    python -m src.repl          # interactive evaluation
    python -m src.repl --read   # read-only debug mode: show Python repr of parsed expressions
"""

import argparse
import sys

from src.reader import read
from src.expr import global_env

try:
    import readline as _readline
except ImportError:  # pragma: no cover - readline is optional
    _readline = None


class EvaluationResult:
    """Outcome of evaluating one input line."""

    def __init__(self, status, message="", value=None):
        self.status = status  # "success" or "failure"
        self.message = message
        self.value = value


class REPL:
    """Interactive environment. Constructing it does not start the loop."""

    def __init__(self, read_only=False):
        self.prompt = "pyc> "
        self.read_only = read_only
        self.history_enabled = _readline is not None
        self.status_enabled = True
        self.env = global_env.copy()
        self._status_width = 0

    # ----- status line helpers -------------------------------------------
    def _show_status(self, text):
        if not self.status_enabled or not sys.stderr.isatty():
            return
        self._clear_status()
        sys.stderr.write(text)
        sys.stderr.flush()
        self._status_width = len(text)

    def _clear_status(self):
        if self._status_width:
            sys.stderr.write("\r" + " " * self._status_width + "\r")
            sys.stderr.flush()
            self._status_width = 0

    # ----- evaluation ----------------------------------------------------
    @staticmethod
    def _failure(category, detail):
        return EvaluationResult("failure", f"{category}: {detail}")

    def evaluate_line(self, line):
        """Parse and (unless in read-only mode) evaluate one line of input."""
        self._show_status("正在解析...")
        try:
            expr = read(line)
        except SyntaxError as e:
            self._clear_status()
            return self._failure("语法错误", str(e))
        self._clear_status()

        if self.read_only:
            text = repr(expr)
            return EvaluationResult("success", text, None)

        self._show_status("正在求值...")
        try:
            value = expr.eval(self.env)
        except RecursionError:
            self._clear_status()
            return self._failure("运行时错误", "递归层数过深")
        except ZeroDivisionError:
            self._clear_status()
            return self._failure("运行时错误", "除数不能为零")
        except TypeError as e:
            self._clear_status()
            return self._failure("类型错误", str(e))
        except ValueError as e:
            self._clear_status()
            return self._failure("数值错误", str(e))
        except OverflowError as e:
            self._clear_status()
            return self._failure("数值错误", f"数值溢出 ({e})")
        self._clear_status()

        if value is None:
            return self._failure("名称错误", "表达式中存在未定义的名称")
        return EvaluationResult("success", str(value), value)

    # ----- display -------------------------------------------------------
    def display(self, result):
        if result.status == "success":
            print(result.message)
        else:
            print(f"错误 - {result.message}")

    # ----- main loop -----------------------------------------------------
    def run(self):
        interactive = sys.stdin.isatty()
        if interactive:
            if not self.history_enabled:
                print("提示：当前环境不支持 readline，将不提供历史记录与行编辑功能。")
            if self.read_only:
                print("PyCombinator 只读调试模式：输入表达式后显示其 Python repr。")
            else:
                print("欢迎使用 PyCombinator 解释器。输入表达式后回车求值。")
            print("输入 :quit 退出，按 Ctrl-D 或 Ctrl-C 也可退出。")

        while True:
            try:
                line = input(self.prompt if interactive else "")
            except (EOFError, KeyboardInterrupt):
                if interactive:
                    print()
                    print("再见！")
                break

            stripped = line.strip()
            if not stripped:
                continue
            if stripped in (":quit", ":exit"):
                if interactive:
                    print("再见！")
                break

            try:
                result = self.evaluate_line(stripped)
            except KeyboardInterrupt:
                self._clear_status()
                print("\n已中断当前输入。")
                continue
            self.display(result)


def main(argv=None):
    parser = argparse.ArgumentParser(description="PyCombinator 解释器交互环境")
    parser.add_argument(
        "--read",
        action="store_true",
        help="只读调试模式：解析表达式并显示其 Python repr，不进行求值",
    )
    args = parser.parse_args(argv)
    REPL(read_only=args.read).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
