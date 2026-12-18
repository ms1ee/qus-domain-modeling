"""Abstract syntax tree, value types, and evaluation for PyCombinator."""

import operator
from functools import reduce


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


def _describe(value):
    if isinstance(value, Number):
        return "number"
    if isinstance(value, (LambdaFunction, PrimitiveFunction)):
        return "function"
    return type(value).__name__


class LambdaFunction(Value):
    """A user-defined function: parameters, body, and captured environment (closure)."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} argument(s), "
                f"got {len(args)}"
            )
        new_env = self.env.copy()
        for name, arg in zip(self.parameters, args):
            new_env[name] = arg
        return self.body.eval(new_env)

    def __str__(self):
        return f"<lambda {', '.join(self.parameters)}>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


class PrimitiveFunction(Value):
    """A built-in function operating on numbers."""

    def __init__(self, name, fn, min_args, max_args=None):
        self.name = name
        self.fn = fn
        self.min_args = min_args
        self.max_args = max_args

    def apply(self, args):
        n = len(args)
        if n < self.min_args or (self.max_args is not None and n > self.max_args):
            if self.max_args is None:
                expected = f"at least {self.min_args}"
            elif self.min_args == self.max_args:
                expected = f"exactly {self.min_args}"
            else:
                expected = f"{self.min_args} to {self.max_args}"
            raise TypeError(
                f"Invalid arguments: {self.name} expects {expected} argument(s), got {n}"
            )
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: {self.name} requires numeric arguments, "
                    f"got {_describe(arg)}"
                )
        return Number(self.fn(*[arg.value for arg in args]))

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r})"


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
    """A name reference; evaluates to None if the name is not in the environment."""

    def __init__(self, string):
        self.string = string

    def eval(self, env):
        return env.get(self.string)

    def __repr__(self):
        return f"Name({self.string!r})"


class CallExpr(Expr):
    """A call expression: operator applied to operands."""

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
        if isinstance(func, (PrimitiveFunction, LambdaFunction)):
            return func.apply(args)
        raise TypeError(f"Invalid arguments: {_describe(func)} is not callable")

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression creating a closure over the current environment."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env.copy())

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _sub(first, *rest):
    if not rest:
        return -first
    return first - sum(rest)


global_env = {
    "add": PrimitiveFunction("add", lambda *xs: sum(xs), 1, None),
    "sub": PrimitiveFunction("sub", _sub, 1, None),
    "mul": PrimitiveFunction("mul", lambda *xs: reduce(operator.mul, xs), 1, None),
    "truediv": PrimitiveFunction("truediv", lambda a, b: a / b, 2, 2),
    "abs": PrimitiveFunction("abs", lambda a: abs(a), 1, 1),
    "max": PrimitiveFunction("max", lambda *xs: max(xs), 1, None),
    "min": PrimitiveFunction("min", lambda *xs: min(xs), 1, None),
}
