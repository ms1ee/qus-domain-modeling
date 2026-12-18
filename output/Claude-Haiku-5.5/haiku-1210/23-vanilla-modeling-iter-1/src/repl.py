"""Interactive read-eval-print loop for PyCombinator."""

import argparse

from src.reader import read
from src.expr import global_env

try:
    import readline  # noqa: F401  (enables history and line editing)
    _HAS_READLINE = True
except ImportError:
    _HAS_READLINE = False


class REPL:
    """Interactive environment. Constructing it does not start the loop."""

    def __init__(self, read_only=False):
        self.prompt = "> "
        self.continuation_prompt = "... "
        self.read_only_mode = read_only
        self.history_enabled = _HAS_READLINE

    def parse(self, source):
        """Parse source text into an expression tree."""
        return read(source)

    def evaluate(self, expr):
        """Evaluate an expression and print the outcome."""
        try:
            result = expr.eval(global_env.copy())
        except KeyboardInterrupt:
            print("已中断求值")
            return
        except RecursionError:
            print("错误：递归深度超过限制")
            return
        except TypeError as exc:
            print(f"类型错误：{exc}")
            return
        except Exception as exc:  # noqa: BLE001
            print(f"运行时错误：{type(exc).__name__}: {exc}")
            return
        if result is None:
            print("错误：存在未定义的名称 (undefined name)")
        else:
            print(result)

    def handle_source(self, source):
        """Parse and process one complete query.

        Returns True if the source is incomplete and more input is needed.
        """
        try:
            expr = self.parse(source)
        except KeyboardInterrupt:
            print("已中断解析")
            return False
        except SyntaxError as exc:
            if str(exc) == "Incomplete expression":
                return True
            print(f"语法错误：{exc}")
            return False

        if self.read_only_mode:
            print(repr(expr))
        else:
            self.evaluate(expr)
        return False

    def run(self):
        """Start the interactive loop. Ctrl-D or Ctrl-C at the prompt exits."""
        print("PyCombinator 解释器 (按 Ctrl-D 或 Ctrl-C 退出)")
        if self.read_only_mode:
            print("读取模式：输入表达式后将显示其 Python 表示")
        pending = ""
        while True:
            prompt = self.continuation_prompt if pending else self.prompt
            try:
                line = input(prompt)
            except EOFError:
                print()
                break
            except KeyboardInterrupt:
                print()
                if pending:
                    pending = ""
                    print("已取消当前输入")
                    continue
                break

            if pending:
                source = pending + "\n" + line
            else:
                if not line.strip():
                    continue
                source = line

            if not source.strip():
                pending = ""
                continue

            if self.handle_source(source):
                pending = source
            else:
                pending = ""


def main(argv=None):
    parser = argparse.ArgumentParser(description="PyCombinator 解释器")
    parser.add_argument(
        "--read",
        action="store_true",
        help="只读模式：显示表达式的 Python repr 表示，不执行求值",
    )
    args = parser.parse_args(argv)
    REPL(read_only=args.read).run()


if __name__ == "__main__":
    main()
