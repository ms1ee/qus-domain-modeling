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
                print(f"语法错误 (SyntaxError): {error}")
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
            print(f"类型错误 (TypeError): {error}")
            return
        except ZeroDivisionError as error:
            print(f"运算错误 (ZeroDivisionError): 除数不能为零 ({error})")
            return
        except RecursionError:
            print("运行错误 (RecursionError): 递归深度超出限制")
            return
        except Exception as error:  # Friendly fallback for unexpected failures.
            print(f"运行错误 ({type(error).__name__}): {error}")
            return

        if value is None:
            undefined = sorted(_free_names(expr) - set(self.env))
            if undefined:
                print(f"错误 (NameError): 未定义的名称: {', '.join(undefined)}")
            else:
                print("错误 (EvaluationError): 求值失败")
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
