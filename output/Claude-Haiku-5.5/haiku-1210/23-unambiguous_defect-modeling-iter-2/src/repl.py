"""Interactive read-eval-print loop for PyCombinator.

Usage:
    python -m src.repl            interactive mode
    python -m src.repl --read     read-only mode (shows repr of expressions)
    python -m src.repl --debug    interactive mode that also shows repr
"""

import sys

from src.expr import global_env
from src.reader import read
from src.evaluator import Evaluator


HELP_TEXT = """\
可用语法:
  数字:        1, 2.5
  函数调用:    add(1, 2)
  Lambda:      lambda x, y: add(x, y)
  无参 lambda: lambda: 1
  立即调用:    (lambda x: mul(x, x))(5)
内置函数:
  add, mul (可变参数); sub, div, mod, pow (两个参数)
  neg, abs, sqrt, floor, ceil, round, int, float (一个参数)
  max, min (可变参数)
命令:
  :help  显示帮助    :quit / :exit  退出
注意: 不支持负数字面量，请使用 neg(3) 表示 -3。
"""


def _enable_history():
    try:
        import readline  # noqa: F401  (enables history and line editing)
    except ImportError:
        pass


class REPL:
    """Read-eval-print loop holding the evaluation environment."""

    def __init__(self, prompt="PyCombinator> ", read_only=False,
                 debug_mode=False, history_enabled=True):
        self.prompt = prompt
        self.read_only = read_only
        self.debug_mode = debug_mode
        self.history_enabled = history_enabled
        self.env = global_env.copy()
        self.evaluator = Evaluator()

    def _print_syntax_error(self, error):
        print(f"语法错误: {error}")
        offset = getattr(error, "offset", None)
        if offset:
            print(f"  位置: 第 {offset} 个字符")

    def handle_line(self, line):
        """Parse and process one line of input, printing the outcome."""
        try:
            print("正在解析...", end="\r", flush=True)
            expr = read(line)
            print(" " * len("正在解析..."), end="\r")
        except SyntaxError as error:
            print()
            self._print_syntax_error(error)
            return
        except KeyboardInterrupt:
            print("\n解析已被用户中断")
            return

        if self.read_only or self.debug_mode:
            print(repr(expr))
        if self.read_only:
            return

        try:
            result = self.evaluator.evaluate(expr, self.env)
        except KeyboardInterrupt:
            print("\n执行已被用户中断")
            return

        if result.success:
            print(result.value)
        else:
            print(f"错误: {result.error_message}")

    def run(self):
        """Start the interactive loop. Ctrl-C or Ctrl-D exits."""
        if self.history_enabled:
            _enable_history()
        mode = "只读模式" if self.read_only else "交互模式"
        print(f"PyCombinator 解释器 ({mode})，输入 :help 查看帮助，"
              "Ctrl-D 或 :quit 退出。")
        while True:
            try:
                line = input(self.prompt)
            except EOFError:
                print()
                break
            except KeyboardInterrupt:
                print("\n再见！")
                break
            stripped = line.strip()
            if not stripped:
                continue
            if stripped in (":quit", ":exit"):
                break
            if stripped == ":help":
                print(HELP_TEXT)
                continue
            self.handle_line(stripped)
        print("再见！")


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    known = {"--read", "--debug"}
    unknown = [a for a in args if a not in known]
    if unknown:
        print(f"未知参数: {' '.join(unknown)}")
        print("用法: python -m src.repl [--read] [--debug]")
        return 2
    repl = REPL(read_only="--read" in args, debug_mode="--debug" in args)
    repl.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
