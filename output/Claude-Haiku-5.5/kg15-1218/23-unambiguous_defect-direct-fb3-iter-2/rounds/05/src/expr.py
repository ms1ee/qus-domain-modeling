"""Expression classes, runtime values, and built-in functions."""

import math


def type_name(value):
    """Return a human-readable type name for a runtime value."""
    if isinstance(value, Number):
        return "number"
    if isinstance(value, PrimitiveProcedure):
        return "built-in function"
    if isinstance(value, LambdaProcedure):
        return "lambda function"
    return type(value).__name__


def _describe(expr):
    if isinstance(expr, Name):
        return expr.string
    return repr(expr)


class Value:
    """Base class for runtime values."""


class Number(Value):
    """A numeric value."""

    def __init__(self, value):
        self.value = value

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"

    def __eq__(self, other):
        if isinstance(other, Number):
            return self.value == other.value
        return NotImplemented

    def __hash__(self):
        return hash(self.value)


class PrimitiveProcedure(Value):
    """A built-in function implemented in Python."""

    def __init__(self, name, fn, min_args, max_args=None):
        self.name = name
        self.fn = fn
        self.min_args = min_args
        self.max_args = max_args

    def apply(self, args):
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: '{self.name}' expects numeric "
                    f"arguments, got {type_name(arg)}"
                )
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
                f"argument(s), got {n}"
            )
        try:
            result = self.fn(*[arg.value for arg in args])
        except TypeError as e:
            raise TypeError(f"Invalid arguments: '{self.name}' ({e})") from e
        return Number(result)

    def __str__(self):
        return f"<built-in function {self.name}>"


class LambdaProcedure(Value):
    """A user-defined function closing over its defining environment."""

    def __init__(self, parameters, body, env):
        self.parameters = parameters
        self.body = body
        self.env = env

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: lambda expects {len(self.parameters)} "
                f"argument(s), got {len(args)}"
            )
        new_env = self.env.copy()
        new_env.update(zip(self.parameters, args))
        result = self.body.eval(new_env)
        if result is None:
            raise NameError(f"undefined name '{_describe(self.body)}'")
        return result

    def __str__(self):
        return f"<lambda ({', '.join(self.parameters)})>"


def apply_procedure(func, args):
    """Apply a runtime function value to a list of argument values."""
    if isinstance(func, (PrimitiveProcedure, LambdaProcedure)):
        return func.apply(args)
    raise TypeError(f"Invalid arguments: {type_name(func)} is not callable")


class Expr:
    """Base class for abstract syntax tree nodes."""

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
    """A name reference. Evaluates to None if the name is not bound."""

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
            raise NameError(f"undefined name '{_describe(self.operator)}'")
        args = []
        for operand in self.operands:
            value = operand.eval(env)
            if value is None:
                raise NameError(f"undefined name '{_describe(operand)}'")
            args.append(value)
        return apply_procedure(func, args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression creating a closure."""

    def __init__(self, parameters, body):
        self.parameters = parameters
        self.body = body

    def eval(self, env):
        return LambdaProcedure(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _sub(*xs):
    if len(xs) == 1:
        return -xs[0]
    result = xs[0]
    for x in xs[1:]:
        result -= x
    return result


def _add(*xs):
    return sum(xs)


def _mul(*xs):
    return math.prod(xs)


def _div(a, b):
    if isinstance(a, int) and isinstance(b, int) and b != 0 and a % b == 0:
        return a // b
    return a / b


def _floordiv(a, b):
    return a // b


def _mod(a, b):
    return a % b


def _pow(a, b):
    return a ** b


def _max(*xs):
    return max(xs)


def _min(*xs):
    return min(xs)


def _round(x, digits=None):
    if digits is None:
        return round(x)
    return round(x, int(digits))


_BUILTINS = [
    ("add", _add, 0, None),
    ("sub", _sub, 1, None),
    ("mul", _mul, 0, None),
    ("div", _div, 2, 2),
    ("floordiv", _floordiv, 2, 2),
    ("mod", _mod, 2, 2),
    ("pow", _pow, 2, 2),
    ("max", _max, 1, None),
    ("min", _min, 1, None),
    ("abs", abs, 1, 1),
    ("round", _round, 1, 2),
    ("floor", math.floor, 1, 1),
    ("ceil", math.ceil, 1, 1),
    ("sqrt", math.sqrt, 1, 1),
    ("int", int, 1, 1),
    ("float", float, 1, 1),
]

global_env = {
    name: PrimitiveProcedure(name, fn, lo, hi)
    for name, fn, lo, hi in _BUILTINS
}
global_env["pi"] = Number(math.pi)
