"""Interactive read-eval-print loop for PyCombinator.

Usage:
    python -m src.repl            interactive mode
    python -m src.repl --read     read-only mode (show repr of parsed expressions)
    python -m src.repl --debug    interactive mode, also show repr of each expression
"""
import sys

try:
    import readline  # noqa: F401  (enables history and line editing when available)
except ImportError:
    pass

from src.expr import global_env
from src.reader import read

PROMPT = "PyCombinator> "
CONTINUATION_PROMPT = "...          "
_KNOWN_OPTIONS = ("--read", "--debug", "-h", "--help")
_INCOMPLETE = "Incomplete expression"


class REPL:
    """Interactive environment for PyCombinator."""

    def __init__(self, read_only=False, debug=False):
        self.prompt = PROMPT
        self.continuation_prompt = CONTINUATION_PROMPT
        self.read_only = read_only
        self.debug = debug
        self.env = global_env.copy()
        self.history = []

    def _print_banner(self):
        mode = "只读模式 (显示解析结果)" if self.read_only else "交互模式"
        print(f"PyCombinator 解释器 - {mode}")
        print("输入 Ctrl-D 或 Ctrl-C 退出。")

    def run(self):
        """Run the main loop until the user exits."""
        self._print_banner()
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
            if self.handle(source):
                self.history.append(source)
                pending = []
        print("再见!")
        return 0

    def handle(self, source):
        """Parse and evaluate one source text.

        Returns False if the input is an incomplete expression that needs more lines,
        True once the input has been fully processed (successfully or not).
        """
        print("解析中... (Ctrl+C 可中断)", flush=True)
        try:
            expr = read(source)
        except KeyboardInterrupt:
            print("\n已中断解析")
            return True
        except SyntaxError as err:
            message = err.args[0] if err.args else str(err)
            if message == _INCOMPLETE:
                return False
            self._report_syntax_error(err)
            return True

        if self.read_only:
            print(repr(expr))
            return True
        if self.debug:
            print(f"[AST] {expr!r}")

        try:
            value = expr.eval(self.env)
        except KeyboardInterrupt:
            print("\n已中断执行")
            return True
        except RecursionError:
            print("运行时错误: 递归深度超出限制")
            return True
        except TypeError as err:
            print(f"类型错误: {err}")
            return True
        except ZeroDivisionError as err:
            print(f"数学错误: 除数不能为零 ({err})")
            return True
        except Exception as err:
            print(f"运行时错误: {err}")
            return True

        if value is None:
            print("错误: 表达式中包含未定义的变量名")
        else:
            print(value)
        return True

    @staticmethod
    def _report_syntax_error(err):
        message = err.args[0] if err.args else str(err)
        text = f"语法错误: {message}"
        if err.offset:
            text += f" (位置: 第 {err.offset} 个字符)"
        print(text)


def _usage():
    print("用法: python -m src.repl [--read] [--debug]")
    print("  --read   只读模式，显示表达式的 repr 形式")
    print("  --debug  调试模式，显示每个表达式的 repr 形式后再执行")


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    if "-h" in args or "--help" in args:
        _usage()
        return 0
    for arg in args:
        if arg not in _KNOWN_OPTIONS:
            print(f"无效参数: {arg}")
            _usage()
            return 2
    repl = REPL(read_only="--read" in args, debug="--debug" in args)
    return repl.run()


if __name__ == "__main__":
    sys.exit(main())
