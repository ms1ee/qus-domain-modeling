"""Expression tree nodes, runtime values, and the built-in environment."""

import functools
import operator as _operator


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


class PrimitiveFunction(Value):
    """A built-in function implemented in Python.

    arity is the required number of arguments, or None for variadic
    functions that accept at least min_args arguments.
    """

    def __init__(self, name, fn, arity=None, min_args=1):
        self.name = name
        self.fn = fn
        self.arity = arity
        self.min_args = min_args

    def apply(self, args):
        if self.arity is None:
            if len(args) < self.min_args:
                raise TypeError(
                    f"Invalid arguments: '{self.name}' expects at least "
                    f"{self.min_args} argument(s), got {len(args)}")
        elif len(args) != self.arity:
            raise TypeError(
                f"Invalid arguments: '{self.name}' expects {self.arity} argument(s), "
                f"got {len(args)}")
        raw_args = []
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: '{self.name}' expects number arguments, "
                    f"got {_type_name(arg)}")
            raw_args.append(arg.value)
        result = self.fn(*raw_args)
        if isinstance(result, complex):
            raise ValueError(f"math domain error in '{self.name}'")
        return Number(result)

    def __str__(self):
        return f"<built-in function {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r})"


class LambdaFunction(Value):
    """A user-defined function closing over the environment it was created in."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} argument(s), "
                f"got {len(args)}")
        frame = self.env.copy()
        frame.update(zip(self.parameters, args))
        return self.body.eval(frame)

    def __str__(self):
        return f"<lambda ({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r})"


def _type_name(value):
    if value is None:
        return "undefined"
    if isinstance(value, Number):
        return "number"
    if isinstance(value, LambdaFunction):
        return "lambda function"
    if isinstance(value, PrimitiveFunction):
        return "primitive function"
    return type(value).__name__


class Expr:
    """Base class for expression nodes."""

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
    """A name reference. Evaluates to None if the name is not bound."""

    def __init__(self, string):
        self.string = string

    def eval(self, env):
        return env.get(self.string)

    def __repr__(self):
        return f"Name({self.string!r})"


class CallExpr(Expr):
    """A function call (operator applied to operands)."""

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
        raise TypeError(f"Invalid arguments: {_type_name(func)} is not a function")

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression creating a closure over the current environment."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _max(*xs):
    return max(xs)


def _min(*xs):
    return min(xs)


global_env = {
    'add': PrimitiveFunction('add', lambda *xs: functools.reduce(_operator.add, xs),
                             None, 0),
    'sub': PrimitiveFunction('sub', _operator.sub, 2),
    'mul': PrimitiveFunction('mul', lambda *xs: functools.reduce(_operator.mul, xs),
                             None, 0),
    'truediv': PrimitiveFunction('truediv', _operator.truediv, 2),
    'floordiv': PrimitiveFunction('floordiv', _operator.floordiv, 2),
    'mod': PrimitiveFunction('mod', _operator.mod, 2),
    'pow': PrimitiveFunction('pow', _operator.pow, 2),
    'abs': PrimitiveFunction('abs', abs, 1),
    'max': PrimitiveFunction('max', _max),
    'min': PrimitiveFunction('min', _min),
    'int': PrimitiveFunction('int', int, 1),
    'float': PrimitiveFunction('float', float, 1),
}
