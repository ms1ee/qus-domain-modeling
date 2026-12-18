"""Abstract syntax tree nodes, runtime values and the evaluator."""

import math
import operator
from functools import reduce


class _StructuralEq:
    """Mixin providing structural equality based on instance attributes."""

    def __eq__(self, other):
        if type(self) is not type(other):
            return NotImplemented
        return vars(self) == vars(other)

    def __hash__(self):
        return hash(repr(self))


class Value:
    """Base class of all runtime values."""


class Number(_StructuralEq, Value):
    """A numeric value."""

    def __init__(self, value):
        self.value = value

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"


class LambdaFunction(Value):
    """A user-defined function together with its captured environment."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def __str__(self):
        return f"<lambda ({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


class PrimitiveFunction(Value):
    """A built-in function implemented in Python.

    fn receives a list of Value arguments and returns a Value.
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


class Expr:
    """Base class of all expression nodes."""

    def eval(self, env):
        raise NotImplementedError


class Literal(_StructuralEq, Expr):
    """A numeric literal."""

    def __init__(self, value):
        self.value = value

    def eval(self, env):
        return Number(self.value)

    def __repr__(self):
        return f"Literal({self.value!r})"


class Name(_StructuralEq, Expr):
    """A variable or function name. Evaluates to None if undefined."""

    def __init__(self, string):
        self.string = string

    def eval(self, env):
        return env.get(self.string)

    def __repr__(self):
        return f"Name({self.string!r})"


class CallExpr(_StructuralEq, Expr):
    """A function call expression."""

    def __init__(self, operator, operands):
        self.operator = operator
        self.operands = list(operands)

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
        return apply_function(func, args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(_StructuralEq, Expr):
    """A lambda expression; evaluates to a closure over a copy of env."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        # Capture a snapshot of the current environment so that the closure
        # is isolated from later changes to the calling environment.
        return LambdaFunction(self.parameters, self.body, env.copy())

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def apply_function(func, args):
    """Apply a runtime function value to a list of argument values."""
    if isinstance(func, PrimitiveFunction):
        return func.apply(args)
    if isinstance(func, LambdaFunction):
        if len(args) != len(func.parameters):
            raise TypeError(
                f"Invalid arguments: {func} expects {len(func.parameters)} "
                f"argument(s) but got {len(args)}")
        new_env = func.env.copy()
        new_env.update(zip(func.parameters, args))
        return func.body.eval(new_env)
    raise TypeError(f"Invalid arguments: {func} is not callable")


def _check_numbers(name, args, min_args, max_args=None):
    """Validate argument count and types; return the raw Python numbers."""
    count = len(args)
    if count < min_args or (max_args is not None and count > max_args):
        if max_args is None:
            expected = f"at least {min_args}"
        elif min_args == max_args:
            expected = str(min_args)
        else:
            expected = f"{min_args} to {max_args}"
        raise TypeError(
            f"Invalid arguments: {name} expects {expected} argument(s), got {count}")
    values = []
    for index, arg in enumerate(args, start=1):
        if not isinstance(arg, Number):
            raise TypeError(
                f"Invalid arguments: {name} expects numeric arguments, "
                f"got {type(arg).__name__} at position {index}")
        values.append(arg.value)
    return values


def _add(args):
    return Number(sum(_check_numbers("add", args, 0)))


def _mul(args):
    return Number(reduce(operator.mul, _check_numbers("mul", args, 0), 1))


def _sub(args):
    values = _check_numbers("sub", args, 1)
    if len(values) == 1:
        return Number(-values[0])
    result = values[0]
    for value in values[1:]:
        result -= value
    return Number(result)


def _div(args):
    values = _check_numbers("div", args, 1)
    if len(values) == 1:
        if values[0] == 0:
            raise ZeroDivisionError("division by zero")
        return Number(1 / values[0])
    result = values[0]
    for value in values[1:]:
        if value == 0:
            raise ZeroDivisionError("division by zero")
        result /= value
    return Number(result)


def _mod(args):
    a, b = _check_numbers("mod", args, 2, 2)
    if b == 0:
        raise ZeroDivisionError("modulo by zero")
    return Number(a % b)


def _pow(args):
    a, b = _check_numbers("pow", args, 2, 2)
    return Number(a ** b)


def _max(args):
    return Number(max(_check_numbers("max", args, 1)))


def _min(args):
    return Number(min(_check_numbers("min", args, 1)))


def _abs(args):
    (a,) = _check_numbers("abs", args, 1, 1)
    return Number(abs(a))


def _neg(args):
    (a,) = _check_numbers("neg", args, 1, 1)
    return Number(-a)


def _sqrt(args):
    (a,) = _check_numbers("sqrt", args, 1, 1)
    if a < 0:
        raise ValueError("sqrt of a negative number")
    return Number(math.sqrt(a))


def _floor(args):
    (a,) = _check_numbers("floor", args, 1, 1)
    return Number(math.floor(a))


def _ceil(args):
    (a,) = _check_numbers("ceil", args, 1, 1)
    return Number(math.ceil(a))


def _to_int(args):
    (a,) = _check_numbers("int", args, 1, 1)
    return Number(int(a))


def _to_float(args):
    (a,) = _check_numbers("float", args, 1, 1)
    return Number(float(a))


_BUILTINS = {
    "add": _add,
    "mul": _mul,
    "sub": _sub,
    "div": _div,
    "mod": _mod,
    "pow": _pow,
    "max": _max,
    "min": _min,
    "abs": _abs,
    "neg": _neg,
    "sqrt": _sqrt,
    "floor": _floor,
    "ceil": _ceil,
    "int": _to_int,
    "float": _to_float,
}

global_env = {name: PrimitiveFunction(name, fn) for name, fn in _BUILTINS.items()}
global_env["pi"] = Number(math.pi)
