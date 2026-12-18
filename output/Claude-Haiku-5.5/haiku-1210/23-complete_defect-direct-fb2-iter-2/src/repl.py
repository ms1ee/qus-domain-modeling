"""Interactive read-eval-print loop for PyCombinator."""

import sys

from src.expr import eval_checked, global_env
from src.reader import read

WELCOME = "PyCombinator 解释器 (输入表达式后回车执行，Ctrl-D 或 Ctrl-C 退出)"


def _status(message):
    """Status, banner and prompt text go to stderr so stdout only carries results."""
    print(message, file=sys.stderr, flush=True)


class REPL:
    """Interactive environment. Constructing it does not start the loop."""

    def __init__(self, read_only: bool = False, debug: bool = False):
        self.prompt = "pyc> "
        self.read_only = read_only
        self.debug = debug
        self.env = global_env.copy()

    def _setup_history(self):
        try:
            import readline  # noqa: F401  (enables history and line editing)
        except ImportError:
            pass

    def _read_line(self):
        if sys.stdin is not None and sys.stdin.isatty():
            return input(self.prompt)
        # Non-interactive input: keep the prompt out of stdout.
        sys.stderr.write(self.prompt)
        sys.stderr.flush()
        return input()

    def process_line(self, line):
        """Parse and (unless in read-only mode) evaluate one input line."""
        _status("正在解析...")
        try:
            expr = read(line)
        except SyntaxError as e:
            print("语法错误：%s" % e, flush=True)
            return

        if self.read_only:
            print(repr(expr), flush=True)
            return
        if self.debug:
            print("调试信息：%r" % (expr,), flush=True)

        try:
            value = eval_checked(expr, self.env)
        except NameError as e:
            print("名称错误：%s" % e, flush=True)
        except TypeError as e:
            print("类型错误：%s" % e, flush=True)
        except ZeroDivisionError as e:
            print("数学错误：%s" % e, flush=True)
        except RecursionError:
            print("递归错误：递归深度过深", flush=True)
        except Exception as e:
            print("运行错误：%s" % e, flush=True)
        else:
            print(value, flush=True)

    def run(self):
        self._setup_history()
        _status(WELCOME)
        if self.read_only:
            _status("只读模式：仅显示表达式的 Python 表示形式。")
        while True:
            try:
                line = self._read_line()
            except (EOFError, KeyboardInterrupt):
                _status("")
                _status("再见！")
                break
            if not line.strip():
                continue
            try:
                self.process_line(line)
            except KeyboardInterrupt:
                _status("已中断当前表达式的处理。")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    known = {"--read", "--debug"}
    for arg in argv:
        if arg not in known:
            print("未知参数：%s" % arg)
            print("用法：python -m src.repl [--read] [--debug]")
            return 1
    sys.setrecursionlimit(10000)
    repl = REPL(read_only="--read" in argv, debug="--debug" in argv)
    repl.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
