"""Interactive read-eval-print loop for PyCombinator."""

import sys

from src.expr import global_env, Value
from src.reader import read

try:
    import readline  # noqa: F401  (enables history and line editing)
    _HISTORY_AVAILABLE = True
except ImportError:
    _HISTORY_AVAILABLE = False


class REPL:
    """Command-line interactive environment.

    Constructing the object does not start the loop; call run() for that.
    """

    def __init__(self, read_only_mode: bool = False):
        self.prompt = ">"
        self.readOnlyMode = read_only_mode
        self.historyEnabled = _HISTORY_AVAILABLE
        self.env = global_env.copy()

    def handle_line(self, line: str) -> str:
        """Process one line of input and return the text to display."""
        expr = read(line)
        if self.readOnlyMode:
            return repr(expr)
        value = expr.eval(self.env.copy())
        if value is None:
            return "错误 (Error): 未定义的名称 (Undefined name)"
        if isinstance(value, Value):
            return str(value)
        return str(value)

    def run(self) -> None:
        """Start the interactive loop until Ctrl-D or Ctrl-C is pressed."""
        mode = "只读调试模式 (read-only)" if self.readOnlyMode else "交互模式"
        print(f"PyCombinator 解释器 - {mode}")
        print("输入表达式后回车执行，按 Ctrl-D 或 Ctrl-C 退出。")
        while True:
            try:
                line = input(f"{self.prompt} ")
            except (EOFError, KeyboardInterrupt):
                print()
                break

            if not line.strip():
                continue

            try:
                print(self.handle_line(line))
            except KeyboardInterrupt:
                print("\n已中断 (Interrupted)")
            except SyntaxError as error:
                print(f"语法错误 (Syntax error): {error}")
            except TypeError as error:
                print(f"类型错误 (Type error): {error}")
            except ZeroDivisionError as error:
                print(f"运行错误 (Arithmetic error): {error}")
            except Exception as error:
                print(f"运行错误 (Error): {type(error).__name__}: {error}")


def main(argv=None) -> None:
    if argv is None:
        argv = sys.argv[1:]
    repl = REPL(read_only_mode="--read" in argv)
    repl.run()


if __name__ == "__main__":
    main()
