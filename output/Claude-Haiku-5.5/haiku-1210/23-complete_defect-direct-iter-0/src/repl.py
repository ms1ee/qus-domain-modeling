"""Interactive read-eval-print loop for PyCombinator."""

import sys

try:
    import readline  # noqa: F401  (enables history and line editing when available)
except ImportError:
    pass

from src.reader import read
from src.expr import global_env, Name, CallExpr, LambdaExpr


def _find_undefined(expr, env, bound):
    """Return the first name referenced by expr that is neither defined nor bound."""
    if isinstance(expr, Name):
        if expr.string in env or expr.string in bound:
            return None
        return expr.string
    if isinstance(expr, CallExpr):
        found = _find_undefined(expr.operator, env, bound)
        if found is not None:
            return found
        for operand in expr.operands:
            found = _find_undefined(operand, env, bound)
            if found is not None:
                return found
        return None
    if isinstance(expr, LambdaExpr):
        return _find_undefined(expr.body, env, bound | frozenset(expr.parameters))
    return None


class REPL:
    """The interactive environment. Constructing it does not start the loop."""

    def __init__(self):
        self.prompt = "PyCombinator> "
        self.read_only = False
        self.env = global_env.copy()

    def handle_line(self, line):
        """Parse and (unless in read-only mode) evaluate one line, printing the result."""
        print("正在解析...")
        expr = read(line)
        if self.read_only:
            print(repr(expr))
            return
        print("正在计算...")
        value = expr.eval(self.env)
        if value is None:
            name = _find_undefined(expr, self.env, frozenset())
            if name is not None:
                print(f"错误: 未定义的名称 '{name}'")
            else:
                print("错误: 计算失败")
            return
        print(value)

    def start(self):
        """Run the read-eval-print loop until Ctrl-D or Ctrl-C at the prompt."""
        if self.read_only:
            print("PyCombinator 只读调试模式：仅解析并显示表达式的 repr 表示。")
        else:
            print("欢迎使用 PyCombinator 解释器！输入表达式后回车执行，Ctrl-D 或 Ctrl-C 退出。")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                print("再见！")
                break
            line = line.strip()
            if not line:
                continue
            try:
                self.handle_line(line)
            except KeyboardInterrupt:
                print("\n已中断当前操作。")
            except SyntaxError as e:
                print(f"语法错误: {e}")
            except TypeError as e:
                print(f"类型错误: {e}")
            except ZeroDivisionError:
                print("错误: 除数不能为零")
            except RecursionError:
                print("错误: 递归深度超出限制")
            except Exception as e:
                print(f"运行时错误: {e}")


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    sys.setrecursionlimit(max(sys.getrecursionlimit(), 5000))
    repl = REPL()
    if "--read" in argv:
        repl.read_only = True
    repl.start()


if __name__ == "__main__":
    main()
