"""Interactive read-eval-print loop for PyCombinator.

Usage:
    python -m src.repl           start the interactive environment
    python -m src.repl --read    read-only mode: print repr of parsed expressions
"""

import sys

from src.reader import read, INCOMPLETE
from src.expr import global_env, undefined_names

try:
    import readline  # noqa: F401  (enables history and line editing if available)
except ImportError:
    pass

BANNER = "PyCombinator 解释器 (按 Ctrl-D 或 Ctrl-C 退出)"


class REPL:
    """The interactive environment. Constructing it does not start the loop."""

    def __init__(self):
        self.prompt = "PyCombinator> "
        self.continuation_prompt = "...> "
        self.read_only = False
        self.show_status = True
        self.env = global_env.copy()

    def run(self):
        """Start the interactive loop."""
        print(BANNER)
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
                if self.show_status and len(pending) == 1:
                    print("正在解析...")
                expr = read(source)
            except KeyboardInterrupt:
                print("\n解析已中断")
                pending = []
                continue
            except SyntaxError as e:
                if str(e) == INCOMPLETE:
                    continue
                self._report_syntax_error(e, source)
                pending = []
                continue
            pending = []
            self._run(expr)

    def _report_syntax_error(self, error, source):
        print(f"语法错误: {error}")
        pos = getattr(error, "pos", None)
        if pos is not None:
            print(source)
            print(" " * pos + "^")

    def _run(self, expr):
        if self.read_only:
            print(repr(expr))
            return
        missing = undefined_names(expr, self.env)
        if missing:
            names = ", ".join(f"'{m}'" for m in missing)
            print(f"错误: 未定义的名称 {names}")
            return
        try:
            value = expr.eval(self.env)
        except KeyboardInterrupt:
            print("\n计算已中断")
            return
        except TypeError as e:
            print(f"类型错误: {e}")
            return
        except ZeroDivisionError as e:
            print(f"数学错误: {e}")
            return
        except RecursionError:
            print("错误: 递归深度超出限制")
            return
        except Exception as e:
            print(f"运行时错误: {e}")
            return
        if value is None:
            print("错误: 求值失败")
            return
        print(value)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    repl = REPL()
    unknown = [arg for arg in argv if arg != "--read"]
    if unknown:
        print(f"未知参数: {' '.join(unknown)}")
        print("用法: python -m src.repl [--read]")
        return 2
    if "--read" in argv:
        repl.read_only = True
    repl.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
