"""Interactive read-eval-print loop for PyCombinator."""

import sys

try:  # Enables history and line editing where available.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover
    pass

from src.expr import CallExpr, LambdaExpr, Name, global_env
from src.reader import read

INCOMPLETE_MESSAGE = "Incomplete expression"

WELCOME = (
    "欢迎使用 PyCombinator 解释器！\n"
    "输入表达式后按回车执行，按 Ctrl-D 或 Ctrl-C 退出。"
)


def _free_names(expr, bound=frozenset()):
    """Return the set of names used in expr that are not bound locally."""
    if isinstance(expr, Name):
        return set() if expr.string in bound else {expr.string}
    if isinstance(expr, LambdaExpr):
        return _free_names(expr.body, bound | frozenset(expr.parameters))
    if isinstance(expr, CallExpr):
        result = _free_names(expr.operator, bound)
        for operand in expr.operands:
            result |= _free_names(operand, bound)
        return result
    return set()


def format_error(error_type, message):
    """Format an error line as: 错误 <ExceptionType>: <message>."""
    return f"错误 {error_type}: {message}"


class REPL:
    """Interactive prompt for the PyCombinator language."""

    def __init__(self, read_only=False):
        self.prompt = "PyCombinator> "
        self.continuation_prompt = "...> "
        self.read_only = read_only
        self.env = global_env.copy()

    def run(self):
        """Start the interactive loop. Exits on Ctrl-D or Ctrl-C."""
        print(WELCOME)
        if self.read_only:
            print("（只读调试模式：将显示表达式的 Python repr 表示，不执行求值）")
        pending = []
        while True:
            prompt = self.continuation_prompt if pending else self.prompt
            try:
                line = input(prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                print("再见！")
                break
            if not pending and not line.strip():
                continue
            pending.append(line)
            source = "\n".join(pending)
            try:
                expr = read(source)
            except SyntaxError as error:
                if str(error) == INCOMPLETE_MESSAGE:
                    continue
                print(format_error("SyntaxError", error))
                pending = []
                continue
            except KeyboardInterrupt:
                print("\n解析已被用户中断")
                pending = []
                continue
            pending = []
            self.execute(expr)

    def execute(self, expr):
        """Evaluate an expression (or print its repr in read-only mode) and show the result."""
        if self.read_only:
            print(repr(expr))
            return
        try:
            value = expr.eval(self.env)
        except KeyboardInterrupt:
            print("计算已被用户中断")
            return
        except TypeError as error:
            print(format_error("TypeError", error))
            return
        except ZeroDivisionError as error:
            print(format_error("ZeroDivisionError", error))
            return
        except RecursionError:
            print(format_error("RecursionError", "maximum recursion depth exceeded"))
            return
        except Exception as error:  # Friendly fallback for unexpected failures.
            print(format_error(type(error).__name__, error))
            return

        if value is None:
            undefined = sorted(_free_names(expr) - set(self.env))
            if undefined:
                for name in undefined:
                    print(format_error("NameError", f"name '{name}' is not defined"))
            else:
                print(format_error("EvaluationError", "evaluation failed"))
            return
        print(value)


def main(argv=None):
    """Command-line entry point."""
    if argv is None:
        argv = sys.argv[1:]
    read_only = "--read" in argv
    REPL(read_only=read_only).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
