"""Interactive read-eval-print loop for PyCombinator.

Run with:
    python -m src.repl            interactive evaluation
    python -m src.repl --read     read-only mode: show repr() of parsed expressions
    python -m src.repl --debug    evaluation with debug output of expression repr
"""
import re
import sys

from src.expr import global_env
from src.reader import read

_INCOMPLETE = "Incomplete expression"
_ASSIGN_RE = re.compile(r"\s*([A-Za-z_][A-Za-z0-9_]*)\s*=(?!=)(.*)", re.DOTALL)

BANNER = "PyCombinator 解释器 (输入 :help 查看帮助，Ctrl-D 或 Ctrl-C 退出)"

HELP_TEXT = """\
可用命令:
  :help          显示帮助信息
  :debug         开启/关闭调试模式 (显示表达式的 Python 表示)
  :quit, :exit   退出程序
语法:
  数字:      1, 2.5
  名称:      x, add
  函数调用:  add(1, 2)
  匿名函数:  lambda x, y: add(x, y)
  变量定义:  name = 表达式   (定义后可在其他表达式中使用，也可用于递归)
内置函数: add sub mul div mod pow neg abs floor ceil sqrt round int float max min
"""

USAGE = """\
用法: python -m src.repl [--read] [--debug]
  --read   只读模式: 显示表达式的 Python repr，不执行求值
  --debug  调试模式: 在求值前显示表达式的 Python repr
"""


class REPL:
    """Interactive PyCombinator environment."""

    def __init__(self, prompt="PyCombinator> ", mode="eval",
                 history_enabled=True, debug_mode=False):
        if mode not in ("eval", "read"):
            raise ValueError("mode must be 'eval' or 'read'")
        self.prompt = prompt
        self.continuation_prompt = "... "
        self.mode = mode
        self.history_enabled = history_enabled
        self.debug_mode = debug_mode
        self.env = global_env.copy()
        self._exit_requested = False

    def start(self):
        """Run the interactive loop until the user exits."""
        if self.history_enabled:
            self._enable_history()
        print(BANNER)
        if self.mode == "read":
            print("当前为只读模式，将显示表达式的 Python repr。")
        while not self._exit_requested:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            stripped = line.strip()
            if not stripped:
                continue
            if stripped.startswith(":"):
                self.handle_command(stripped)
            else:
                self.process_input(line)
        print("再见!")

    def handle_command(self, command):
        """Handle a REPL command such as :help or :debug."""
        name = command.split()[0]
        if name in (":quit", ":exit"):
            self._exit_requested = True
        elif name == ":help":
            print(HELP_TEXT)
        elif name == ":debug":
            self.debug_mode = not self.debug_mode
            print("调试模式已" + ("开启" if self.debug_mode else "关闭"))
        else:
            print(f"未知命令: {name}，输入 :help 查看帮助")

    def process_input(self, text):
        """Parse and (unless in read mode) evaluate one user input."""
        target, source = self._split_assignment(text)
        expr = self._read_complete(source)
        if expr is None:
            return
        if self.mode == "read":
            print(repr(expr))
            return
        if self.debug_mode:
            print(f"[调试] {expr!r}")
        self._evaluate_and_show(expr, target)

    def _split_assignment(self, text):
        match = _ASSIGN_RE.match(text)
        if match:
            return match.group(1), match.group(2)
        return None, text

    def _read_complete(self, source):
        """Read an expression, prompting for continuation lines if incomplete."""
        while True:
            try:
                return read(source)
            except SyntaxError as err:
                if str(err) != _INCOMPLETE:
                    print(f"语法错误: {err}")
                    return None
            try:
                more = input(self.continuation_prompt)
            except EOFError:
                print()
                self._exit_requested = True
                return None
            except KeyboardInterrupt:
                print("\n已中断解析，取消当前输入")
                return None
            source += "\n" + more

    def _evaluate_and_show(self, expr, target):
        try:
            value = expr.eval(self.env)
        except KeyboardInterrupt:
            print("\n计算已中断")
            return
        except RecursionError:
            print("运行错误: 递归深度超出限制")
            return
        except TypeError as err:
            print(f"类型错误: {err}")
            return
        except ZeroDivisionError as err:
            print(f"数学错误: {err}")
            return
        except ValueError as err:
            print(f"数值错误: {err}")
            return
        except Exception as err:
            print(f"运行错误: {err}")
            return

        if value is None:
            print("错误: 表达式中存在未定义的名称")
            return
        if target is not None:
            self.env[target] = value
            print(f"{target} = {value}")
        else:
            print(value)

    def _enable_history(self):
        try:
            import readline  # noqa: F401  (enables history and line editing)
        except ImportError:
            pass


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    mode = "eval"
    debug = False
    for arg in args:
        if arg in ("--read", "-r"):
            mode = "read"
        elif arg in ("--debug", "-d"):
            debug = True
        elif arg in ("-h", "--help"):
            print(USAGE)
            return 0
        else:
            print(f"未知参数: {arg}")
            print(USAGE)
            return 2
    sys.setrecursionlimit(max(sys.getrecursionlimit(), 3000))
    REPL(mode=mode, debug_mode=debug).start()
    return 0


if __name__ == "__main__":
    sys.exit(main())
