"""Interactive read-eval-print loop for PyCombinator."""

import sys

try:  # Enables line editing and history when available.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover
    pass

from src.reader import read
from src.expr import global_env, CallExpr, LambdaExpr, Name


def _find_undefined(expr, env, bound):
    """Return the first statically undefined name in expr, or None."""
    if isinstance(expr, Name):
        if expr.string in env or expr.string in bound:
            return None
        return expr.string
    if isinstance(expr, CallExpr):
        for sub in [expr.operator] + list(expr.operands):
            found = _find_undefined(sub, env, bound)
            if found is not None:
                return found
        return None
    if isinstance(expr, LambdaExpr):
        return _find_undefined(expr.body, env, bound | set(expr.parameters))
    return None


class REPL:
    """Command-line interactive environment."""

    def __init__(self, read_only=False):
        self.readOnly = bool(read_only)
        self.mode = "read" if self.readOnly else "eval"
        self.history = []
        self.prompt = "PyCombinator> "
        self.env = global_env.copy()

    def process(self, line):
        """Process one line of input and return the text to display."""
        try:
            expr = read(line)
        except SyntaxError as e:
            return f"语法错误: {e}"

        if self.readOnly:
            return repr(expr)

        try:
            result = expr.eval(self.env)
        except TypeError as e:
            return f"类型错误: {e}"
        except ZeroDivisionError:
            return "求值失败: 除数为零"
        except RecursionError:
            return "求值失败: 递归深度超出限制"
        except Exception as e:  # noqa: BLE001 - report any runtime failure
            return f"求值失败: {e}"

        if result is None:
            name = _find_undefined(expr, self.env, set())
            if name is not None:
                return f"求值失败: 未定义的名称 '{name}'"
            return "求值失败: 存在未定义的名称"
        return str(result)

    def run(self):
        """Start the interactive loop. Ctrl-D or Ctrl-C exits."""
        if self.readOnly:
            print("PyCombinator 解释器 (只读调试模式: 显示表达式的 repr)")
        else:
            print("PyCombinator 解释器")
        print("输入表达式后回车执行，按 Ctrl-D 或 Ctrl-C 退出。")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            stripped = line.strip()
            if not stripped:
                continue
            self.history.append(stripped)
            try:
                output = self.process(stripped)
            except KeyboardInterrupt:
                output = "已中断"
            if output:
                print(output)


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    read_only = "--read" in args
    REPL(read_only=read_only).run()


if __name__ == "__main__":
    main()
