"""Interactive read-eval-print loop for PyCombinator."""

import sys

from src.reader import read
from src.expr import global_env, require_value

USAGE = "用法: python -m src.repl [--read]\n  --read  只读调试模式：显示表达式的 Python repr"


class REPL:
    """Interactive environment. Constructing it does not start the loop."""

    def __init__(self, read_only=False, history_enabled=True):
        self.read_only_mode = read_only
        self.history_enabled = history_enabled
        self.prompt = "read> " if read_only else "PyCombinator> "
        self.env = global_env.copy()

    def evaluate_line(self, line):
        """Parse and (unless in read-only mode) evaluate one line; return output text."""
        expr = read(line)
        if self.read_only_mode:
            return repr(expr)
        value = require_value(expr.eval(self.env), expr)
        return str(value)

    def _enable_history(self):
        try:
            import readline  # noqa: F401  (enables history and line editing)
        except ImportError:
            pass

    def run(self):
        """Start the interactive loop until Ctrl-D or Ctrl-C at the prompt."""
        if self.history_enabled:
            self._enable_history()
        print("PyCombinator 解释器 (按 Ctrl-D 或 Ctrl-C 退出)")
        if self.read_only_mode:
            print("只读调试模式：将显示每个表达式的 Python repr")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line.strip():
                continue
            try:
                print(self.evaluate_line(line))
            except KeyboardInterrupt:
                print("\n输入已中断")
            except SyntaxError as e:
                print(f"语法错误: {e}")
            except TypeError as e:
                print(f"类型错误: {e}")
            except NameError as e:
                print(f"名称错误: {e}")
            except RecursionError:
                print("运行时错误: 递归深度超出限制")
            except (ArithmeticError, ValueError) as e:
                print(f"数值错误: {e}")
            except Exception as e:
                print(f"运行时错误: {type(e).__name__}: {e}")


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    if "-h" in args or "--help" in args:
        print(USAGE)
        return 0
    unknown = [a for a in args if a != "--read"]
    if unknown:
        print(f"无效参数: {' '.join(unknown)}")
        print(USAGE)
        return 2
    sys.setrecursionlimit(5000)
    REPL(read_only="--read" in args).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
