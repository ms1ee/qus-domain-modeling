"""Interactive read-eval-print loop for PyCombinator.

Usage:
    python -m src.repl          # interactive environment
    python -m src.repl --read   # read-only mode: show repr of parsed expressions
"""
import sys

try:
    import readline  # enables history and line editing when available
except ImportError:
    readline = None

from src.reader import read
from src.expr import global_env, Name, CallExpr, LambdaExpr

USAGE_OPTIONS = ("--read",)


def find_undefined(expr, env, bound=frozenset()):
    """Return the name of the first undefined variable in expr, or None."""
    if isinstance(expr, Name):
        if expr.string in env or expr.string in bound:
            return None
        return expr.string
    if isinstance(expr, CallExpr):
        found = find_undefined(expr.operator, env, bound)
        if found is not None:
            return found
        for operand in expr.operands:
            found = find_undefined(operand, env, bound)
            if found is not None:
                return found
        return None
    if isinstance(expr, LambdaExpr):
        return find_undefined(expr.body, env, bound | frozenset(expr.parameters))
    return None


class REPL:
    """Read-eval-print loop."""

    def __init__(self, read_only=False):
        self.prompt = "PyCombinator> "
        self.read_only = read_only
        self.env = global_env.copy()
        self.history = []

    def _record_history(self, line):
        """Record an input line in the history (readline if available)."""
        self.history.append(line)
        if readline is not None:
            try:
                readline.add_history(line)
            except Exception:
                pass

    def _show_status(self, text):
        if sys.stderr.isatty():
            sys.stderr.write(text + "\r")
            sys.stderr.flush()

    def _clear_status(self, length):
        if sys.stderr.isatty():
            sys.stderr.write(" " * length + "\r")
            sys.stderr.flush()

    def handle_line(self, line):
        """Process one line of input.

        Returns a tuple (success, output_text).
        """
        if not line.strip():
            return True, ""

        status = "正在解析..."
        self._show_status(status)
        try:
            expr = read(line)
        except SyntaxError as err:
            self._clear_status(len(status) + 2)
            return False, f"语法错误 (SyntaxError): {err}"
        except KeyboardInterrupt:
            self._clear_status(len(status) + 2)
            return False, "解析已被用户中断 (KeyboardInterrupt)"
        self._clear_status(len(status) + 2)

        if self.read_only:
            return True, repr(expr)

        try:
            value = expr.eval(self.env)
        except TypeError as err:
            return False, f"类型错误 (TypeError): {err}"
        except RecursionError as err:
            return False, f"运行错误 (RecursionError): 递归深度超出限制 ({err})"
        except ZeroDivisionError as err:
            return False, f"运行错误 (ZeroDivisionError): 除数不能为零 ({err})"
        except KeyboardInterrupt:
            return False, "执行已被用户中断 (KeyboardInterrupt)"
        except Exception as err:
            return False, f"运行错误 ({type(err).__name__}): {err}"

        if value is None:
            name = find_undefined(expr, self.env)
            if name is not None:
                return False, (
                    f"求值错误 (NameError): 未定义的变量 '{name}' "
                    f"(undefined variable '{name}')"
                )
            return False, "求值错误 (EvaluationError): 表达式求值失败"
        return True, str(value)

    def run(self):
        """Start the interactive loop. Ctrl-D or Ctrl-C exits."""
        mode = "只读调试模式" if self.read_only else "交互模式"
        print(f"PyCombinator 解释器 ({mode})，按 Ctrl-D 或 Ctrl-C 退出。")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if line.strip():
                self._record_history(line)
            success, output = self.handle_line(line)
            if output:
                if success:
                    print(output)
                else:
                    print(f"[错误] {output}")


def main(argv=None):
    args = sys.argv[1:] if argv is None else list(argv)
    read_only = False
    for arg in args:
        if arg in USAGE_OPTIONS:
            read_only = True
        else:
            print(f"错误: 未知参数 '{arg}'，可用参数: {', '.join(USAGE_OPTIONS)}")
            return 1
    REPL(read_only=read_only).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
