"""Interactive read-eval-print loop for PyCombinator.

Usage:
    python -m src.repl          # interactive evaluation
    python -m src.repl --read   # read-only mode: show repr of parsed expressions
    python -m src.repl --debug  # also show repr of each expression before evaluation
"""

import sys

from src.expr import global_env, undefined_name
from src.reader import read

HELP_TEXT = """可用命令:
  :help     显示帮助信息
  :debug    切换调试模式（显示表达式的 Python 表示）
  :quit     退出程序 (也可按 Ctrl-D 或 Ctrl-C)

语法示例:
  add(1, 2)                       -> 3
  (lambda x, y: mul(x, y))(3, 4)  -> 12
  lambda x: add(x, 1)             -> <lambda(x)>
内置函数: add, mul, sub, div, mod, pow, neg, abs, max, min,
          floor, ceil, int, float"""


def _enable_history():
    """Enable line editing and history if the readline module is available."""
    try:
        import readline  # noqa: F401
        return True
    except ImportError:
        return False


class REPL:
    """Interactive environment for PyCombinator."""

    def __init__(self, mode="eval", debug_mode=False):
        self.mode = mode
        self.prompt = "PyCombinator> "
        self.history_enabled = _enable_history()
        self.debug_mode = debug_mode
        self.env = global_env.copy()

    def run(self):
        """Start the prompt loop until the user exits."""
        print("PyCombinator 解释器 (输入 :help 查看帮助, Ctrl-D 退出)")
        if self.mode == "read":
            print("当前为只读模式：将显示每个表达式的 Python 表示。")
        while True:
            try:
                line = input(self.prompt)
            except EOFError:
                print()
                break
            except KeyboardInterrupt:
                print()
                break
            if not self.handle_line(line):
                break
        print("再见!")

    def handle_line(self, line):
        """Process a single input line. Returns False when the REPL should exit."""
        text = line.strip()
        if not text:
            return True
        if text.startswith(":"):
            return self._handle_command(text)
        try:
            return self._process(text)
        except KeyboardInterrupt:
            print("\n已中断")
            return True

    def _handle_command(self, text):
        command = text.split()[0]
        if command in (":quit", ":exit"):
            return False
        if command == ":debug":
            self.debug_mode = not self.debug_mode
            state = "开启" if self.debug_mode else "关闭"
            print(f"调试模式已{state}")
            return True
        if command == ":help":
            print(HELP_TEXT)
            return True
        print(f"未知命令: {command} (输入 :help 查看帮助)")
        return True

    def _show_status(self):
        sys.stdout.write("正在解析...")
        sys.stdout.flush()

    def _clear_status(self):
        sys.stdout.write("\r\033[K")
        sys.stdout.flush()

    def _process(self, text):
        self._show_status()
        try:
            expr = read(text)
        except SyntaxError as e:
            self._clear_status()
            print(f"语法错误: {e}")
            return True
        self._clear_status()

        if self.mode == "read":
            print(repr(expr))
            return True

        if self.debug_mode:
            print(f"[调试] {expr!r}")

        missing = undefined_name(expr, self.env)
        if missing is not None:
            print(f"未定义的名称: '{missing}'")
            return True

        try:
            value = expr.eval(self.env)
        except TypeError as e:
            print(f"类型错误: {e}")
        except ZeroDivisionError:
            print("运行时错误: 除数不能为零")
        except RecursionError:
            print("运行时错误: 递归深度超出限制")
        except Exception as e:
            print(f"运行时错误: {e}")
        else:
            if value is None:
                print("求值失败: 表达式包含无法求值的部分")
            else:
                print(value)
        return True


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    mode = "eval"
    debug_mode = False
    for arg in argv:
        if arg == "--read":
            mode = "read"
        elif arg == "--debug":
            debug_mode = True
        else:
            print(f"未知参数: {arg}")
            print("用法: python -m src.repl [--read] [--debug]")
            return 2
    sys.setrecursionlimit(5000)
    REPL(mode=mode, debug_mode=debug_mode).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
