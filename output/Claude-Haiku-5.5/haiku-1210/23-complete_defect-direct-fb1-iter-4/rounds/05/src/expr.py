"""Expression classes, value types, and the evaluator."""

import functools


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
        if isinstance(other, (int, float)) and not isinstance(other, bool):
            return self.value == other
        return NotImplemented

    def __hash__(self):
        return hash(("Number", self.value))


class PrimitiveFunction(Value):
    """A built-in function implemented in Python.

    fn takes a list of Value objects and returns a Value.
    """

    def __init__(self, name, fn):
        self.name = name
        self.fn = fn

    def __str__(self):
        return f"<built-in function {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r})"


class LambdaFunction(Value):
    """A user-defined function (closure)."""

    def __init__(self, parameters, body, env):
        self.parameters = parameters
        self.body = body
        self.env = env

    def __str__(self):
        return f"<lambda ({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


class Expr:
    """Base class for expressions in the abstract syntax tree."""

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
    """A name (variable or function identifier)."""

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

        if isinstance(func, PrimitiveFunction):
            return func.fn(args)

        if isinstance(func, LambdaFunction):
            if len(args) != len(func.parameters):
                raise TypeError(
                    f"Invalid arguments: {func} expects {len(func.parameters)} "
                    f"argument(s) but got {len(args)}"
                )
            frame = func.env.copy()
            frame.update(zip(func.parameters, args))
            return func.body.eval(frame)

        raise TypeError(f"Invalid arguments: {func} is not callable")

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression creating a closure."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _check_numbers(name, args, count=None, at_least=0):
    """Validate arguments of a primitive function and return their Python values."""
    if count is not None and len(args) != count:
        raise TypeError(
            f"Invalid arguments: {name} expects {count} argument(s) but got {len(args)}"
        )
    if len(args) < at_least:
        raise TypeError(
            f"Invalid arguments: {name} expects at least {at_least} argument(s) "
            f"but got {len(args)}"
        )
    values = []
    for arg in args:
        if not isinstance(arg, Number):
            raise TypeError(
                f"Invalid arguments: {name} expects numbers but got {arg}"
            )
        values.append(arg.value)
    return values


def _add(args):
    values = _check_numbers("add", args)
    return Number(sum(values))


def _sub(args):
    a, b = _check_numbers("sub", args, count=2)
    return Number(a - b)


def _mul(args):
    values = _check_numbers("mul", args)
    return Number(functools.reduce(lambda x, y: x * y, values, 1))


def _truediv(args):
    a, b = _check_numbers("truediv", args, count=2)
    if b == 0:
        raise ZeroDivisionError("division by zero")
    return Number(a / b)


def _abs(args):
    (a,) = _check_numbers("abs", args, count=1)
    return Number(abs(a))


def _max(args):
    values = _check_numbers("max", args, at_least=1)
    return Number(max(values))


def _min(args):
    values = _check_numbers("min", args, at_least=1)
    return Number(min(values))


global_env = {
    "add": PrimitiveFunction("add", _add),
    "sub": PrimitiveFunction("sub", _sub),
    "mul": PrimitiveFunction("mul", _mul),
    "truediv": PrimitiveFunction("truediv", _truediv),
    "abs": PrimitiveFunction("abs", _abs),
    "max": PrimitiveFunction("max", _max),
    "min": PrimitiveFunction("min", _min),
}
