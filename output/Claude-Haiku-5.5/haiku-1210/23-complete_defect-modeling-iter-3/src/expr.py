"""Expression tree, values and built-in functions for PyCombinator."""

import functools
import operator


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


class LambdaFunction(Value):
    """A user-defined function with a closure environment."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: function expects {len(self.parameters)} "
                f"argument(s) but got {len(args)}"
            )
        new_env = self.env.copy()
        new_env.update(zip(self.parameters, args))
        return self.body.eval(new_env)

    def __str__(self):
        return f"<lambda {', '.join(self.parameters)}>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


class PrimitiveFunction(Value):
    """A built-in function implemented in Python.

    arity is the exact number of arguments, or -1 for a variadic function
    accepting one or more arguments.
    """

    def __init__(self, name, arity, fn):
        self.name = name
        self.arity = arity
        self.fn = fn

    def apply(self, args):
        if self.arity >= 0:
            if len(args) != self.arity:
                raise TypeError(
                    f"Invalid arguments: {self.name} expects {self.arity} "
                    f"argument(s) but got {len(args)}"
                )
        elif len(args) < 1:
            raise TypeError(
                f"Invalid arguments: {self.name} expects at least 1 argument"
            )
        if not all(isinstance(a, Number) for a in args):
            raise TypeError(f"Invalid arguments: {self.name} requires numeric arguments")
        result = self.fn(*[a.value for a in args])
        return Number(result)

    def __str__(self):
        return f"<built-in function {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r}, {self.arity!r})"


def apply_value(fn, args):
    """Apply a function value to a list of argument values."""
    if isinstance(fn, (PrimitiveFunction, LambdaFunction)):
        return fn.apply(args)
    raise TypeError(f"Invalid arguments: {fn!r} is not a function")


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
        return apply_value(fn, args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression that creates a closure."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _variadic(op):
    def fold(*xs):
        return functools.reduce(op, xs)
    return fold


def _binary_max(*xs):
    return max(xs)


def _binary_min(*xs):
    return min(xs)


global_env = {
    "add": PrimitiveFunction("add", -1, _variadic(operator.add)),
    "sub": PrimitiveFunction("sub", 2, operator.sub),
    "mul": PrimitiveFunction("mul", -1, _variadic(operator.mul)),
    "truediv": PrimitiveFunction("truediv", 2, operator.truediv),
    "abs": PrimitiveFunction("abs", 1, abs),
    "max": PrimitiveFunction("max", -1, _binary_max),
    "min": PrimitiveFunction("min", -1, _binary_min),
}
