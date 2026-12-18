"""Interactive read-eval-print loop for PyCombinator."""

import sys

from src.reader import read
from src.expr import global_env

try:
    import readline  # noqa: F401  (enables line editing and history when available)
except ImportError:  # pragma: no cover
    readline = None


WELCOME = "欢迎使用 PyCombinator 解释器。输入表达式后按回车执行，按 Ctrl-D 或 Ctrl-C 退出。"
READ_ONLY_NOTICE = "只读模式：仅解析表达式并显示其 Python 表示形式（repr）。"
USAGE = "用法: python -m src.repl [--read]"


class REPL:
    """Interactive environment for PyCombinator."""

    def __init__(self, read_only=False):
        self.prompt = "> "
        self.continuation_prompt = "... "
        self.read_only_mode = read_only
        self.history_enabled = readline is not None
        self.env = global_env.copy()

    def evaluate(self, source):
        """Parse and (unless in read-only mode) evaluate source; return output text."""
        expr = read(source)
        if self.read_only_mode:
            return repr(expr)
        value = expr.eval(self.env)
        if value is None:
            raise LookupError("表达式包含未定义的名称，无法求值")
        return str(value)

    def _report(self, kind, err):
        print(f"{kind}: {err}")

    def run(self):
        print(WELCOME)
        if self.read_only_mode:
            print(READ_ONLY_NOTICE)
        pending = []
        while True:
            prompt = self.continuation_prompt if pending else self.prompt
            try:
                line = input(prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not pending and not line.strip():
                continue
            pending.append(line)
            source = "\n".join(pending)
            try:
                output = self.evaluate(source)
            except SyntaxError as err:
                if str(err) == "Incomplete expression":
                    continue
                self._report("语法错误", err)
            except TypeError as err:
                self._report("类型错误", err)
            except LookupError as err:
                self._report("未定义的名称", err)
            except KeyboardInterrupt:
                print("\n已中断当前输入的解析/求值")
            except Exception as err:
                self._report("运行时错误", f"{type(err).__name__}: {err}")
            else:
                print(output)
            pending = []


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    read_only = False
    for arg in args:
        if arg == "--read":
            read_only = True
        else:
            print(f"未知参数: {arg}")
            print(USAGE)
            return 2
    REPL(read_only=read_only).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
