"""Interactive read-eval-print loop for PyCombinator.

Run with:  python -m src.repl          (normal mode)
           python -m src.repl --read   (read-only mode: show Python repr of parsed expressions)
"""

import re
import sys

from src.expr import CallExpr, LambdaExpr, Name, global_env
from src.reader import parse_source

try:
    import readline  # noqa: F401  (enables history and line editing when available)
    _READLINE_AVAILABLE = True
except ImportError:
    _READLINE_AVAILABLE = False


WELCOME = "PyCombinator 解释器。输入 :help 查看帮助，按 Ctrl-D 或 Ctrl-C 退出。"

HELP = """可用命令:
  :help    显示帮助信息
  :debug   切换调试模式（显示表达式的 Python repr）
  :env     列出用户定义的名称
  :quit    退出程序

语法示例:
  add(1, 2)
  lambda x, y: add(x, y)
  (lambda x: mul(x, x))(5)
  f = lambda n: n
  max(3, min(7.5, 4))
"""

_DEFINITION_RE = re.compile(r'^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=(?!=)(.*)$', re.DOTALL)


def split_definition(text):
    """Split 'name = expression' into (name, expression); returns (None, text) otherwise."""
    match = _DEFINITION_RE.match(text)
    if match:
        return match.group(1), match.group(2)
    return None, text


def _undefined_names(expr, env, bound=frozenset()):
    """Return the names referenced by expr that are neither bound nor in env."""
    if isinstance(expr, Name):
        if expr.string in bound or expr.string in env:
            return []
        return [expr.string]
    if isinstance(expr, CallExpr):
        result = _undefined_names(expr.operator, env, bound)
        for operand in expr.operands:
            result += _undefined_names(operand, env, bound)
        return result
    if isinstance(expr, LambdaExpr):
        return _undefined_names(expr.body, env, bound | frozenset(expr.parameters))
    return []


class REPL:
    """The interactive PyCombinator environment."""

    def __init__(self, mode='normal'):
        self.prompt = 'PyCombinator> '
        self.continuation_prompt = '...        '
        self.mode = mode
        self.historyEnabled = _READLINE_AVAILABLE
        self.running = False
        self.debug = False
        self.parsingStatus = 'idle'
        self.env = global_env.copy()

    # ----- input -----------------------------------------------------------

    def _is_incomplete(self, text):
        _, source = split_definition(text)
        try:
            parse_source(source)
        except SyntaxError as exc:
            return str(exc) == 'Incomplete expression'
        except Exception:
            return False
        return False

    def _read_source(self):
        """Read one complete input (possibly several lines). Returns None for blank input."""
        lines = []
        prompt = self.prompt
        while True:
            line = input(prompt)
            if not lines:
                stripped = line.strip()
                if not stripped:
                    return None
                if stripped.startswith(':'):
                    return stripped
            lines.append(line)
            text = '\n'.join(lines)
            if not self._is_incomplete(text):
                return text
            prompt = self.continuation_prompt

    # ----- commands --------------------------------------------------------

    def _handle_command(self, command):
        parts = command.split()
        name = parts[0]
        if name in (':quit', ':exit'):
            self.running = False
        elif name == ':debug':
            self.debug = not self.debug
            print(f"调试模式: {'开启' if self.debug else '关闭'}")
        elif name == ':env':
            names = [k for k in self.env if k not in global_env]
            if names:
                for key in names:
                    print(f"{key} = {self.env[key]}")
            else:
                print("（没有用户定义的名称）")
        elif name == ':help':
            print(HELP)
        else:
            print(f"错误: 未知命令 '{name}'，输入 :help 查看帮助")

    # ----- evaluation ------------------------------------------------------

    def evaluate(self, text):
        """Parse, check, and evaluate one input, printing the outcome."""
        name, source = split_definition(text)
        self.parsingStatus = 'parsing'
        try:
            expr = parse_source(source)
        except KeyboardInterrupt:
            self.parsingStatus = 'interrupted'
            print("\n已中断解析")
            return
        except SyntaxError as exc:
            self.parsingStatus = 'error'
            print(f"语法错误: {exc}")
            return
        self.parsingStatus = 'done'

        if self.mode == 'read' or self.debug:
            print(repr(expr))
        if self.mode == 'read':
            return

        bound = frozenset([name]) if name else frozenset()
        undefined = _undefined_names(expr, self.env, bound)
        if undefined:
            print(f"错误: 未定义的名称 '{undefined[0]}'")
            return

        try:
            value = expr.eval(self.env)
        except KeyboardInterrupt:
            print("\n已中断计算")
            return
        except RecursionError:
            print("运行错误: 递归深度超出限制")
            return
        except Exception as exc:
            print(f"运行错误 ({type(exc).__name__}): {exc}")
            return

        if value is None:
            print("错误: 表达式求值失败，存在未定义的名称")
            return

        if name:
            self.env[name] = value
            print(f"{name} = {value}")
        else:
            print(value)

    # ----- main loop -------------------------------------------------------

    def run(self):
        """Start the interactive loop until exit."""
        self.running = True
        print(WELCOME)
        try:
            while self.running:
                try:
                    source = self._read_source()
                except (EOFError, KeyboardInterrupt):
                    print()
                    break
                if source is None:
                    continue
                if source.startswith(':') and '\n' not in source:
                    self._handle_command(source)
                else:
                    self.evaluate(source)
        finally:
            self.running = False
            print("再见!")


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    mode = 'read' if '--read' in args else 'normal'
    sys.setrecursionlimit(10000)
    repl = REPL(mode=mode)
    repl.run()
    return 0


if __name__ == '__main__':
    sys.exit(main())
