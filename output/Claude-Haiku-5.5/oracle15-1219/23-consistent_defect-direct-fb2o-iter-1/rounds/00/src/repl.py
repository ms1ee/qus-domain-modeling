"""Interactive read-eval-print loop for PyCombinator."""

import sys

from src.expr import global_env, evaluate_expr
from src.reader import read


class REPL:
    """Command-line interactive environment."""

    def __init__(self, read_only=False):
        self.prompt = '> '
        self.read_only = read_only
        self.env = global_env.copy()

    def run(self):
        """Start the interaction loop. Ctrl-C or Ctrl-D exits."""
        mode = "（只读调试模式）" if self.read_only else ""
        print(f"PyCombinator 解释器{mode}，按 Ctrl-D 或 Ctrl-C 退出。")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line.strip():
                continue
            self.handle_line(line)
        print("再见！")

    def handle_line(self, line):
        """Parse and (unless in read-only mode) evaluate one line of input."""
        try:
            expr = read(line)
        except KeyboardInterrupt:
            print("\n解析已被用户中断。")
            return
        except SyntaxError as error:
            print(f"语法错误: {error}")
            return

        if self.read_only:
            print(repr(expr))
            return

        try:
            value = evaluate_expr(expr, self.env)
            print(value)
        except KeyboardInterrupt:
            print("\n求值已被用户中断。")
        except RecursionError:
            print("运行错误: 递归深度超出限制。")
        except NameError as error:
            print(f"名称错误: {error}")
        except TypeError as error:
            print(f"类型错误: {error}")
        except Exception as error:
            print(f"运行错误: {error}")


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    unknown = [arg for arg in argv if arg != '--read']
    if unknown:
        print(f"无效的命令行参数: {' '.join(unknown)}")
        print("用法: python -m src.repl [--read]")
        return 2

    read_only = '--read' in argv
    try:
        import readline  # noqa: F401  (enables history and line editing)
    except ImportError:
        pass

    REPL(read_only=read_only).run()
    return 0


if __name__ == '__main__':
    sys.exit(main())
