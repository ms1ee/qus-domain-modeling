"""Interactive read-eval-print loop for PyCombinator."""

import sys

try:
    import readline  # noqa: F401  (enables history and line editing if available)
except ImportError:
    pass

from src.expr import Name, global_env
from src.reader import read


class REPL:
    """Interactive environment. Constructing it does not start the loop."""

    WELCOME = "PyCombinator 解释器。输入表达式后回车执行，Ctrl-D 或 Ctrl-C 退出。"

    def __init__(self, prompt: str = '> ', read_only: bool = False):
        self.prompt = prompt
        self.read_only = read_only
        self.env = global_env.copy()

    def handle(self, line: str) -> str:
        """Parse and (unless read-only) evaluate one line; return the output text."""
        try:
            print("解析中...", flush=True)
            expr = read(line)
        except KeyboardInterrupt:
            return "已中断解析。"
        except SyntaxError as e:
            return f"语法错误: {e}"

        if self.read_only:
            return repr(expr)

        try:
            value = expr.eval(self.env)
        except KeyboardInterrupt:
            return "已中断求值。"
        except NameError as e:
            return f"名称错误: {e}"
        except TypeError as e:
            return f"类型错误: {e}"
        except RecursionError:
            return "运行时错误: 递归深度超出限制"
        except Exception as e:
            return f"运行时错误: {type(e).__name__}: {e}"

        if value is None:
            if isinstance(expr, Name):
                return f"名称错误: 未定义的名称 '{expr.string}'"
            return "名称错误: 未定义的名称"
        return str(value)

    def run(self):
        """Start the interactive loop."""
        print(self.WELCOME)
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line.strip():
                continue
            print(self.handle(line))


def main(argv=None) -> int:
    args = sys.argv[1:] if argv is None else list(argv)
    read_only = False
    for arg in args:
        if arg == '--read':
            read_only = True
        else:
            print(f"无效参数: {arg}", file=sys.stderr)
            return 2
    REPL(read_only=read_only).run()
    return 0


if __name__ == '__main__':
    sys.exit(main())
