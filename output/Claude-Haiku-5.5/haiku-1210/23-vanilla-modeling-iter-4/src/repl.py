"""Interactive read-eval-print loop for PyCombinator."""

import sys

from src.expr import global_env, first_undefined_name
from src.reader import read

try:
    import readline  # noqa: F401  (enables line editing and history when available)
except ImportError:  # pragma: no cover
    readline = None


class REPL:
    """Interactive environment. Constructing it does not start the loop."""

    def __init__(self, read_only=False):
        self.prompt = "> "
        self.read_only = read_only
        self.history_enabled = True
        self.environment = global_env.copy()

    def _setup_history(self):
        if self.history_enabled and readline is not None:
            try:
                readline.set_history_length(1000)
            except Exception:
                pass

    def _print_banner(self):
        print("PyCombinator 解释器")
        if self.read_only:
            print("只读模式：输入表达式后将显示其 Python 表示 (repr)。")
        print("输入表达式后回车执行，按 Ctrl-D 或 Ctrl-C 退出。")

    @staticmethod
    def _report(kind, message):
        print(f"[{kind}] {message}")

    def process(self, line):
        """Parse and (unless in read-only mode) evaluate one line of input."""
        try:
            expr = read(line)
        except SyntaxError as e:
            self._report("语法错误", str(e))
            return

        if self.read_only:
            print(repr(expr))
            return

        try:
            value = expr.eval(self.environment)
        except RecursionError:
            self._report("运行错误", "递归深度超出限制")
            return
        except TypeError as e:
            self._report("类型错误", str(e))
            return
        except ArithmeticError as e:
            self._report("运行错误", f"算术错误: {e}")
            return
        except ValueError as e:
            self._report("运行错误", f"值错误: {e}")
            return
        except Exception as e:  # last-resort guard for the interactive loop
            self._report("运行错误", f"{type(e).__name__}: {e}")
            return

        if value is None:
            name = first_undefined_name(expr, self.environment)
            if name is not None:
                self._report("名称错误", f"未定义的变量 '{name}'")
            else:
                self._report("运行错误", "表达式无法求值")
            return

        print(value)

    def run(self):
        """Start the interactive loop until Ctrl-D or Ctrl-C at the prompt."""
        self._setup_history()
        self._print_banner()
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line.strip():
                continue
            try:
                self.process(line)
            except KeyboardInterrupt:
                print("\n[中断] 当前求值已取消")
        print("再见！")


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    read_only = "--read" in argv
    REPL(read_only=read_only).run()


if __name__ == "__main__":
    main()
