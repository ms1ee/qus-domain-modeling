"""Interactive read-eval-print loop for PyCombinator."""

import sys

from src.reader import read
from src.expr import global_env, Name, CallExpr, LambdaExpr, Literal, Number

try:
    import readline  # noqa: F401  (enables line editing and history when available)
except ImportError:  # pragma: no cover - platform dependent
    readline = None


def _find_undefined(expr, env, bound=frozenset()):
    """Return the name of the first statically undefined variable, or None."""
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
        return _find_undefined(expr.body, env, bound | frozenset(expr.parameters))
    if isinstance(expr, Literal):
        return None
    return None


def format_value(value):
    """Format a runtime value for display."""
    if isinstance(value, Number):
        number = value.value
        if isinstance(number, float) and number.is_integer():
            return str(int(number))
        return str(number)
    return str(value)


class REPL:
    """Interactive environment for entering and evaluating expressions."""

    def __init__(self):
        self.prompt = "PyCombinator> "
        self.read_only = False
        self.history_enabled = readline is not None
        self.env = global_env.copy()
        if readline is not None:
            try:
                readline.set_history_length(1000)
            except Exception:
                self.history_enabled = False

    def process(self, line):
        """Parse and evaluate one line of input, printing the outcome."""
        try:
            expr = read(line)
            if self.read_only:
                print(repr(expr))
                return
            value = expr.eval(self.env)
            if value is None:
                name = _find_undefined(expr, self.env)
                if name is not None:
                    print("NameError: name '%s' is not defined (运行时错误: 未定义的名称 '%s')"
                          % (name, name))
                else:
                    print("NameError: undefined name (运行时错误: 未定义的名称，求值失败)")
                return
            print(format_value(value))
        except SyntaxError as exc:
            print("SyntaxError: %s (语法错误: %s)" % (exc, exc))
        except TypeError as exc:
            print("TypeError: %s (类型错误: %s)" % (exc, exc))
        except ZeroDivisionError as exc:
            print("ZeroDivisionError: %s (运行时错误: 除数不能为零)" % exc)
        except RecursionError:
            print("RecursionError: maximum recursion depth exceeded (运行时错误: 递归深度超出限制)")
        except KeyboardInterrupt:
            print("\nKeyboardInterrupt: 已中断当前操作")
        except Exception as exc:
            print("%s: %s (运行时错误: %s)" % (type(exc).__name__, exc, exc))

    def run(self):
        """Start the interactive loop. Ctrl-C or Ctrl-D exits."""
        interactive = sys.stdin.isatty()
        if interactive:
            if self.read_only:
                print("PyCombinator 只读调试模式：输入表达式后显示其 Python 表示。")
            else:
                print("欢迎使用 PyCombinator 解释器。输入表达式后回车执行。")
            print("按 Ctrl-D 或 Ctrl-C 退出。")
        while True:
            try:
                if interactive:
                    line = input(self.prompt)
                else:
                    line = input()
            except (EOFError, KeyboardInterrupt):
                if interactive:
                    print()
                break
            if not line.strip():
                continue
            self.process(line)
        if interactive:
            print("再见！")


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    repl = REPL()
    repl.read_only = "--read" in argv
    repl.run()


if __name__ == "__main__":
    main()
