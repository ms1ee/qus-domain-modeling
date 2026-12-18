"""Expression tree nodes, runtime values, and built-in functions."""

import math
import operator
import sys

# Each PyCombinator call nests several Python frames, so allow deep recursion.
_MIN_RECURSION_LIMIT = 10000
if sys.getrecursionlimit() < _MIN_RECURSION_LIMIT:
    sys.setrecursionlimit(_MIN_RECURSION_LIMIT)


class Value:
    """Base class of all runtime values."""

    @property
    def type_name(self):
        return type(self).__name__


class Number(Value):
    """A numeric value."""

    def __init__(self, value):
        self.value = value

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"


class PrimitiveProcedure(Value):
    """A built-in function implemented in Python.

    arity is the required argument count, or None for a variadic
    function that accepts one or more arguments.
    """

    def __init__(self, name, arity, fn):
        self.name = name
        self.arity = arity
        self.fn = fn

    def apply(self, args):
        if self.arity is None:
            if len(args) == 0:
                raise TypeError(
                    f"Invalid arguments: '{self.name}' expects at least 1 argument, got 0"
                )
        elif len(args) != self.arity:
            raise TypeError(
                f"Invalid arguments: '{self.name}' expects {self.arity} argument(s), "
                f"got {len(args)}"
            )
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: '{self.name}' expects numeric arguments, "
                    f"got {arg.type_name}"
                )
        return Number(self.fn(*[arg.value for arg in args]))

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveProcedure({self.name!r}, {self.arity!r})"


class LambdaFunction(Value):
    """A user-defined function closing over the environment it was created in."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: lambda expects {len(self.parameters)} argument(s), "
                f"got {len(args)}"
            )
        local_env = self.env.copy()
        local_env.update(zip(self.parameters, args))
        return self.body.eval(local_env)

    def __str__(self):
        return f"<lambda ({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


class Expr:
    """Base class of all expression nodes."""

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
    """A variable or function name. Evaluates to None if unbound."""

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
        if not isinstance(fn, (PrimitiveProcedure, LambdaFunction)):
            raise TypeError(f"Invalid arguments: {fn.type_name} is not callable")
        return fn.apply(args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression: lambda [parameters]: body."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _sqrt(x):
    if x < 0:
        raise ValueError("sqrt 的参数不能为负数")
    return math.sqrt(x)


def _power(a, b):
    result = a ** b
    if isinstance(result, complex):
        raise ValueError("结果不是实数")
    return result


def _make_global_env():
    primitives = [
        PrimitiveProcedure("+", 2, operator.add),
        PrimitiveProcedure("-", 2, operator.sub),
        PrimitiveProcedure("*", 2, operator.mul),
        PrimitiveProcedure("/", 2, operator.truediv),
        PrimitiveProcedure("%", 2, operator.mod),
        PrimitiveProcedure("add", 2, operator.add),
        PrimitiveProcedure("sub", 2, operator.sub),
        PrimitiveProcedure("mul", 2, operator.mul),
        PrimitiveProcedure("div", 2, operator.truediv),
        PrimitiveProcedure("mod", 2, operator.mod),
        PrimitiveProcedure("power", 2, _power),
        PrimitiveProcedure("pow", 2, _power),
        PrimitiveProcedure("neg", 1, operator.neg),
        PrimitiveProcedure("negate", 1, operator.neg),
        PrimitiveProcedure("abs", 1, abs),
        PrimitiveProcedure("max", None, max),
        PrimitiveProcedure("min", None, min),
        PrimitiveProcedure("round", None, round),
        PrimitiveProcedure("sqrt", 1, _sqrt),
        PrimitiveProcedure("floor", 1, math.floor),
        PrimitiveProcedure("ceil", 1, math.ceil),
        PrimitiveProcedure("to_int", 1, int),
        PrimitiveProcedure("int", 1, int),
        PrimitiveProcedure("to_float", 1, float),
        PrimitiveProcedure("float", 1, float),
    ]
    env = {prim.name: prim for prim in primitives}
    env["pi"] = Number(math.pi)
    env["e"] = Number(math.e)
    return env


global_env = _make_global_env()
