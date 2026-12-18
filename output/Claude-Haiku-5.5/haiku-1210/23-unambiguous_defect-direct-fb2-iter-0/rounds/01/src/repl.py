"""Interactive read-eval-print loop for PyCombinator."""

import sys

from src.expr import global_env, evaluate_required
from src.reader import read

WELCOME = "欢迎使用 PyCombinator 解释器。输入表达式后回车执行，按 Ctrl-D 或 Ctrl-C 退出。"
USAGE_ERROR = "无效参数: {}。用法: python -m src.repl [--read]"


def _enable_history():
    """Enable history and line editing when the readline module is available."""
    try:
        import readline  # noqa: F401
    except ImportError:
        pass


class REPL:
    """Prompt-based interactive environment."""

    def __init__(self):
        self.prompt = "PyCombinator> "
        self.read_only = False
        self.env = global_env.copy()

    def run(self):
        _enable_history()
        print(WELCOME)
        while True:
            try:
                line = input(self.prompt)
            except EOFError:
                print()
                print("再见！")
                break
            except KeyboardInterrupt:
                print()
                print("再见！")
                break
            if not line.strip():
                continue
            try:
                self.process(line)
            except KeyboardInterrupt:
                print("\n已中断当前操作。")

    def process(self, line):
        """Parse and (unless in read-only mode) evaluate one input line."""
        try:
            expr = read(line)
        except SyntaxError as e:
            print(f"语法错误: {e}")
            return

        if self.read_only:
            print(repr(expr))
            return

        try:
            value = evaluate_required(expr, self.env)
        except NameError as e:
            print(f"名称错误: {e}")
        except TypeError as e:
            print(f"类型错误: {e}")
        except RecursionError:
            print("运行错误: 递归深度超出限制")
        except Exception as e:
            print(f"运行错误: {type(e).__name__}: {e}")
        else:
            print(value)


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]

    read_only = False
    for arg in argv:
        if arg == "--read":
            read_only = True
        else:
            print(USAGE_ERROR.format(arg))
            return 2

    sys.setrecursionlimit(5000)
    repl = REPL()
    repl.read_only = read_only
    if read_only:
        repl.prompt = "read> "
    repl.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
