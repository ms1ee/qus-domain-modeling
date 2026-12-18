"""Interactive read-eval-print loop for PyCombinator."""

import sys

from src.reader import read
from src.expr import global_env, Name, CallExpr, LambdaExpr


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
        return find_undefined(expr.body, env, bound | set(expr.parameters))
    return None


class REPL:
    """The interactive environment."""

    def __init__(self, read_only=False):
        self.prompt = "PyCombinator> "
        self.read_only = read_only
        self.env = global_env.copy()

    def _enable_history(self):
        try:
            import readline  # noqa: F401
        except ImportError:
            pass

    def handle_line(self, line):
        """Parse and (unless in read-only mode) evaluate one line of input."""
        print("解析中...")
        try:
            expr = read(line)
        except KeyboardInterrupt:
            print("\n已中断解析")
            return
        except SyntaxError as e:
            print(f"语法错误: {e}")
            return

        if self.read_only:
            print(repr(expr))
            return

        try:
            value = expr.eval(self.env)
        except KeyboardInterrupt:
            print("\n已中断执行")
            return
        except TypeError as e:
            print(f"类型错误: {e}")
            return
        except ZeroDivisionError:
            print("数学错误: 除数不能为零")
            return
        except RecursionError:
            print("运行时错误: 递归深度超出限制")
            return
        except Exception as e:
            print(f"运行时错误: {e}")
            return

        if value is None:
            name = find_undefined(expr, self.env)
            if name is None:
                print("未定义的名称")
            else:
                print(f"未定义的名称: '{name}'")
            return
        print(value)

    def start(self):
        """Start the interactive loop. Exits on Ctrl-C or Ctrl-D."""
        self._enable_history()
        if self.read_only:
            print("PyCombinator 只读调试模式 (输入表达式查看其 repr 表示，Ctrl-D 退出)")
        else:
            print("PyCombinator 交互环境 (Ctrl-D 或 Ctrl-C 退出)")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line.strip():
                continue
            self.handle_line(line)
        print("再见!")


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    read_only = "--read" in argv
    REPL(read_only=read_only).start()


if __name__ == "__main__":
    main()
