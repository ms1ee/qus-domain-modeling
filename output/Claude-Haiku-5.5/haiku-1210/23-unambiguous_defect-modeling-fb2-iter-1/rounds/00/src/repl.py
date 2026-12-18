"""Interactive read-eval-print loop for PyCombinator."""

import sys

from .expr import Name, CallExpr, LambdaExpr, global_env
from .reader import read


def _enable_history():
    try:
        import readline  # noqa: F401  (enables history and line editing)
        return True
    except ImportError:
        return False


def _find_undefined(expr, env, bound=frozenset()):
    """Return the first name in expr that is not defined in env, or None."""
    if isinstance(expr, Name):
        if expr.string not in env and expr.string not in bound:
            return expr.string
        return None
    if isinstance(expr, CallExpr):
        for sub in [expr.operator] + list(expr.operands):
            found = _find_undefined(sub, env, bound)
            if found is not None:
                return found
        return None
    if isinstance(expr, LambdaExpr):
        return _find_undefined(expr.body, env, frozenset(bound) | frozenset(expr.parameters))
    return None


class REPL:
    """Interactive PyCombinator environment."""

    def __init__(self, read_only=False):
        self.read_only = read_only
        self.prompt = "PyCombinator[read]> " if read_only else "PyCombinator> "
        self.history_enabled = _enable_history()
        self.env = global_env.copy()

    def process(self, line):
        """Process one line of input and return the text to display (or None for blank input)."""
        text = line.strip()
        if not text:
            return None
        try:
            expr = read(text)
        except SyntaxError as e:
            return f"语法错误：{e}"

        if self.read_only:
            return repr(expr)

        try:
            result = expr.eval(self.env)
        except TypeError as e:
            return f"类型错误：{e}"
        except NameError as e:
            return f"名称错误：{e}"
        except (ZeroDivisionError, ValueError, OverflowError) as e:
            return f"数值错误：{e}"
        except RecursionError:
            return "运行时错误：递归深度超出限制"
        except Exception as e:  # noqa: BLE001
            return f"运行时错误：{e}"

        if result is None:
            name = _find_undefined(expr, self.env) or "?"
            return f"运行时错误：未定义的名称 '{name}'"
        return str(result)

    def run(self):
        """Start the interactive loop. Ctrl-C or Ctrl-D at the prompt exits."""
        print("PyCombinator 解释器 (输入 Ctrl-D 或 Ctrl-C 退出)")
        if self.read_only:
            print("只读模式：仅显示表达式的 Python 表示，不执行计算。")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            try:
                output = self.process(line)
            except KeyboardInterrupt:
                print("\n已中断当前的解析/计算。")
                continue
            if output is not None:
                print(output)
        print("再见！")


def main(argv=None):
    args = sys.argv[1:] if argv is None else list(argv)
    read_only = "--read" in args
    unknown = [a for a in args if a != "--read"]
    if unknown:
        print(f"未知参数：{' '.join(unknown)}")
        print("用法：python -m src.repl [--read]")
        return 2
    REPL(read_only=read_only).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
