"""Interactive read-eval-print loop for PyCombinator."""
import sys

from src.expr import global_env
from src.reader import read

try:
    import readline  # noqa: F401  (enables line editing and history when available)
    _HISTORY_AVAILABLE = True
except ImportError:
    _HISTORY_AVAILABLE = False


WELCOME = "PyCombinator 解释器 (按 Ctrl-D 或 Ctrl-C 退出)"


class REPL:
    """Read-eval-print loop.

    read_only: only parse the input and display repr() of the expression.
    debug: display repr() of the parsed expression before evaluating it.
    """

    def __init__(self, read_only=False, debug=False):
        self.prompt = '> '
        self.read_only = read_only
        self.debug = debug
        self.history_enabled = _HISTORY_AVAILABLE
        self.env = global_env.copy()

    def run(self):
        print(WELCOME)
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line.strip():
                continue
            self.process(line)

    def process(self, line):
        """Parse and (unless read-only) evaluate one line, printing the outcome."""
        try:
            expr = read(line)
        except SyntaxError as e:
            print(f"语法错误（输入无效）: {e}")
            return
        except KeyboardInterrupt:
            print("\n已中断解析")
            return

        if self.read_only:
            print(repr(expr))
            return

        if self.debug:
            print(f"调试: {expr!r}")

        try:
            value = expr.eval(self.env)
        except KeyboardInterrupt:
            print("\n已中断计算")
            return
        except Exception as e:
            print(f"运行时错误 ({type(e).__name__}): {e}")
            return

        if value is None:
            print("运行时错误: 表达式中包含未定义的名称")
            return
        print(value)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    repl = REPL(read_only='--read' in argv, debug='--debug' in argv)
    repl.run()


if __name__ == '__main__':
    main()
