"""Isolated diagnostic pytest process. Record production line locations only."""
from collections import defaultdict
from functools import lru_cache
import json
from pathlib import Path
import sys

import pytest


class Trace:
    def __init__(self):
        self.source = Path.cwd() / 'src'
        self.lines = {'setup':defaultdict(set),'call':defaultdict(set)}

    @lru_cache(maxsize=None)
    def location(self, code):
        path = Path(code.co_filename)
        if not path.is_absolute():
            return None
        path = path.resolve()
        if not path.is_relative_to(self.source):
            return None
        return path.relative_to(self.source).as_posix(), code.co_qualname

    def entered(self, frame, event, arg):
        key = self.location(frame.f_code)
        if event == 'call' and key:
            lines = self.lines[self.phase][key]
            def observe(frame, event, arg):
                if event == 'line':
                    lines.add(frame.f_lineno)
                return observe
            return observe

    def watch(self, phase):
        self.phase = phase
        prior = sys.gettrace()
        sys.settrace(self.entered)
        try:
            yield
        finally:
            sys.settrace(prior)

    @pytest.hookimpl(hookwrapper=True)
    def pytest_runtest_call(self, item):
        yield from self.watch('call')

    @pytest.hookimpl(hookwrapper=True)
    def pytest_runtest_setup(self, item):
        yield from self.watch('setup')


if __name__ == '__main__':
    output = Path(sys.argv[1])
    sys.path.insert(0, str(Path.cwd()))
    plugin = Trace()
    status = pytest.main(sys.argv[2:], plugins=[plugin])
    output.write_text(json.dumps({phase:[[path, name, sorted(lines)]
                                  for (path, name), lines in sorted(data.items())]
                                  for phase,data in plugin.lines.items()}))
    raise SystemExit(status)
