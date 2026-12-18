"""Interactive read-eval-print loop for PyCombinator.

Usage:
    python -m src.repl          interactive mode
    python -m src.repl --read   read-only mode (shows the repr of parsed expressions)
"""

import re
import sys

try:
    import readline  # noqa: F401  (enables line editing and history when available)
except ImportError:
    pass

from src.reader import read
from src.expr import global_env, Name, CallExpr, LambdaExpr


_SYNTAX_REASONS = (
    ("is not a token", "非法字符"),
    ("is not a numeral", "非法数字"),
    ("Incomplete expression", "表达式不完整"),
    ("Unexpected token", "意外的记号"),
    ("Duplicate parameter", "参数名重复"),
)


def _collect_undefined(expr, env, bound, out):
    """Collect names used in expr that are neither bound locally nor in env."""
    if isinstance(expr, Name):
        if expr.string not in bound and expr.string not in env and expr.string not in out:
            out.append(expr.string)
    elif isinstance(expr, CallExpr):
        _collect_undefined(expr.operator, env, bound, out)
        for operand in expr.operands:
            _collect_undefined(operand, env, bound, out)
    elif isinstance(expr, LambdaExpr):
        _collect_undefined(expr.body, env, bound | set(expr.parameters), out)
    return out


def find_undefined(expr, env):
    """Return the list of undefined names referenced by expr."""
    return _collect_undefined(expr, env, frozenset(), [])


def _syntax_reason(msg):
    if msg == "Incomplete expression":
        return "表达式不完整"
    for marker, reason in _SYNTAX_REASONS:
        if marker in msg:
            return reason
    return "语法错误"


def _locate_column(line, msg):
    """Estimate the 1-based column where a syntax error occurred."""
    if msg == "Incomplete expression":
        return len(line.rstrip()) + 1
    match = re.search(r"'(.+?)'", msg)
    if match:
        index = line.find(match.group(1))
        if index >= 0:
            return index + 1
    return None


class REPL:
    """Interactive PyCombinator environment."""

    def __init__(self, read_only=False):
        self.prompt = "PyCombinator> "
        self.read_only = read_only
        self.readOnlyMode = read_only
        self.promptText = self.prompt
        self.history_enabled = "readline" in sys.modules
        self.historyEnabled = self.history_enabled
        self.global_env = global_env.copy()

    def run(self):
        """Start the interactive loop. Ctrl-D or Ctrl-C at the prompt exits."""
        mode = "只读调试模式" if self.read_only else "交互模式"
        print(f"欢迎使用 PyCombinator 解释器（{mode}）。输入表达式后回车执行，Ctrl-D 或 Ctrl-C 退出。")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line.strip():
                continue
            try:
                self.execute(line)
            except KeyboardInterrupt:
                print("\n已中断当前解析/执行。")

    def execute(self, line):
        """Parse and (unless in read-only mode) evaluate one line, printing the outcome."""
        try:
            expr = read(line)
        except SyntaxError as err:
            self._report_syntax_error(line, err)
            return

        if self.read_only:
            print(repr(expr))
            return

        try:
            value = expr.eval(self.global_env)
        except ZeroDivisionError as err:
            print(f"运算错误：除数不能为零（{err}）")
        except TypeError as err:
            print(f"类型错误：{err}")
        except RecursionError as err:
            print(f"递归错误：递归深度超过限制（{err}）")
        except Exception as err:  # noqa: BLE001 - report any unexpected failure
            print(f"运行时错误：{err}")
        else:
            if value is None:
                names = find_undefined(expr, self.global_env)
                if names:
                    print("名称错误：未定义的名称 " + ", ".join(names))
                else:
                    print("求值失败：表达式未能产生结果")
            else:
                print(value)

    def _report_syntax_error(self, line, err):
        msg = str(err.args[0]) if err.args else str(err)
        reason = _syntax_reason(msg)
        column = _locate_column(line, msg)
        if column is not None:
            print(f"语法错误：{reason}（{msg}）第 1 行，第 {column} 列")
            print(f"  {line}")
            print("  " + " " * (column - 1) + "^")
        else:
            print(f"语法错误：{reason}（{msg}）")


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    read_only = False
    for arg in argv:
        if arg == "--read":
            read_only = True
        else:
            print(f"无效的命令行参数：{arg}。可用参数：--read")
            return 1
    REPL(read_only=read_only).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
