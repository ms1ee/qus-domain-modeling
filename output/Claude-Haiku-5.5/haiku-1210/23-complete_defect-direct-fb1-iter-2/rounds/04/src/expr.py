"""Expression tree (AST) nodes, runtime values and the global environment."""

import operator
from functools import reduce


# ---------------------------------------------------------------------------
# Runtime values
# ---------------------------------------------------------------------------

class Value:
    """Base class of all runtime values."""

    def apply(self, args):
        raise TypeError(f"Invalid arguments: '{self}' is not a function")


class Number(Value):
    """A numeric value."""

    def __init__(self, value):
        self.value = value

    def __eq__(self, other):
        return isinstance(other, Number) and self.value == other.value

    def __hash__(self):
        return hash(("Number", self.value))

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"


class PrimitiveProcedure(Value):
    """A built-in function implemented in Python.

    fn takes the list of argument Values and returns a Value.
    """

    def __init__(self, name, fn):
        self.name = name
        self.fn = fn

    def apply(self, args):
        return self.fn(args)

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveProcedure({self.name!r})"


class LambdaProcedure(Value):
    """A user-defined function (closure) created by a lambda expression."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} "
                f"argument(s), got {len(args)}"
            )
        frame = self.env.copy()
        frame.update(zip(self.parameters, args))
        return self.body.eval(frame)

    def __str__(self):
        return f"<lambda ({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaProcedure({self.parameters!r}, {self.body!r})"


def _type_name(value):
    if isinstance(value, Number):
        return "number"
    if isinstance(value, LambdaProcedure):
        return "lambda function"
    if isinstance(value, PrimitiveProcedure):
        return "primitive function"
    return type(value).__name__


def _check_numbers(name, args, min_args, max_args):
    """Validate argument count and types, returning the raw Python numbers."""
    count = len(args)
    if count < min_args or (max_args is not None and count > max_args):
        if max_args is None:
            expected = f"at least {min_args}"
        elif min_args == max_args:
            expected = f"exactly {min_args}"
        else:
            expected = f"{min_args} to {max_args}"
        raise TypeError(
            f"Invalid arguments: {name} expects {expected} argument(s), got {count}"
        )
    values = []
    for arg in args:
        if not isinstance(arg, Number):
            raise TypeError(
                f"Invalid arguments: {name} expects number arguments, "
                f"got {_type_name(arg)}"
            )
        values.append(arg.value)
    return values


def _make_primitive(name, func, min_args, max_args=None):
    def apply(args):
        values = _check_numbers(name, args, min_args, max_args)
        return Number(func(values))

    return PrimitiveProcedure(name, apply)


# ---------------------------------------------------------------------------
# Expression nodes
# ---------------------------------------------------------------------------

class Expr:
    """Base class of all expression nodes."""

    def eval(self, env):
        """Evaluate the expression in env.

        Returns a Value, or None if a name used in the expression is undefined.
        """
        raise NotImplementedError

    def __eq__(self, other):
        return type(self) is type(other) and vars(self) == vars(other)

    __hash__ = None


class Literal(Expr):
    """A numeric literal."""

    def __init__(self, value):
        self.value = value

    def eval(self, env):
        return Number(self.value)

    def __repr__(self):
        return f"Literal({self.value!r})"


class Name(Expr):
    """A variable or function name."""

    def __init__(self, string):
        self.string = string

    def eval(self, env):
        if self.string in env:
            return env[self.string]
        return None

    def __repr__(self):
        return f"Name({self.string!r})"


class CallExpr(Expr):
    """A function call expression."""

    def __init__(self, operator, operands):
        self.operator = operator
        self.operands = list(operands)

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
        return fn.apply(args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression that creates a closure."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaProcedure(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


# ---------------------------------------------------------------------------
# Built-in environment
# ---------------------------------------------------------------------------

global_env = {
    "add": _make_primitive("add", lambda v: sum(v), 0, None),
    "sub": _make_primitive(
        "sub",
        lambda v: -v[0] if len(v) == 1 else reduce(operator.sub, v),
        1,
        None,
    ),
    "mul": _make_primitive("mul", lambda v: reduce(operator.mul, v, 1), 0, None),
    "truediv": _make_primitive(
        "truediv", lambda v: operator.truediv(v[0], v[1]), 2, 2
    ),
    "abs": _make_primitive("abs", lambda v: abs(v[0]), 1, 1),
    "max": _make_primitive("max", lambda v: max(v), 1, None),
    "min": _make_primitive("min", lambda v: min(v), 1, None),
}
