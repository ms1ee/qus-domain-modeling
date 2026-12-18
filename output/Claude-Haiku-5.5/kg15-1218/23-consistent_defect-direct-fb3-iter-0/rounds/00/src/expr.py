"""Expression tree, values, and evaluation for PyCombinator."""

import operator
from functools import reduce


class Value:
    """Base class of all runtime values."""

    def apply(self, args, env):
        raise TypeError(f"Invalid arguments: {self} is not a function")


class Number(Value):
    """A numeric value."""

    def __init__(self, value):
        self.value = value

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"


class PrimitiveProcedure(Value):
    """A built-in function implemented in Python."""

    def __init__(self, name, fn):
        self.name = name
        self.fn = fn

    def apply(self, args, env):
        return self.fn(args)

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveProcedure({self.name!r})"


class LambdaProcedure(Value):
    """A user-defined anonymous function (closure)."""

    def __init__(self, parameters, body, env):
        self.parameters = parameters
        self.body = body
        self.env = env

    def apply(self, args, env):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} "
                f"argument(s) but got {len(args)}"
            )
        # Dynamic scoping: the body runs in the caller's environment.
        # Names not visible from the caller fall back to the captured
        # (closure) environment.
        new_env = dict(env)
        for name, val in self.env.items():
            if name not in new_env:
                new_env[name] = val
        new_env.update(zip(self.parameters, args))
        return self.body.eval(new_env)

    def __str__(self):
        return f"<lambda ({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaProcedure({self.parameters!r}, {self.body!r})"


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
    """A variable or built-in function name."""

    def __init__(self, string):
        self.string = string

    def eval(self, env):
        return env.get(self.string)

    def __repr__(self):
        return f"Name({self.string!r})"


class CallExpr(Expr):
    """A function call expression."""

    def __init__(self, operator, operands):
        self.operator = operator
        self.operands = operands

    def eval(self, env):
        func = self.operator.eval(env)
        if func is None:
            return None
        args = []
        for operand in self.operands:
            value = operand.eval(env)
            if value is None:
                return None
            args.append(value)
        return func.apply(args, env)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression: lambda p1, p2: body."""

    def __init__(self, parameters, body):
        self.parameters = parameters
        self.body = body

    def eval(self, env):
        return LambdaProcedure(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _check_args(name, args, low, high):
    """Validate argument count and types for a primitive procedure."""
    count = len(args)
    if count < low or (high is not None and count > high):
        if high is None:
            expected = f"at least {low}"
        elif low == high:
            expected = str(low)
        else:
            expected = f"{low} to {high}"
        raise TypeError(
            f"Invalid arguments: {name} expects {expected} argument(s), got {count}"
        )
    for arg in args:
        if not isinstance(arg, Number):
            raise TypeError(
                f"Invalid arguments: {name} requires numeric arguments, got {arg}"
            )


def _make_fn(name, func, low, high):
    """Wrap a plain Python function over numbers as a primitive implementation."""

    def fn(args):
        _check_args(name, args, low, high)
        return Number(func([arg.value for arg in args]))

    return fn


def _binary_reduce(op):
    return lambda vals: reduce(op, vals)


_BUILTINS = [
    ("add", _binary_reduce(operator.add), 2, None),
    ("sub", _binary_reduce(operator.sub), 2, 2),
    ("mul", _binary_reduce(operator.mul), 2, None),
    ("truediv", _binary_reduce(operator.truediv), 2, 2),
    ("floordiv", _binary_reduce(operator.floordiv), 2, 2),
    ("mod", _binary_reduce(operator.mod), 2, 2),
    ("pow", _binary_reduce(operator.pow), 2, 2),
    ("abs", lambda vals: abs(vals[0]), 1, 1),
    ("max", lambda vals: max(vals), 1, None),
    ("min", lambda vals: min(vals), 1, None),
    ("int", lambda vals: int(vals[0]), 1, 1),
    ("float", lambda vals: float(vals[0]), 1, 1),
]

global_env = {
    _name: PrimitiveProcedure(_name, _make_fn(_name, _func, _low, _high))
    for _name, _func, _low, _high in _BUILTINS
}
