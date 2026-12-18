"""Interactive read-eval-print loop for PyCombinator.

Usage:
    python -m src.repl            # interactive evaluation
    python -m src.repl --read     # read-only mode: print repr() of parsed expressions
"""
import sys

try:
    import readline  # noqa: F401  (enables history and line editing when available)
except ImportError:
    pass

from src.expr import global_env
from src.reader import read


class REPL:
    """The interactive environment."""

    def __init__(self, read_only=False, prompt="> "):
        self.read_only = read_only
        self.prompt = prompt

    def _welcome(self):
        mode = "只读解析模式" if self.read_only else "交互执行模式"
        print(f"PyCombinator 解释器（{mode}）")
        print("输入表达式后回车执行，按 Ctrl-D 或 Ctrl-C 退出。")

    def process_line(self, line, env):
        """Parse and (unless read-only) evaluate one line; return the output text."""
        print("正在解析…")
        try:
            expr = read(line)
        except KeyboardInterrupt:
            return "已中断解析"
        except SyntaxError as err:
            return f"语法错误：{err}"

        if self.read_only:
            return repr(expr)

        try:
            value = expr.eval(env)
        except KeyboardInterrupt:
            return "已中断执行"
        except TypeError as err:
            return f"类型错误：{err}"
        except RecursionError:
            return "运行时错误：递归深度超出限制"
        except Exception as err:
            return f"运行时错误：{err}"

        if value is None:
            return "求值失败：存在未定义的名称或无效的表达式"
        return str(value)

    def run(self):
        """Start the read-eval-print loop. Exits on Ctrl-C or Ctrl-D at the prompt."""
        env = global_env.copy()
        self._welcome()
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line.strip():
                continue
            print(self.process_line(line, env))


def main(argv=None):
    args = sys.argv[1:] if argv is None else list(argv)
    read_only = "--read" in args
    REPL(read_only=read_only).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
