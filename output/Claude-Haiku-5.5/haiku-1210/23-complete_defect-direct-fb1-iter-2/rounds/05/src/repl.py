"""Interactive read-eval-print loop for PyCombinator."""

import sys

from src.expr import global_env
from src.reader import INCOMPLETE, read

try:  # enable history and line editing when available
    import readline  # noqa: F401
except ImportError:
    pass


USAGE = "用法: python -m src.repl [--read]"


class REPL:
    """Interactive PyCombinator environment."""

    def __init__(self, read_only=False):
        self.prompt = "PyCombinator> "
        self.continuation_prompt = "...          "
        self.read_only = read_only
        self.env = global_env.copy()
        self.interactive = sys.stdin.isatty()

    def run(self):
        if self.interactive:
            mode = "只读调试模式" if self.read_only else "交互模式"
            print(f"PyCombinator 解释器 ({mode})，按 Ctrl-D 或 Ctrl-C 退出。")
        while True:
            try:
                source = self.read_source()
            except (EOFError, KeyboardInterrupt):
                if self.interactive:
                    print()
                break
            self.process(source)

    def _prompt_for(self, lines):
        if not self.interactive:
            return ""
        return self.prompt if not lines else self.continuation_prompt

    def read_source(self):
        """Read one complete input, prompting for more lines while it is incomplete.

        Ctrl-C while a multi-line input is pending cancels that input.
        Ctrl-C or Ctrl-D at the first prompt is propagated to the caller.
        """
        lines = []
        while True:
            try:
                line = input(self._prompt_for(lines))
            except KeyboardInterrupt:
                if not lines:
                    raise
                print("\n已取消当前输入")
                return ""
            lines.append(line)
            source = "\n".join(lines)
            if not source.strip():
                return ""
            if self._is_incomplete(source):
                continue
            return source

    @staticmethod
    def _is_incomplete(source):
        try:
            read(source)
        except SyntaxError as error:
            return str(error) == INCOMPLETE
        return False

    def process(self, source):
        """Parse and (unless in read-only mode) evaluate one input."""
        if not source.strip():
            return
        if self.read_only:
            self._process_read_only(source)
            return
        try:
            expr = read(source)
            value = expr.eval(self.env)
            if value is None:
                print("错误: 表达式中包含未定义的名称 (undefined name)")
            else:
                print(value)
        except SyntaxError as error:
            print(f"语法错误: {error}")
        except TypeError as error:
            print(f"类型错误: {error}")
        except ZeroDivisionError as error:
            print(f"数学错误: {error}")
        except RecursionError:
            print("递归错误: 递归深度超出限制")
        except KeyboardInterrupt:
            print("\n已中断")
        except Exception as error:  # noqa: BLE001
            print(f"运行错误: {error}")

    def _process_read_only(self, source):
        try:
            expr = read(source)
            print(repr(expr))
        except SyntaxError as error:
            print(f"语法错误: {error}")
        except KeyboardInterrupt:
            print("\n已中断")
        except Exception as error:  # noqa: BLE001
            print(f"运行错误: {error}")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    unknown = [arg for arg in argv if arg != "--read"]
    if unknown:
        print(f"无法识别的参数: {' '.join(unknown)}")
        print(USAGE)
        return 2
    read_only = "--read" in argv
    REPL(read_only=read_only).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
