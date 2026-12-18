"""Expression tree, runtime values, evaluation and built-in functions."""

import builtins
import functools
import math
import operator

MAX_CALL_DEPTH = 1000
_call_depth = 0


class Value:
    """Base class of all runtime values."""


class Number(Value):
    """A numeric value."""

    def __init__(self, value):
        self.value = value

    def __str__(self):
        v = self.value
        # Display integral floats (e.g. the result of 6.0) without a trailing ".0".
        if isinstance(v, float) and v.is_integer():
            return str(int(v))
        return str(v)

    def __repr__(self):
        return f"Number({self.value!r})"


def _type_name(value):
    if isinstance(value, Number):
        return "number"
    if isinstance(value, (LambdaFunction, PrimitiveFunction)):
        return "function"
    return type(value).__name__


class PrimitiveFunction(Value):
    """A built-in function implemented in Python.

    arity is the required number of arguments, or None for a variadic
    function that accepts one or more arguments.
    """

    def __init__(self, name, fn, arity=None):
        self.name = name
        self.fn = fn
        self.arity = arity

    def apply(self, args):
        if self.arity is None:
            if len(args) == 0:
                raise TypeError(
                    f"Invalid arguments: '{self.name}' requires at least one argument")
        elif len(args) != self.arity:
            raise TypeError(
                f"Invalid arguments: '{self.name}' expects {self.arity} argument(s), "
                f"got {len(args)}")
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: '{self.name}' expects numeric arguments, "
                    f"got {_type_name(arg)}")
        result = self.fn(*[arg.value for arg in args])
        if isinstance(result, complex):
            raise ValueError(f"'{self.name}' produced a non-real result")
        return Number(result)

    def __str__(self):
        return f"<primitive {self.name}>"


class LambdaFunction(Value):
    """A user-defined function: parameters, body and the captured environment."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def apply(self, args):
        global _call_depth
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} argument(s), "
                f"got {len(args)}")
        frame = self.env.copy()
        frame.update(zip(self.parameters, args))
        if _call_depth >= MAX_CALL_DEPTH:
            raise RecursionError("Maximum recursion depth exceeded")
        _call_depth += 1
        try:
            return evaluate(self.body, frame)
        finally:
            _call_depth -= 1

    def __str__(self):
        return f"<lambda ({', '.join(self.parameters)})>"


def apply_value(fn, args):
    """Apply a runtime function value to a list of argument values."""
    if isinstance(fn, (LambdaFunction, PrimitiveFunction)):
        return fn.apply(args)
    raise TypeError(f"Invalid arguments: {fn} is not a function")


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
    """A variable or function name. eval returns None if it is not bound."""

    def __init__(self, string):
        self.string = string

    def eval(self, env):
        return env.get(self.string)

    def __repr__(self):
        return f"Name({self.string!r})"


class CallExpr(Expr):
    """A function call: operator(operand, ...)."""

    def __init__(self, operator, operands):
        self.operator = operator
        self.operands = list(operands)

    def eval(self, env):
        fn = evaluate(self.operator, env)
        args = [evaluate(operand, env) for operand in self.operands]
        return apply_value(fn, args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression: lambda parameters: body."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def evaluate(expr, env):
    """Evaluate an expression, raising NameError for unbound names."""
    value = expr.eval(env)
    if value is None:
        if isinstance(expr, Name):
            raise NameError(f"name '{expr.string}' is not defined")
        raise NameError("undefined name")
    return value


def _variadic_add(*xs):
    return functools.reduce(operator.add, xs)


def _variadic_mul(*xs):
    return functools.reduce(operator.mul, xs)


def _divide(a, b):
    # Integer operands with an exact quotient give an int; otherwise a float.
    if isinstance(a, int) and isinstance(b, int) and b != 0 and a % b == 0:
        return a // b
    return a / b


def _variadic_sub(*xs):
    # One argument: negation. Several arguments: subtract the rest from the first.
    if len(xs) == 1:
        return -xs[0]
    return functools.reduce(operator.sub, xs)


def _variadic_div(*xs):
    # One argument: reciprocal. Several arguments: divide the first by the rest.
    if len(xs) == 1:
        return _divide(1, xs[0])
    return functools.reduce(_divide, xs)


def _variadic_mod(*xs):
    return functools.reduce(operator.mod, xs)


def _variadic_pow(*xs):
    return functools.reduce(operator.pow, xs)


def _build_global_env():
    primitives = {
        'add': PrimitiveFunction('add', _variadic_add),
        'mul': PrimitiveFunction('mul', _variadic_mul),
        'sub': PrimitiveFunction('sub', _variadic_sub),
        'div': PrimitiveFunction('div', _variadic_div),
        'floordiv': PrimitiveFunction('floordiv', operator.floordiv, 2),
        'mod': PrimitiveFunction('mod', _variadic_mod),
        'pow': PrimitiveFunction('pow', _variadic_pow),
        'neg': PrimitiveFunction('neg', operator.neg, 1),
        'abs': PrimitiveFunction('abs', builtins.abs, 1),
        'max': PrimitiveFunction('max', lambda *xs: builtins.max(xs)),
        'min': PrimitiveFunction('min', lambda *xs: builtins.min(xs)),
        'int': PrimitiveFunction('int', int, 1),
        'float': PrimitiveFunction('float', float, 1),
        'round': PrimitiveFunction('round', round, 1),
        'sqrt': PrimitiveFunction('sqrt', math.sqrt, 1),
        'floor': PrimitiveFunction('floor', math.floor, 1),
        'ceil': PrimitiveFunction('ceil', math.ceil, 1),
    }
    aliases = {
        'plus': 'add',
        'multiply': 'mul',
        'times': 'mul',
        'subtract': 'sub',
        'minus': 'sub',
        'divide': 'div',
        'modulo': 'mod',
        'negate': 'neg',
        'absolute': 'abs',
        'maximum': 'max',
        'minimum': 'min',
        'power': 'pow',
        '+': 'add',
        '*': 'mul',
        '-': 'sub',
        '/': 'div',
        '%': 'mod',
        '**': 'pow',
    }
    env = dict(primitives)
    for alias, target in aliases.items():
        env[alias] = primitives[target]
    return env


global_env = _build_global_env()
