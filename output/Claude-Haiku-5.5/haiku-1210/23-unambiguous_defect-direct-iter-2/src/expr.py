"""Expression tree nodes, runtime values, built-in functions and evaluation."""

import math
import operator
from functools import reduce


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
    """A function implemented in Python.

    The wrapped Python function receives plain Python numbers and returns a
    plain Python number.
    """

    def __init__(self, name, fn, min_args, max_args=None):
        self.name = name
        self.fn = fn
        self.min_args = min_args
        self.max_args = max_args

    def apply(self, args):
        count = len(args)
        if count < self.min_args or (self.max_args is not None and count > self.max_args):
            if self.max_args is None:
                expected = f"at least {self.min_args}"
            elif self.min_args == self.max_args:
                expected = f"{self.min_args}"
            else:
                expected = f"{self.min_args} to {self.max_args}"
            raise TypeError(
                f"Invalid arguments for '{self.name}': expected {expected} "
                f"argument(s), got {count}"
            )
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments for '{self.name}': expected number, "
                    f"got {_type_name(arg)}"
                )
        return Number(self.fn(*[arg.value for arg in args]))

    def __str__(self):
        return f"<built-in function {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r})"


class LambdaFunction(Value):
    """A user-defined function with a closure over its defining environment."""

    def __init__(self, parameters, body, env):
        self.parameters = parameters
        self.body = body
        self.env = env

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} argument(s), "
                f"got {len(args)}"
            )
        new_env = self.env.copy()
        new_env.update(zip(self.parameters, args))
        result = self.body.eval(new_env)
        return _checked(self.body, result)

    def __str__(self):
        return f"<lambda {', '.join(self.parameters)}>" if self.parameters else "<lambda>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


def _type_name(value):
    if isinstance(value, Number):
        return "number"
    if isinstance(value, (LambdaFunction, PrimitiveFunction)):
        return "function"
    return type(value).__name__


def _checked(expr, value):
    """Make sure an evaluation produced a value; raise NameError otherwise."""
    if value is None:
        if isinstance(expr, Name):
            raise NameError(f"name '{expr.string}' is not defined")
        raise NameError("expression produced no value")
    return value


def evaluate(expr, env):
    """Evaluate an expression in an environment, reporting undefined names."""
    return _checked(expr, expr.eval(env))


class Expr:
    """Base class for expression AST nodes."""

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
    """A name reference. Evaluates to None if the name is not in env."""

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
        self.operands = operands

    def eval(self, env):
        func = _checked(self.operator, self.operator.eval(env))
        args = [_checked(op, op.eval(env)) for op in self.operands]
        if isinstance(func, (LambdaFunction, PrimitiveFunction)):
            return func.apply(args)
        raise TypeError(f"Invalid arguments: {func} is not a function")

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression creating a closure."""

    def __init__(self, parameters, body):
        self.parameters = parameters
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _add(*xs):
    return sum(xs)


def _mul(*xs):
    return reduce(operator.mul, xs, 1)


def _sub(first, *rest):
    if not rest:
        return -first
    return reduce(operator.sub, rest, first)


def _div(a, b):
    return a / b


global_env = {
    "add": PrimitiveFunction("add", _add, 0),
    "sub": PrimitiveFunction("sub", _sub, 1),
    "mul": PrimitiveFunction("mul", _mul, 0),
    "div": PrimitiveFunction("div", _div, 2, 2),
    "mod": PrimitiveFunction("mod", operator.mod, 2, 2),
    "pow": PrimitiveFunction("pow", operator.pow, 2, 2),
    "abs": PrimitiveFunction("abs", abs, 1, 1),
    "max": PrimitiveFunction("max", max, 1),
    "min": PrimitiveFunction("min", min, 1),
    "floor": PrimitiveFunction("floor", math.floor, 1, 1),
    "ceil": PrimitiveFunction("ceil", math.ceil, 1, 1),
    "round": PrimitiveFunction("round", round, 1, 1),
    "sqrt": PrimitiveFunction("sqrt", math.sqrt, 1, 1),
    "int": PrimitiveFunction("int", int, 1, 1),
    "float": PrimitiveFunction("float", float, 1, 1),
}
