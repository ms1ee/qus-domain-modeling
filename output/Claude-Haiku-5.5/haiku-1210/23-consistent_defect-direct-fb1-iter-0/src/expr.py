"""Expression tree, values, evaluation and built-in functions."""

import operator
from functools import reduce

_last_error = None


def reset_error():
    """Clear the most recent evaluation failure reason."""
    global _last_error
    _last_error = None


def get_last_error():
    """Return the reason for the most recent evaluation failure, or None."""
    return _last_error


def _report_error(reason):
    global _last_error
    _last_error = reason


class Expr:
    """Base class for expression tree nodes."""

    def eval(self, env):
        raise NotImplementedError


class Number:
    """A numeric value."""

    def __init__(self, value):
        self.value = value

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"

    def __eq__(self, other):
        return isinstance(other, Number) and self.value == other.value

    def __hash__(self):
        return hash(("Number", self.value))


class PrimitiveFunction:
    """A function implemented in Python."""

    def __init__(self, name, fn):
        self.name = name
        self.fn = fn

    def apply(self, args, env):
        return self.fn(args)

    def __str__(self):
        return f"<built-in function {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r})"


class LambdaFunction:
    """A user-defined function created by a lambda expression.

    The captured environment is a snapshot taken when the lambda was created
    (closure). At call time the body is evaluated in the caller's environment
    (dynamic scoping), overlaid by the captured bindings and then the
    parameter bindings.
    """

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def apply(self, args, env):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: {self} expects {len(self.parameters)} "
                f"argument(s) but got {len(args)}"
            )
        new_env = dict(env)
        new_env.update(self.env)
        new_env.update(zip(self.parameters, args))
        return self.body.eval(new_env)

    def __str__(self):
        return f"<lambda ({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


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
        if self.string not in env:
            _report_error(f"未定义的名称 '{self.string}'")
            return None
        return env[self.string]

    def __repr__(self):
        return f"Name({self.string!r})"


class CallExpr(Expr):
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
        if isinstance(func, (LambdaFunction, PrimitiveFunction)):
            return func.apply(args, env)
        raise TypeError(f"'{func}' is not a function and cannot be called")

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """An anonymous function expression: lambda [params]: body."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, dict(env))

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _describe(value):
    if isinstance(value, Number):
        return f"number {value}"
    if isinstance(value, LambdaFunction):
        return "function " + str(value)
    if isinstance(value, PrimitiveFunction):
        return "function " + str(value)
    return type(value).__name__


def _check_args(name, args, min_count, max_count=None):
    """Validate argument count and types; return the raw Python values."""
    count = len(args)
    if count < min_count or (max_count is not None and count > max_count):
        if max_count is None:
            expected = f"at least {min_count}"
        elif min_count == max_count:
            expected = str(min_count)
        else:
            expected = f"{min_count} to {max_count}"
        raise TypeError(
            f"Invalid arguments for '{name}': expected {expected} "
            f"argument(s), got {count}"
        )
    values = []
    for index, arg in enumerate(args, start=1):
        if not isinstance(arg, Number):
            raise TypeError(
                f"Invalid arguments for '{name}': argument {index} must be "
                f"a number, got {_describe(arg)}"
            )
        values.append(arg.value)
    return values


def _binary(name, op):
    def fn(args):
        x, y = _check_args(name, args, 2, 2)
        return Number(op(x, y))
    return PrimitiveFunction(name, fn)


def _variadic(name, op, min_count):
    def fn(args):
        values = _check_args(name, args, min_count)
        return Number(reduce(op, values))
    return PrimitiveFunction(name, fn)


def _unary(name, op):
    def fn(args):
        (x,) = _check_args(name, args, 1, 1)
        return Number(op(x))
    return PrimitiveFunction(name, fn)


global_env = {
    "add": _variadic("add", operator.add, 1),
    "sub": _binary("sub", operator.sub),
    "mul": _variadic("mul", operator.mul, 1),
    "truediv": _binary("truediv", operator.truediv),
    "floordiv": _binary("floordiv", operator.floordiv),
    "mod": _binary("mod", operator.mod),
    "pow": _binary("pow", operator.pow),
    "abs": _unary("abs", abs),
    "max": _variadic("max", max, 1),
    "min": _variadic("min", min, 1),
    "int": _unary("int", int),
    "float": _unary("float", float),
}
