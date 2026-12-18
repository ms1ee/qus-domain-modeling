"""Interactive read-eval-print loop for PyCombinator."""

import argparse
import re
import sys

from src.expr import global_env, undefined_names
from src.reader import read_strict, KEYWORDS

ASSIGN_PATTERN = re.compile(r'^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=(?!=)\s*(.*)$')
PARSING_STATUS = '正在解析...'


class REPL:
    """Interactive environment. Constructing it does not start the loop."""

    def __init__(self):
        self.prompt = 'PyCombinator> '
        self.read_only = False
        self.env = global_env.copy()
        self._source = ''

    def start(self):
        """Run the interactive loop until EOF or Ctrl-C at the prompt."""
        interactive = sys.stdin.isatty()
        if interactive:
            print('PyCombinator 解释器')
            print('示例: +(1, 2)   (lambda x: *(x, x))(4)   x = lambda a: +(a, 1)')
            print('按 Ctrl-D 或 Ctrl-C 退出。')
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                if interactive:
                    print()
                break
            if not line.strip():
                continue
            if line.strip() in ('exit', 'quit'):
                break
            try:
                self.process_line(line)
            except KeyboardInterrupt:
                print('\n已中断，本次输入已取消')

    def process_line(self, line):
        """Handle one line of input, printing the result or an error message."""
        try:
            if self.read_only:
                expr = self._parse(line)
                print(repr(expr))
            else:
                self._execute(line)
        except Exception as exc:
            self._report(exc)

    def _parse(self, text):
        self._source = text
        show_status = sys.stderr.isatty()
        if show_status:
            sys.stderr.write(PARSING_STATUS)
            sys.stderr.flush()
        try:
            return read_strict(text)
        finally:
            if show_status:
                sys.stderr.write('\r' + ' ' * len(PARSING_STATUS) + '\r')
                sys.stderr.flush()

    def _execute(self, line):
        match = ASSIGN_PATTERN.match(line)
        if match:
            name, text = match.group(1), match.group(2)
            if name in KEYWORDS:
                raise SyntaxError("不能为关键字 '%s' 赋值" % name)
            expr = self._parse(text)
            check_env = dict(self.env)
            check_env[name] = None
            self._check_undefined(expr, check_env)
            value = self._evaluate(expr)
            self.env[name] = value
            print(value)
        else:
            expr = self._parse(line)
            self._check_undefined(expr, self.env)
            value = self._evaluate(expr)
            print(value)

    def _check_undefined(self, expr, env):
        names = undefined_names(expr, env)
        if names:
            raise NameError('未定义的名称: %s' % names[0])

    def _evaluate(self, expr):
        value = expr.eval(self.env)
        if value is None:
            raise NameError('表达式求值失败：存在未定义的名称')
        return value

    def _report(self, exc):
        if isinstance(exc, SyntaxError):
            print('语法错误: %s' % exc)
            position = getattr(exc, 'position', None)
            if position is not None and self._source:
                print(self._source)
                print(' ' * position + '^')
        elif isinstance(exc, NameError):
            print('名称错误: %s' % exc)
        elif isinstance(exc, TypeError):
            print('类型错误: %s' % exc)
        elif isinstance(exc, ZeroDivisionError):
            print('数学错误: 除数不能为零')
        elif isinstance(exc, RecursionError):
            print('递归深度超出限制')
        else:
            print('运行时错误: %s' % exc)


def _setup_readline():
    try:
        import readline  # noqa: F401  (enables line editing and history)
        readline.set_history_length(1000)
    except ImportError:
        pass


def main(argv=None):
    parser = argparse.ArgumentParser(description='PyCombinator 解释器')
    parser.add_argument('--read', action='store_true',
                        help='只读调试模式：输入表达式后显示其 Python repr 表示')
    args = parser.parse_args(argv)
    _setup_readline()
    repl = REPL()
    repl.read_only = args.read
    if args.read:
        repl.prompt = 'PyCombinator[read]> '
    repl.start()


if __name__ == '__main__':
    main()
