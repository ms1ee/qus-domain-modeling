"""Interactive read-eval-print loop for PyCombinator."""

import sys

from src.expr import LambdaFunction, Number, PrimitiveFunction, global_env
from src.reader import read


def format_value(value):
    """Format a runtime value for display."""
    if isinstance(value, Number):
        return str(value.value)
    if isinstance(value, LambdaFunction):
        return f"<lambda({', '.join(value.parameters)})>"
    if isinstance(value, PrimitiveFunction):
        return f"<primitive {value.functionName}>"
    return repr(value)


class REPL:
    """Interactive environment for PyCombinator."""

    def __init__(self, read_only=False):
        self.read_only = read_only
        self.prompt = "PyCombinator[read]> " if read_only else "PyCombinator> "
        self.history_enabled = False
        self.env = global_env.copy()

    def _setup_history(self):
        try:
            import readline  # noqa: F401  (enables history and line editing)
            self.history_enabled = True
        except ImportError:
            self.history_enabled = False

    def evaluate_line(self, line):
        """Parse and (unless in read-only mode) evaluate one line.

        Returns the text that should be displayed to the user.
        """
        try:
            expr = read(line)
        except SyntaxError as err:
            return f"语法错误: {err}"

        if self.read_only:
            return repr(expr)

        try:
            value = expr.eval(self.env)
        except RecursionError:
            return "运行错误: 递归深度超出限制"
        except TypeError as err:
            return f"类型错误: {err}"
        except ZeroDivisionError as err:
            return f"数学错误: {err}"
        except ArithmeticError as err:
            return f"数学错误: {err}"

        if value is None:
            return "名称错误: 表达式中包含未定义的变量"
        return format_value(value)

    def run(self):
        """Start the interactive loop."""
        self._setup_history()
        try:
            sys.setrecursionlimit(max(sys.getrecursionlimit(), 3000))
        except (ValueError, RecursionError):
            pass

        print("PyCombinator 解释器")
        print("输入表达式后回车执行，Ctrl-D 或 Ctrl-C 退出，输入 exit 退出。")
        while True:
            try:
                line = input(self.prompt)
            except EOFError:
                print()
                break
            except KeyboardInterrupt:
                print()
                break

            stripped = line.strip()
            if not stripped:
                continue
            if stripped in ("exit", "quit"):
                break

            try:
                output = self.evaluate_line(line)
            except KeyboardInterrupt:
                print("\n已中断")
                continue
            print(output)
        print("再见!")


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    read_only = "--read" in argv
    REPL(read_only=read_only).run()


if __name__ == "__main__":
    main(sys.argv[1:])
