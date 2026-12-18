"""Interactive read-eval-print loop for PyCombinator."""
import sys

try:
    import readline  # noqa: F401  (enables line editing and history when available)
except ImportError:
    pass

from src.reader import read
from src.expr import Name, global_env

WELCOME = "欢迎使用 PyCombinator 解释器。输入表达式后回车执行，按 Ctrl-C 或 Ctrl-D 退出。"
READ_NOTICE = "（只读调试模式：仅解析表达式并显示其 Python repr 形式）"


class REPL:
    """Command-line interactive environment."""

    def __init__(self, mode="normal"):
        self.prompt = "> "
        self.mode = mode
        self.history = []
        self.env = global_env.copy()

    def evaluate(self, line):
        """Parse and (in normal mode) evaluate one line; return the output text."""
        expr = read(line)
        if self.mode == "read":
            return repr(expr)
        value = expr.eval(self.env)
        if value is None:
            if isinstance(expr, Name):
                raise NameError(f"name '{expr.string}' is not defined")
            raise NameError("expression has no value")
        return str(value)

    def execute(self, line):
        """Evaluate a line and convert any failure into a formatted message."""
        try:
            return self.evaluate(line)
        except SyntaxError as e:
            return f"语法错误: {e}"
        except NameError as e:
            return f"名称错误: {e}"
        except TypeError as e:
            return f"类型错误: {e}"
        except ZeroDivisionError as e:
            return f"数学错误: {e}"
        except RecursionError:
            return "运行时错误: 递归深度超出限制"
        except (ValueError, OverflowError) as e:
            return f"数值错误: {e}"
        except Exception as e:
            return f"运行时错误: {e}"

    def run(self):
        """Run the interactive loop until Ctrl-C or Ctrl-D."""
        print(WELCOME)
        if self.mode == "read":
            print(READ_NOTICE)
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                print("再见！")
                break
            if not line.strip():
                continue
            self.history.append(line)
            try:
                output = self.execute(line)
            except KeyboardInterrupt:
                print("\n已中断当前输入的解析或计算")
                continue
            print(output)


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    unknown = [arg for arg in args if arg != "--read"]
    if unknown:
        print(f"未知参数: {' '.join(unknown)}")
        print("用法: python -m src.repl [--read]")
        return 1
    mode = "read" if "--read" in args else "normal"
    REPL(mode).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
