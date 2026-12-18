"""Interactive read-eval-print loop for PyCombinator.

Usage:
    python -m src.repl           interactive mode
    python -m src.repl --read    read-only mode: show the repr of each parsed expression
    python -m src.repl --debug   debug mode: show repr and status messages
"""

import sys

from src.reader import read
from src.expr import global_env, Number

INCOMPLETE_MESSAGE = "Incomplete expression"

HELP_TEXT = """可用命令:
  :help     显示帮助
  :debug    切换调试模式（显示表达式的 repr）
  :quit     退出程序 (也可使用 Ctrl-D / Ctrl-C)

表达式示例:
  add(1, mul(2, 3))
  (lambda x: mul(x, x))(5)
  (lambda f: lambda x: f(f(x)))(lambda y: add(y, 1))(0)"""


class REPL:
    """Interactive PyCombinator environment.

    Constructing a REPL does not start the loop; call run() for that.
    """

    def __init__(self, read_only: bool = False, debug: bool = False,
                 history: bool = True):
        self.prompt = "PyCombinator> "
        self.continuationPrompt = "...> "
        self.historyEnabled = history
        self.readOnlyMode = read_only
        self.debugMode = debug
        if self.historyEnabled:
            self._enable_history()

    def _enable_history(self) -> None:
        """Enable command-line editing and history when readline is available."""
        try:
            import readline  # noqa: F401  (imported for its side effects)
        except ImportError:
            self.historyEnabled = False

    # -- formatting ---------------------------------------------------------

    def format_value(self, value) -> str:
        if isinstance(value, Number):
            return str(value.value)
        return str(value)

    def format_syntax_error(self, source: str, error: SyntaxError) -> str:
        message = str(error)
        offset = getattr(error, "offset", None)
        if not offset:
            return f"语法错误: {message}"
        pos = min(max(offset - 1, 0), len(source))
        line_no = source.count("\n", 0, pos) + 1
        line_start = source.rfind("\n", 0, pos) + 1
        line_end = source.find("\n", pos)
        if line_end == -1:
            line_end = len(source)
        column = pos - line_start + 1
        line_text = source[line_start:line_end]
        caret = " " * (column - 1) + "^"
        return (
            f"语法错误 (第{line_no}行, 第{column}列): {message}\n"
            f"  {line_text}\n  {caret}"
        )

    # -- evaluation ---------------------------------------------------------

    def evaluate_expression(self, expr) -> str:
        """Evaluate expr in a fresh copy of the global environment.

        Returns the text to display to the user.
        """
        try:
            result = expr.eval(global_env.copy())
        except TypeError as error:
            return f"类型错误: {error}"
        except ZeroDivisionError as error:
            return f"数学错误: {error}"
        except RecursionError:
            return "运行错误: 递归深度超出限制"
        except Exception as error:  # noqa: BLE001 - report any runtime failure
            return f"运行错误: {error}"
        if result is None:
            return "错误: 存在未定义的名称，无法求值"
        return self.format_value(result)

    def _handle_expression(self, expr) -> None:
        if self.debugMode or self.readOnlyMode:
            print(f"表达式 repr: {expr!r}")
        if self.readOnlyMode:
            return
        if self.debugMode:
            print("[求值中...]")
        print(self.evaluate_expression(expr))

    # -- commands -----------------------------------------------------------

    def _handle_command(self, command: str) -> bool:
        """Handle a ':' command. Returns False when the REPL should exit."""
        name = command.split()[0]
        if name in (":quit", ":exit"):
            return False
        if name == ":help":
            print(HELP_TEXT)
        elif name == ":debug":
            self.debugMode = not self.debugMode
            state = "开启" if self.debugMode else "关闭"
            print(f"调试模式已{state}")
        else:
            print(f"未知命令: {name}，输入 :help 查看帮助")
        return True

    # -- main loop ----------------------------------------------------------

    def run(self) -> None:
        """Start the interactive loop until the user exits."""
        mode = "只读模式" if self.readOnlyMode else "交互模式"
        print(f"欢迎使用 PyCombinator 解释器（{mode}）。")
        print("输入 :help 查看帮助，Ctrl-D 或 Ctrl-C 退出。")

        pending = []  # lines of a multi-line expression still being entered
        while True:
            prompt = self.continuationPrompt if pending else self.prompt
            try:
                line = input(prompt)
            except EOFError:
                print()
                break
            except KeyboardInterrupt:
                print()
                if pending:
                    pending = []
                    print("已取消当前输入")
                    continue
                break

            if not pending:
                stripped = line.strip()
                if not stripped:
                    continue
                if stripped.startswith(":"):
                    if not self._handle_command(stripped):
                        break
                    continue

            pending.append(line)
            source = "\n".join(pending)

            try:
                if self.debugMode:
                    print("[解析中...]")
                expr = read(source)
            except SyntaxError as error:
                if str(error) == INCOMPLETE_MESSAGE:
                    # Keep collecting lines until the expression is complete.
                    continue
                pending = []
                print(self.format_syntax_error(source, error))
                continue
            except KeyboardInterrupt:
                pending = []
                print("\n已中断解析")
                continue

            pending = []
            try:
                self._handle_expression(expr)
            except KeyboardInterrupt:
                print("\n已中断求值")


def main(argv=None) -> int:
    if argv is None:
        argv = sys.argv[1:]
    read_only = "--read" in argv
    debug = "--debug" in argv
    REPL(read_only=read_only, debug=debug).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
