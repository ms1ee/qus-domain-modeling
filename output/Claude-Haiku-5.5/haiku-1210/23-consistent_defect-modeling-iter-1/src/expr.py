"""Expression tree, values and evaluation for PyCombinator."""

import builtins
import operator
from functools import reduce


class Value:
    """Base class of all runtime values."""

    def __str__(self):
        return object.__repr__(self)


class Number(Value):
    """A numeric value."""

    def __init__(self, value):
        self.value = value

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"


class PrimitiveFunction(Value):
    """A built-in function implemented in Python.

    arity >= 0 means exactly that many arguments; arity < 0 means variadic.
    """

    def __init__(self, name, arity, fn):
        self.name = name
        self.arity = arity
        self.fn = fn

    def apply(self, args):
        if self.arity >= 0 and len(args) != self.arity:
            raise TypeError(
                f"Invalid arguments: {self.name} expects {self.arity} "
                f"argument(s), got {len(args)}"
            )
        for a in args:
            if not isinstance(a, Number):
                raise TypeError(
                    f"Invalid arguments: {self.name} requires numeric arguments"
                )
        result = self.fn(*[a.value for a in args])
        return Number(result)

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r}, {self.arity!r})"


class LambdaFunction(Value):
    """A user-defined function with the environment it was created in."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def apply(self, args, caller_env):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} "
                f"argument(s), got {len(args)}"
            )
        # Dynamic scoping: the body runs in the caller's environment.
        # Captured variables fill in names the caller does not define.
        new_env = dict(self.env)
        new_env.update(caller_env)
        new_env.update(zip(self.parameters, args))
        return self.body.eval(new_env)

    def __str__(self):
        return f"<lambda ({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


class Expr:
    """Base class of expression nodes."""

    def eval(self, env):
        raise NotImplementedError


class Literal(Expr):
    def __init__(self, value):
        self.value = value

    def eval(self, env):
        return Number(self.value)

    def __repr__(self):
        return f"Literal({self.value!r})"


class Name(Expr):
    def __init__(self, string):
        self.string = string

    def eval(self, env):
        return env.get(self.string)

    def __repr__(self):
        return f"Name({self.string!r})"


class CallExpr(Expr):
    def __init__(self, operator, operands):
        self.operator = operator
        self.operands = list(operands)

    def eval(self, env):
        op = self.operator.eval(env)
        if op is None:
            return None
        args = []
        for operand in self.operands:
            value = operand.eval(env)
            if value is None:
                return None
            args.append(value)
        if isinstance(op, PrimitiveFunction):
            return op.apply(args)
        if isinstance(op, LambdaFunction):
            return op.apply(args, env)
        raise TypeError(f"Invalid arguments: {op} is not callable")

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _add(*xs):
    return reduce(operator.add, xs, 0)


def _mul(*xs):
    return reduce(operator.mul, xs, 1)


def _max(*xs):
    return builtins.max(xs)


def _min(*xs):
    return builtins.min(xs)


global_env = {
    'add': PrimitiveFunction('add', -1, _add),
    'sub': PrimitiveFunction('sub', 2, operator.sub),
    'mul': PrimitiveFunction('mul', -1, _mul),
    'truediv': PrimitiveFunction('truediv', 2, operator.truediv),
    'floordiv': PrimitiveFunction('floordiv', 2, operator.floordiv),
    'mod': PrimitiveFunction('mod', 2, operator.mod),
    'pow': PrimitiveFunction('pow', 2, builtins.pow),
    'abs': PrimitiveFunction('abs', 1, builtins.abs),
    'max': PrimitiveFunction('max', -1, _max),
    'min': PrimitiveFunction('min', -1, _min),
    'int': PrimitiveFunction('int', 1, builtins.int),
    'float': PrimitiveFunction('float', 1, builtins.float),
}
