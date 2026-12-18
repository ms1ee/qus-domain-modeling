"""Interactive read-eval-print loop for PyCombinator.

Usage:
    python -m src.repl          interactive environment
    python -m src.repl --read   read-only debug mode (shows Python repr of parsed expressions)
"""

import sys

try:
    import readline  # noqa: F401  (enables history and line editing when available)
except ImportError:
    pass

from src.buffer import Buffer
from src.reader import tokenize, parse_expr
from src.expr import global_env, Name, Literal, CallExpr, LambdaExpr

BANNER = (
    "PyCombinator 解释器\n"
    "输入表达式并按回车执行，Ctrl-C 或 Ctrl-D 退出。"
)


def _undefined_names(expr, env, bound=frozenset()):
    """Return the list of unbound, undefined names referenced by expr (in order, unique)."""
    found = []

    def walk(node, bound_names):
        if isinstance(node, Name):
            if node.string not in bound_names and node.string not in env:
                if node.string not in found:
                    found.append(node.string)
        elif isinstance(node, CallExpr):
            walk(node.operator, bound_names)
            for operand in node.operands:
                walk(operand, bound_names)
        elif isinstance(node, LambdaExpr):
            walk(node.body, bound_names | set(node.parameters))
        elif isinstance(node, Literal):
            pass

    walk(expr, set(bound))
    return found


class REPL:
    """Prompt-based interactive environment."""

    def __init__(self, read_only=False):
        self.read_only = read_only
        self.prompt = "PyCombinator[read]> " if read_only else "PyCombinator> "
        self.env = global_env.copy()

    def start(self):
        """Run the interactive loop until the user exits."""
        print(BANNER)
        if self.read_only:
            print("（只读调试模式：仅显示表达式的 Python repr）")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                print("再见！")
                break
            self.handle_line(line)

    def parse(self, line):
        """Tokenize and parse a single expression from line."""
        buf = Buffer(tokenize(line))
        expr = parse_expr(buf)
        if buf.has_more():
            raise SyntaxError(f"Unexpected extra input starting at '{buf.current()}'")
        return expr

    def handle_line(self, line):
        """Process one line of user input and print the outcome."""
        if not line.strip():
            return

        try:
            expr = self.parse(line)
        except KeyboardInterrupt:
            print("\n解析已被用户中断")
            return
        except SyntaxError as e:
            print(f"语法错误 (SyntaxError): {e}")
            return

        if self.read_only:
            print(repr(expr))
            return

        undefined = _undefined_names(expr, self.env)
        if undefined:
            names = ", ".join(f"'{n}'" for n in undefined)
            print(f"运行时错误 (NameError): 未定义的名称 {names}")
            return

        try:
            value = expr.eval(self.env)
        except KeyboardInterrupt:
            print("\n求值已被用户中断")
            return
        except RecursionError:
            print("运行时错误 (RecursionError): 递归深度超出限制")
            return
        except TypeError as e:
            print(f"类型错误 (TypeError): {e}")
            return
        except Exception as e:
            print(f"运行时错误 ({type(e).__name__}): {e}")
            return

        if value is None:
            print("运行时错误 (NameError): 表达式求值失败，存在未定义的名称")
        else:
            print(value)


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    unknown = [a for a in argv if a != "--read"]
    if unknown:
        print("用法: python -m src.repl [--read]")
        return 1
    read_only = "--read" in argv
    REPL(read_only=read_only).start()
    return 0


if __name__ == "__main__":
    sys.exit(main())
