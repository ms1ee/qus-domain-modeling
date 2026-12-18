"""Interactive read-eval-print loop for PyCombinator."""

import sys

from src.reader import read
from src.expr import global_env, Name, CallExpr, LambdaExpr

try:
    import readline  # noqa: F401  (enables history and line editing when available)
    _HISTORY_AVAILABLE = True
except ImportError:
    _HISTORY_AVAILABLE = False


def _first_undefined(expr, env, bound=frozenset()):
    """Return the first name in expr that is neither in env nor bound by a lambda, or None."""
    if isinstance(expr, Name):
        if expr.string in env or expr.string in bound:
            return None
        return expr.string
    if isinstance(expr, CallExpr):
        for sub in [expr.operator, *expr.operands]:
            found = _first_undefined(sub, env, bound)
            if found is not None:
                return found
        return None
    if isinstance(expr, LambdaExpr):
        return _first_undefined(expr.body, env, bound | frozenset(expr.parameters))
    return None


class REPL:
    """Interactive environment for PyCombinator."""

    def __init__(self, read_only=False, debug=False):
        self.prompt = "> "
        self.read_only = read_only
        self.debug = debug
        self.history_enabled = _HISTORY_AVAILABLE

    def evaluate_line(self, line):
        """Parse and evaluate one line. Returns (success, output_text)."""
        try:
            expr = read(line)
        except SyntaxError as e:
            return False, f"语法错误: {e}"

        if self.read_only:
            return True, repr(expr)

        prefix = f"[调试] {expr!r}\n" if self.debug else ""

        try:
            value = expr.eval(global_env.copy())
        except TypeError as e:
            return False, f"类型错误: {e}"
        except RecursionError:
            return False, "运行时错误: 递归深度超出限制"
        except ZeroDivisionError:
            return False, "数学错误: 除数不能为零"
        except (ValueError, OverflowError) as e:
            return False, f"数值错误: {e}"
        except Exception as e:
            return False, f"运行时错误: {e}"

        if value is None:
            name = _first_undefined(expr, global_env)
            if name is not None:
                return False, f"未定义的名称: '{name}'"
            return False, "求值失败: 表达式没有得到结果"
        return True, prefix + str(value)

    def _print_banner(self):
        print("PyCombinator 解释器")
        if self.read_only:
            print("只读模式: 将显示表达式的 Python repr 表示。")
        if not self.history_enabled:
            print("提示: 当前环境不支持命令行编辑与历史记录。")
        print("按 Ctrl-D 或 Ctrl-C 退出。")

    def run(self):
        """Start the interactive loop."""
        self._print_banner()
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                print("再见！")
                break
            if not line.strip():
                continue
            try:
                _, output = self.evaluate_line(line)
            except KeyboardInterrupt:
                print("\n已中断当前操作")
                continue
            print(output)


def main(argv=None):
    """Entry point for `python -m src.repl [--read] [--debug]`."""
    args = sys.argv[1:] if argv is None else list(argv)
    known = ("--read", "--debug")
    unknown = [a for a in args if a not in known]
    if unknown:
        print(f"未知参数: {' '.join(unknown)}")
        print("用法: python -m src.repl [--read] [--debug]")
        return 2
    repl = REPL(read_only="--read" in args, debug="--debug" in args)
    repl.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
