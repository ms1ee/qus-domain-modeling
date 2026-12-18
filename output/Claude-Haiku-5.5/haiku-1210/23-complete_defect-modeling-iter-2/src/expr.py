"""Expression classes, values and evaluation for PyCombinator."""

import math


def _type_name(value):
    if isinstance(value, Number):
        return "number"
    if isinstance(value, (LambdaFunction, PrimitiveFunction)):
        return "function"
    return type(value).__name__


class Expr:
    """Base class for all expressions."""

    def eval(self, env):
        raise NotImplementedError


class Number:
    """A numeric value."""

    def __init__(self, value):
        self.value = value

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return "Number({!r})".format(self.value)


class PrimitiveFunction:
    """A built-in function implemented in Python."""

    def __init__(self, name, fn, min_args, max_args):
        self.name = name
        self.fn = fn
        self.min_args = min_args
        self.max_args = max_args

    def call(self, args):
        count = len(args)
        if count < self.min_args or (self.max_args is not None and count > self.max_args):
            if self.max_args is None:
                expected = "at least {}".format(self.min_args)
            elif self.min_args == self.max_args:
                expected = str(self.min_args)
            else:
                expected = "{} to {}".format(self.min_args, self.max_args)
            raise TypeError(
                "Invalid arguments for '{}': expected {} argument(s), got {}".format(
                    self.name, expected, count
                )
            )
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    "Invalid arguments for '{}': expected numbers, got {}".format(
                        self.name, _type_name(arg)
                    )
                )
        values = [arg.value for arg in args]
        return Number(self.fn(values))

    def __str__(self):
        return "<built-in function {}>".format(self.name)

    def __repr__(self):
        return "PrimitiveFunction({!r})".format(self.name)


class LambdaFunction:
    """A user-defined function (closure)."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def call(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                "Invalid arguments: expected {} argument(s), got {}".format(
                    len(self.parameters), len(args)
                )
            )
        new_env = self.env.copy()
        new_env.update(zip(self.parameters, args))
        return self.body.eval(new_env)

    def __str__(self):
        return "<lambda({})>".format(", ".join(self.parameters))

    def __repr__(self):
        return "LambdaFunction({!r})".format(self.parameters)


class Literal(Expr):
    """A numeric literal."""

    def __init__(self, value):
        self.value = value

    def eval(self, env):
        return Number(self.value)

    def __repr__(self):
        return "Literal({!r})".format(self.value)


class Name(Expr):
    """A variable or built-in function name."""

    def __init__(self, string):
        self.string = string

    def eval(self, env):
        return env.get(self.string)

    def __repr__(self):
        return "Name({!r})".format(self.string)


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
        if isinstance(func, (PrimitiveFunction, LambdaFunction)):
            return func.call(args)
        raise TypeError(
            "Invalid arguments: {} is not callable".format(_type_name(func))
        )

    def __repr__(self):
        return "CallExpr({!r}, {!r})".format(self.operator, self.operands)


class LambdaExpr(Expr):
    """A lambda expression."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return "LambdaExpr({!r}, {!r})".format(self.parameters, self.body)


def _mul(xs):
    return math.prod(xs)


global_env = {
    "add": PrimitiveFunction("add", lambda xs: sum(xs), 0, None),
    "sub": PrimitiveFunction("sub", lambda xs: xs[0] - xs[1], 2, 2),
    "mul": PrimitiveFunction("mul", _mul, 0, None),
    "truediv": PrimitiveFunction("truediv", lambda xs: xs[0] / xs[1], 2, 2),
    "abs": PrimitiveFunction("abs", lambda xs: abs(xs[0]), 1, 1),
    "max": PrimitiveFunction("max", lambda xs: max(xs), 1, None),
    "min": PrimitiveFunction("min", lambda xs: min(xs), 1, None),
}
