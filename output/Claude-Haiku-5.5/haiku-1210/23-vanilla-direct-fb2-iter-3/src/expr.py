"""Expression tree nodes, runtime values, and built-in functions."""

import math
import operator

from typing import Optional


# ---------------------------------------------------------------------------
# Values
# ---------------------------------------------------------------------------

class Value:
    """Base class for runtime values."""


class Number(Value):
    """A numeric value."""

    def __init__(self, value) -> None:
        self.value = value

    def __str__(self) -> str:
        return str(self.value)

    def __repr__(self) -> str:
        return f"Number({self.value!r})"


class Procedure(Value):
    """Base class for callable values."""

    def apply(self, args: list) -> Value:
        raise NotImplementedError


class PrimitiveProcedure(Procedure):
    """A built-in function implemented in Python.

    fn receives the list of argument Values and returns a Value.
    """

    def __init__(self, name: str, fn) -> None:
        self.name = name
        self.fn = fn

    def apply(self, args: list) -> Value:
        return self.fn(args)

    def __str__(self) -> str:
        return f"<primitive {self.name}>"

    def __repr__(self) -> str:
        return f"PrimitiveProcedure({self.name!r})"


class LambdaProcedure(Procedure):
    """A user-defined function closing over the environment it was created in."""

    def __init__(self, parameters: list, body: "Expr", env: dict) -> None:
        self.parameters = parameters
        self.body = body
        self.env = env

    def apply(self, args: list) -> Value:
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} argument(s), "
                f"got {len(args)}"
            )
        new_env = self.env.copy()
        new_env.update(zip(self.parameters, args))
        return _checked(self.body, new_env)

    def __str__(self) -> str:
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self) -> str:
        return f"LambdaProcedure({self.parameters!r}, {self.body!r})"


# ---------------------------------------------------------------------------
# Expressions
# ---------------------------------------------------------------------------

def _checked(expr: "Expr", env: dict) -> Value:
    """Evaluate expr, raising NameError if it yields no value."""
    value = expr.eval(env)
    if value is None:
        if isinstance(expr, Name):
            raise NameError(f"name '{expr.string}' is not defined")
        raise NameError("expression has no value")
    return value


class Expr:
    """Base class for expression nodes."""

    def eval(self, env: dict) -> Optional[Value]:
        raise NotImplementedError


class Literal(Expr):
    """A numeric literal."""

    def __init__(self, value) -> None:
        self.value = value

    def eval(self, env: dict) -> Optional[Value]:
        return Number(self.value)

    def __repr__(self) -> str:
        return f"Literal({self.value!r})"


class Name(Expr):
    """A variable reference."""

    def __init__(self, string: str) -> None:
        self.string = string

    def eval(self, env: dict) -> Optional[Value]:
        return env.get(self.string)

    def __repr__(self) -> str:
        return f"Name({self.string!r})"


class CallExpr(Expr):
    """A function call."""

    def __init__(self, operator: Expr, operands: list) -> None:
        self.operator = operator
        self.operands = operands

    def eval(self, env: dict) -> Optional[Value]:
        fn = _checked(self.operator, env)
        args = [_checked(o, env) for o in self.operands]
        if not isinstance(fn, Procedure):
            raise TypeError(f"Invalid arguments: {fn!r} is not callable")
        return fn.apply(args)

    def __repr__(self) -> str:
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression that produces a closure."""

    def __init__(self, parameters: list, body: Expr) -> None:
        self.parameters = parameters
        self.body = body

    def eval(self, env: dict) -> Optional[Value]:
        return LambdaProcedure(list(self.parameters), self.body, env.copy())

    def __repr__(self) -> str:
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


# ---------------------------------------------------------------------------
# Built-in functions
# ---------------------------------------------------------------------------

def _numbers(name: str, args: list, min_count: int, max_count=None) -> list:
    """Validate argument count and types, returning the raw Python numbers."""
    n = len(args)
    if n < min_count or (max_count is not None and n > max_count):
        if max_count is None:
            expect = f"at least {min_count}"
        elif min_count == max_count:
            expect = f"{min_count}"
        else:
            expect = f"{min_count} to {max_count}"
        raise TypeError(
            f"Invalid arguments for '{name}': expected {expect} argument(s), got {n}"
        )
    for a in args:
        if not isinstance(a, Number):
            raise TypeError(
                f"Invalid arguments for '{name}': {a!r} is not a number"
            )
    return [a.value for a in args]


def _binary(name: str, op):
    def fn(args: list) -> Value:
        a, b = _numbers(name, args, 2, 2)
        return Number(op(a, b))
    return PrimitiveProcedure(name, fn)


def _unary(name: str, op):
    def fn(args: list) -> Value:
        (a,) = _numbers(name, args, 1, 1)
        return Number(op(a))
    return PrimitiveProcedure(name, fn)


def _variadic(name: str, min_count: int, op):
    def fn(args: list) -> Value:
        vals = _numbers(name, args, min_count, None)
        return Number(op(vals))
    return PrimitiveProcedure(name, fn)


global_env = {
    "add": _variadic("add", 0, lambda vals: sum(vals)),
    "sub": _binary("sub", operator.sub),
    "mul": _variadic("mul", 0, lambda vals: math.prod(vals)),
    "truediv": _binary("truediv", operator.truediv),
    "floordiv": _binary("floordiv", operator.floordiv),
    "mod": _binary("mod", operator.mod),
    "pow": _binary("pow", operator.pow),
    "abs": _unary("abs", abs),
    "max": _variadic("max", 1, lambda vals: max(vals)),
    "min": _variadic("min", 1, lambda vals: min(vals)),
    "int": _unary("int", int),
    "float": _unary("float", float),
}
