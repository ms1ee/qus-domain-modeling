"""Interactive read-eval-print loop for PyCombinator."""
import sys

try:
    import readline  # noqa: F401  (enables history and line editing when available)
except ImportError:
    pass

from src.expr import Number, PrimitiveProcedure, LambdaProcedure, CallExpr, LambdaExpr, Name, global_env
from src.reader import read


def _find_undefined(expr, env, bound=frozenset()):
    """Return a list of names referenced by expr that are neither bound nor in env."""
    if isinstance(expr, Name):
        if expr.string in env or expr.string in bound:
            return []
        return [expr.string]
    if isinstance(expr, CallExpr):
        missing = _find_undefined(expr.operator, env, bound)
        for operand in expr.operands:
            missing += _find_undefined(operand, env, bound)
        return missing
    if isinstance(expr, LambdaExpr):
        return _find_undefined(expr.body, env, bound | frozenset(expr.parameters))
    return []


class REPL:
    """The interactive environment. Constructing it does not start the loop."""

    def __init__(self):
        self.prompt = "> "
        self.read_only = False
        self.env = global_env.copy()

    def run(self):
        """Run the read-eval-print loop until Ctrl-D or Ctrl-C at the prompt."""
        print("PyCombinator 解释器 (按 Ctrl-D 或 Ctrl-C 退出)")
        if self.read_only:
            print("只读调试模式: 仅显示输入表达式的 Python 表示")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            line = line.strip()
            if not line:
                continue
            try:
                self.handle_line(line)
            except KeyboardInterrupt:
                print("\n已中断")

    def handle_line(self, line):
        """Parse and (unless in read-only mode) evaluate one line, printing the result."""
        sys.stdout.write("解析中...")
        sys.stdout.flush()
        try:
            expr = read(line)
        except SyntaxError as e:
            sys.stdout.write("\r" + " " * 20 + "\r")
            sys.stdout.flush()
            print(f"语法错误: {e}")
            return
        sys.stdout.write("\r" + " " * 20 + "\r")
        sys.stdout.flush()

        if self.read_only:
            print(repr(expr))
            return

        try:
            value = expr.eval(self.env)
        except TypeError as e:
            print(f"类型错误: {e}")
            return
        except RecursionError:
            print("运行时错误: 递归深度超出限制")
            return
        except ArithmeticError as e:
            print(f"数学错误: {e}")
            return
        except (ValueError, OverflowError) as e:
            print(f"数值错误: {e}")
            return
        except Exception as e:
            print(f"运行时错误: {e}")
            return

        if value is None:
            missing = list(dict.fromkeys(_find_undefined(expr, self.env)))
            if missing:
                print(f"求值错误: 未定义的变量 {', '.join(missing)}")
            else:
                print("求值错误: 表达式无法求值")
            return

        print(self.format_value(value))

    @staticmethod
    def format_value(value):
        if isinstance(value, Number):
            return str(value)
        if isinstance(value, (PrimitiveProcedure, LambdaProcedure)):
            return str(value)
        return repr(value)


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    repl = REPL()
    for arg in argv:
        if arg == "--read":
            repl.read_only = True
        else:
            print("用法: python -m src.repl [--read]")
            return 2
    repl.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
