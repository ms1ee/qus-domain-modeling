"""Interactive read-eval-print loop for PyCombinator."""
import sys

from src.expr import CallExpr, LambdaExpr, Literal, Name, global_env
from src.reader import read


def _find_undefined(expr, env, bound=frozenset()):
    """Return the first name used in expr that is neither bound nor in env, or None."""
    if isinstance(expr, Name):
        if expr.string in bound or expr.string in env:
            return None
        return expr.string
    if isinstance(expr, CallExpr):
        found = _find_undefined(expr.operator, env, bound)
        if found is not None:
            return found
        for operand in expr.operands:
            found = _find_undefined(operand, env, bound)
            if found is not None:
                return found
        return None
    if isinstance(expr, LambdaExpr):
        return _find_undefined(expr.body, env, bound | set(expr.parameters))
    if isinstance(expr, Literal):
        return None
    return None


class REPL:
    """Command-line interactive environment."""

    def __init__(self, read_only=False):
        self.prompt = "PyCombinator> "
        self.read_only = read_only
        self.env = global_env.copy()

    def _setup_history(self):
        try:
            import readline  # noqa: F401
        except ImportError:
            pass

    def process_line(self, line):
        """Parse and (unless read-only) evaluate one line, printing the result."""
        try:
            expr = read(line)
        except SyntaxError as e:
            if str(e) == "Incomplete expression":
                print(f"输入不完整: {e}")
            else:
                print(f"语法错误: {e}")
            return

        if self.read_only:
            print(repr(expr))
            return

        undefined = _find_undefined(expr, self.env)
        if undefined is not None:
            print(f"未定义的变量: '{undefined}'")
            return

        try:
            value = expr.eval(self.env)
        except TypeError as e:
            print(f"类型错误: {e}")
            return
        except ZeroDivisionError as e:
            print(f"运算错误: {e}")
            return
        except RecursionError:
            print("运行错误: 递归深度超出限制")
            return
        except Exception as e:  # noqa: BLE001
            print(f"运行错误: {e}")
            return

        if value is None:
            print("求值失败: 表达式中存在未定义的变量或无效的调用")
        else:
            print(value)

    def run(self):
        """Start the interactive loop. Ctrl-D or Ctrl-C at the prompt exits."""
        self._setup_history()
        interactive = sys.stdin.isatty()
        prompt = self.prompt if interactive else ""
        while True:
            try:
                line = input(prompt)
            except EOFError:
                if interactive:
                    print()
                break
            except KeyboardInterrupt:
                if interactive:
                    print()
                break

            line = line.strip()
            if not line:
                continue

            try:
                self.process_line(line)
            except KeyboardInterrupt:
                print("\n已中断当前输入")


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    read_only = "--read" in argv
    REPL(read_only=read_only).run()


if __name__ == "__main__":
    main()
