"""Expression tree, runtime values, evaluation, and built-in functions."""

import math


class Value:
    """Base class for all runtime values."""


class Number(Value):
    """A numeric value."""

    def __init__(self, value):
        self.value = value

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"


class PrimitiveFunction(Value):
    """A built-in function implemented in Python.

    ``fn`` takes the list of argument Values and returns a Value.
    """

    def __init__(self, name, fn):
        self.name = name
        self.fn = fn

    def apply(self, args):
        return self.fn(args)

    def __str__(self):
        return f"<built-in function {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r})"


class LambdaFunction(Value):
    """A user-defined function with a closure environment."""

    def __init__(self, parameters, body, env):
        self.parameters = parameters
        self.body = body
        self.env = env

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} argument(s), "
                f"got {len(args)}"
            )
        frame = self.env.copy()
        frame.update(zip(self.parameters, args))
        return self.body.eval(frame)

    def __str__(self):
        return f"<lambda ({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


class Expr:
    """Base class for expression tree nodes."""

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
    """A name reference. Evaluates to None if the name is not in env."""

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
        fn = self.operator.eval(env)
        if fn is None:
            return None
        args = []
        for operand in self.operands:
            value = operand.eval(env)
            if value is None:
                return None
            args.append(value)
        if not isinstance(fn, (PrimitiveFunction, LambdaFunction)):
            raise TypeError(f"Invalid arguments: {fn} is not a function")
        return fn.apply(args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression that creates a closure."""

    def __init__(self, parameters, body):
        self.parameters = parameters
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _type_name(value):
    if isinstance(value, Number):
        return "number"
    if isinstance(value, Value):
        return type(value).__name__
    return type(value).__name__


def _numeric_primitive(name, func, min_args, max_args):
    """Build a PrimitiveFunction that checks numeric arguments and wraps the result."""

    def fn(args):
        if len(args) < min_args or (max_args is not None and len(args) > max_args):
            raise TypeError(
                f"Invalid arguments for '{name}': wrong number of arguments "
                f"({len(args)} given)"
            )
        numbers = []
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments for '{name}': {arg} is not a number "
                    f"(got {_type_name(arg)})"
                )
            numbers.append(arg.value)
        try:
            result = func(*numbers)
        except TypeError as e:
            raise TypeError(f"Invalid arguments for '{name}': {e}") from None
        if isinstance(result, complex):
            raise ValueError(f"'{name}' produced a non-real result")
        return Number(result)

    return PrimitiveFunction(name, fn)


def _sub(a, b=None):
    return -a if b is None else a - b


def _div(a, b):
    if b == 0:
        raise ZeroDivisionError("division by zero")
    return a / b


def _pow(a, b):
    return a ** b


_BUILTIN_SPECS = [
    ("add", lambda *xs: sum(xs), 0, None),
    ("mul", lambda *xs: math.prod(xs), 0, None),
    ("sub", _sub, 1, 2),
    ("div", _div, 2, 2),
    ("mod", lambda a, b: a % b, 2, 2),
    ("pow", _pow, 2, 2),
    ("max", lambda *xs: max(xs), 1, None),
    ("min", lambda *xs: min(xs), 1, None),
    ("abs", abs, 1, 1),
    ("floor", math.floor, 1, 1),
    ("ceil", math.ceil, 1, 1),
    ("round", round, 1, 2),
    ("int", int, 1, 1),
    ("float", float, 1, 1),
    ("sqrt", math.sqrt, 1, 1),
]

global_env = {
    _name: _numeric_primitive(_name, _func, _lo, _hi)
    for _name, _func, _lo, _hi in _BUILTIN_SPECS
}
