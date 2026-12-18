"""Interactive read-eval-print loop for PyCombinator."""

import sys

try:
    import readline  # noqa: F401  (enables history and line editing when available)
except ImportError:
    pass

from src.reader import read, INCOMPLETE_MESSAGE
from src.expr import global_env, Name

BANNER = "PyCombinator 解释器 (按 Ctrl-D 或 Ctrl-C 退出)"


def _is_interactive():
    try:
        return sys.stdin.isatty()
    except (AttributeError, ValueError):
        return False


class REPL:
    """Interactive PyCombinator environment."""

    def __init__(self, read_only=False):
        self.prompt = "PyCombinator> "
        self.continuation_prompt = "...> "
        self.read_only = read_only
        self.env = global_env.copy()

    def start(self):
        """Run the interactive loop until the user exits."""
        interactive = _is_interactive()
        if interactive:
            print(BANNER)
            if self.read_only:
                print("只读模式: 将显示输入表达式的 Python repr 表示")
        pending = ""
        while True:
            if interactive:
                prompt = self.continuation_prompt if pending else self.prompt
            else:
                prompt = ""
            try:
                line = input(prompt)
            except (EOFError, KeyboardInterrupt):
                if interactive:
                    print()
                break

            if pending:
                text = pending + "\n" + line
            else:
                if not line.strip():
                    continue
                text = line

            try:
                expr = read(text)
            except SyntaxError as e:
                if str(e) == INCOMPLETE_MESSAGE:
                    pending = text
                    continue
                pending = ""
                print(f"语法错误: {e}")
                continue
            except KeyboardInterrupt:
                pending = ""
                print("解析已中断")
                continue

            pending = ""
            if self.read_only:
                print(repr(expr))
                continue
            self._evaluate(expr)

    def _evaluate(self, expr):
        """Evaluate a parsed expression and print the result or an error."""
        try:
            value = expr.eval(self.env.copy())
            if value is None:
                if isinstance(expr, Name):
                    print(f"未定义的名称: '{expr.string}'")
                else:
                    print("求值失败")
                return
            print(value)
        except KeyboardInterrupt:
            print("求值已中断")
        except NameError as e:
            print(f"未定义的名称: {e}")
        except TypeError as e:
            print(f"类型错误: {e}")
        except RecursionError:
            print("递归深度超出限制")
        except ArithmeticError as e:
            print(f"数学错误: {e}")
        except ValueError as e:
            print(f"数值错误: {e}")
        except SyntaxError as e:
            print(f"语法错误: {e}")
        except Exception as e:
            print(f"运行时错误: {e}")


def main(argv=None):
    """Command-line entry point."""
    if argv is None:
        argv = sys.argv[1:]
    read_only = False
    for arg in argv:
        if arg == "--read":
            read_only = True
        else:
            print(f"未知参数: {arg}")
            print("用法: python -m src.repl [--read]")
            return 2
    REPL(read_only=read_only).start()
    return 0


if __name__ == "__main__":
    sys.exit(main())
