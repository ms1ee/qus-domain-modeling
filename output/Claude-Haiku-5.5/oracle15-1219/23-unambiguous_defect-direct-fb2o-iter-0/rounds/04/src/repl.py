"""Interactive read-eval-print loop for PyCombinator."""

import sys

try:  # Enables history and line editing where available.
    import readline  # noqa: F401
except ImportError:
    pass

from src.reader import read
from src.expr import global_env, Name, CallExpr, LambdaExpr

DEFAULT_PROMPT = "PyCombinator> "
READ_PROMPT = "PyCombinator[read]> "
WELCOME = "欢迎使用 PyCombinator 解释器。输入表达式后回车执行，按 Ctrl-D 或 Ctrl-C 退出。"
USAGE = "用法: python -m src.repl [--read]"


def find_undefined(expr, env, bound=frozenset()):
    """Return the first name used in expr that is neither bound nor defined in env."""
    if isinstance(expr, Name):
        if expr.string in bound or expr.string in env:
            return None
        return expr.string
    if isinstance(expr, CallExpr):
        for sub in [expr.operator] + expr.operands:
            found = find_undefined(sub, env, bound)
            if found is not None:
                return found
        return None
    if isinstance(expr, LambdaExpr):
        return find_undefined(expr.body, env, bound | frozenset(expr.parameters))
    return None


class REPL:
    """The interactive PyCombinator environment."""

    def __init__(self, read_only=False, prompt=None):
        self.read_only = read_only
        if prompt is None:
            prompt = READ_PROMPT if read_only else DEFAULT_PROMPT
        self.prompt = prompt

    def run(self):
        """Start the interactive loop until EOF or interruption."""
        print(WELCOME)
        while True:
            try:
                line = input(self.prompt)
            except EOFError:
                print()
                break
            except KeyboardInterrupt:
                print()
                break
            if not line.strip():
                continue
            self.execute(line)
        print("再见！")

    def execute(self, line):
        """Parse and (unless in read-only mode) evaluate one line, printing the result."""
        try:
            # Parsing status goes to stderr so that result output stays clean.
            print("正在解析...", file=sys.stderr)
            expr = read(line)
            if self.read_only:
                print(repr(expr))
                return
            env = global_env.copy()
            value = expr.eval(env)
            if value is None:
                name = find_undefined(expr, env)
                if name is not None:
                    print(f"错误: 未定义的名称 '{name}'")
                else:
                    print("错误: 求值失败")
            else:
                print(value)
        except SyntaxError as e:
            print(f"语法错误: {e}")
        except TypeError as e:
            print(f"类型错误: {e}")
        except KeyboardInterrupt:
            print("\n解析已被用户中断")
        except RecursionError:
            print("运行错误: 递归深度超出限制")
        except Exception as e:  # Runtime errors such as division by zero.
            print(f"运行错误: {e}")


def main(argv=None):
    """Command-line entry point."""
    args = sys.argv[1:] if argv is None else list(argv)
    read_only = False
    for arg in args:
        if arg == "--read":
            read_only = True
        else:
            print(f"未知参数: {arg}\n{USAGE}")
            return 2
    REPL(read_only=read_only).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
