"""Expression tree, runtime values, evaluator and built-in functions.

Scoping: a procedure call evaluates the body in the environment of the
caller (dynamic scoping). The environment captured when a lambda was
created is layered on top of the caller's environment, so variables that
were visible at creation time (closures) are still available, while the
parameters are bound last.
"""

import builtins
import operator


class Value:
    """Base class of all runtime values."""


class Number(Value):
    """A numeric value."""

    def __init__(self, value):
        self.value = value

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"


def _describe(value) -> str:
    if isinstance(value, Number):
        return "number"
    if isinstance(value, (LambdaProcedure, PrimitiveProcedure)):
        return "function"
    return type(value).__name__


class PrimitiveProcedure(Value):
    """A built-in function implemented in Python."""

    def __init__(self, name, fn, min_args=1, max_args=None):
        self.name = name
        self.fn = fn
        self.min_args = min_args
        self.max_args = max_args

    def apply(self, args, caller_env=None):
        n = len(args)
        if n < self.min_args or (self.max_args is not None and n > self.max_args):
            if self.max_args is None:
                expected = f"at least {self.min_args}"
            elif self.min_args == self.max_args:
                expected = f"{self.min_args}"
            else:
                expected = f"{self.min_args} to {self.max_args}"
            raise TypeError(
                f"Invalid arguments: '{self.name}' expects {expected} "
                f"argument(s), got {n}")
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: '{self.name}' expects numbers, "
                    f"got {_describe(arg)}")
        result = self.fn(*[arg.value for arg in args])
        return Number(result)

    def __str__(self):
        return f"<built-in function {self.name}>"

    def __repr__(self):
        return f"PrimitiveProcedure({self.name!r})"


class LambdaProcedure(Value):
    """A user-defined anonymous function together with its captured environment."""

    def __init__(self, parameters, body, env):
        self.parameters = parameters
        self.body = body
        self.env = env

    def apply(self, args, caller_env):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} "
                f"argument(s), got {len(args)}")
        env = caller_env.copy()
        env.update(self.env)
        env.update(zip(self.parameters, args))
        return self.body.eval(env)

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaProcedure({self.parameters!r}, {self.body!r})"


def _apply_value(proc, args, env):
    if isinstance(proc, (PrimitiveProcedure, LambdaProcedure)):
        return proc.apply(args, env)
    raise TypeError(f"'{_describe(proc)}' object is not callable")


class Expr:
    """Base class of all expression nodes."""

    def eval(self, env):
        raise NotImplementedError


class Literal(Expr):
    """A numeric literal."""

    def __init__(self, value):
        self.value = value

    def eval(self, env):
        return Number(self.value)

    def __repr__(self):
        return f"Literal({self.value!r})"


class Name(Expr):
    """A variable or function name. Evaluates to None if the name is undefined."""

    def __init__(self, string):
        self.string = string

    def eval(self, env):
        return env.get(self.string)

    def __repr__(self):
        return f"Name({self.string!r})"


class CallExpr(Expr):
    """A call expression: operator applied to a list of operands."""

    def __init__(self, operator, operands):
        self.operator = operator
        self.operands = operands

    def eval(self, env):
        proc = self.operator.eval(env)
        if proc is None:
            return None
        args = []
        for operand in self.operands:
            value = operand.eval(env)
            if value is None:
                return None
            args.append(value)
        return _apply_value(proc, args, env)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression: fn [parameters]: body."""

    def __init__(self, parameters, body):
        self.parameters = parameters
        self.body = body

    def eval(self, env):
        return LambdaProcedure(self.parameters, self.body, env.copy())

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _max(*xs):
    return builtins.max(xs)


def _min(*xs):
    return builtins.min(xs)


_PRIMITIVES = [
    ('add', operator.add, 2, 2),
    ('sub', operator.sub, 2, 2),
    ('mul', operator.mul, 2, 2),
    ('truediv', operator.truediv, 2, 2),
    ('floordiv', operator.floordiv, 2, 2),
    ('mod', operator.mod, 2, 2),
    ('pow', operator.pow, 2, 2),
    ('abs', builtins.abs, 1, 1),
    ('max', _max, 1, None),
    ('min', _min, 1, None),
    ('int', builtins.int, 1, 1),
    ('float', builtins.float, 1, 1),
]

global_env = {
    _name: PrimitiveProcedure(_name, _fn, _lo, _hi)
    for _name, _fn, _lo, _hi in _PRIMITIVES
}
