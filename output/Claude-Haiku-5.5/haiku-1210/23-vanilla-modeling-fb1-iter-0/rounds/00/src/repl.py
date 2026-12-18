"""Interactive read-eval-print loop for PyCombinator."""

import sys

from src.expr import global_env
from src.reader import read, tokenize

PROMPT = "> "


class REPL:
    """Command-line interactive environment.

    Usage: python -m src.repl [--read] [--debug]
    --read  : read-only mode, only shows the Python representation of parsed input
    --debug : shows debugging information (tokens and Python representation)
    """

    def __init__(self, read_only=False, debug=False):
        self.prompt = PROMPT
        self.read_only_mode = read_only
        self.debug_mode = debug
        self.history_enabled = False
        self.env = global_env.copy()

    def _setup_history(self):
        try:
            import readline  # noqa: F401  (enables history and line editing)
            self.history_enabled = True
        except ImportError:
            self.history_enabled = False

    def _print_banner(self):
        mode = "只读模式" if self.read_only_mode else "执行模式"
        print(f"PyCombinator 解释器 ({mode})")
        print("输入表达式后回车执行，按 Ctrl-D 或 Ctrl-C 退出。")

    def run(self):
        """Start the interactive loop. Exits on Ctrl-D or Ctrl-C at the prompt."""
        self._setup_history()
        self._print_banner()
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line.strip():
                continue
            self.process_line(line)
        print("再见！")

    def process_line(self, line):
        """Parse and (unless read-only) evaluate one line of input, printing the result."""
        if self.debug_mode:
            print("[解析状态] 正在进行词法与语法分析...")
        try:
            if self.debug_mode:
                print(f"[词法单元] {tokenize(line)}")
            expr = read(line)
        except SyntaxError as e:
            print(f"语法错误: {e}")
            return
        except KeyboardInterrupt:
            print("\n解析已被用户中断")
            return

        if self.debug_mode or self.read_only_mode:
            print(f"Python 表示: {expr!r}")
        if self.read_only_mode:
            return

        try:
            value = expr.eval(self.env)
        except KeyboardInterrupt:
            print("\n执行已被用户中断")
            return
        except TypeError as e:
            print(f"类型错误: {e}")
            return
        except RecursionError:
            print("运行时错误: 递归深度超出限制")
            return
        except Exception as e:
            print(f"运行时错误: {e}")
            return

        if value is None:
            print("错误: 表达式中包含未定义的变量或函数名")
            return
        print(value)


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    read_only = False
    debug = False
    for arg in argv:
        if arg == "--read":
            read_only = True
        elif arg == "--debug":
            debug = True
        else:
            print(f"错误: 无法识别的参数 '{arg}'")
            print("用法: python -m src.repl [--read] [--debug]")
            return 2
    REPL(read_only=read_only, debug=debug).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
