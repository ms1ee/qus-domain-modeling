"""Expression tree and evaluator for PyCombinator."""

import functools
import operator
import sys


def _describe(value):
    if isinstance(value, Number):
        return "number"
    if isinstance(value, (LambdaFunction, PrimitiveFunction)):
        return "function"
    return type(value).__name__


if sys.getrecursionlimit() < 10000:
    sys.setrecursionlimit(10000)


class Value:
    """Base class for runtime values."""
    value_type = "value"


class Number(Value):
    """A numeric value."""
    value_type = "number"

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


class LambdaFunction(Value):
    """A user-defined function with a captured environment (closure)."""
    value_type = "lambda"

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def bind(self, args):
        """Return the environment for a call with the given arguments."""
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} argument(s), "
                f"got {len(args)}"
            )
        new_env = self.env.copy()
        for name, value in zip(self.parameters, args):
            new_env[name] = value
        return new_env

    def apply(self, args):
        return self.body.eval(self.bind(args))

    def __str__(self):
        if not self.parameters:
            return "<lambda>"
        return f"<lambda {', '.join(self.parameters)}>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


class PrimitiveFunction(Value):
    """A built-in function implemented in Python.

    arity is the required number of arguments, or None for a variadic
    function that accepts one or more arguments.
    """
    value_type = "primitive"

    def __init__(self, name, fn, arity):
        self.name = name
        self.fn = fn
        self.arity = arity

    def apply(self, args):
        if self.arity is None:
            if not args:
                raise TypeError(
                    f"Invalid arguments: {self.name} requires at least 1 argument"
                )
        elif len(args) != self.arity:
            raise TypeError(
                f"Invalid arguments: {self.name} expects {self.arity} argument(s), "
                f"got {len(args)}"
            )
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: {self.name} expects numbers, "
                    f"got {_describe(arg)}"
                )
        result = self.fn(*[arg.value for arg in args])
        return Number(result)

    def __str__(self):
        return f"<built-in function {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r})"


def apply_value(fn, args):
    """Apply a function value to a list of argument values."""
    if isinstance(fn, (LambdaFunction, PrimitiveFunction)):
        return fn.apply(args)
    raise TypeError(f"Invalid arguments: {_describe(fn)} value is not callable")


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

    def __eq__(self, other):
        return isinstance(other, Literal) and self.value == other.value

    def __hash__(self):
        return hash(("Literal", self.value))


class Name(Expr):
    """A name reference. Evaluates to None if the name is not bound."""

    def __init__(self, string):
        self.string = string

    def eval(self, env):
        return env.get(self.string)

    def __repr__(self):
        return f"Name({self.string!r})"

    def __eq__(self, other):
        return isinstance(other, Name) and self.string == other.string

    def __hash__(self):
        return hash(("Name", self.string))


class CallExpr(Expr):
    """A function call expression. Evaluates to None if any part is undefined."""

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
        if isinstance(fn, LambdaFunction):
            return fn.body.eval(fn.bind(args))
        return apply_value(fn, args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"

    def __eq__(self, other):
        return (isinstance(other, CallExpr)
                and self.operator == other.operator
                and self.operands == other.operands)

    def __hash__(self):
        return hash(("CallExpr", self.operator, tuple(self.operands)))


class LambdaExpr(Expr):
    """A lambda expression; evaluates to a closure over the current environment."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"

    def __eq__(self, other):
        return (isinstance(other, LambdaExpr)
                and self.parameters == other.parameters
                and self.body == other.body)

    def __hash__(self):
        return hash(("LambdaExpr", tuple(self.parameters), self.body))


def _fold(op):
    def folded(*xs):
        return functools.reduce(op, xs)
    return folded


global_env = {
    "add": PrimitiveFunction("add", operator.add, 2),
    "sub": PrimitiveFunction("sub", operator.sub, 2),
    "mul": PrimitiveFunction("mul", operator.mul, 2),
    "truediv": PrimitiveFunction("truediv", operator.truediv, 2),
    "abs": PrimitiveFunction("abs", abs, 1),
    "max": PrimitiveFunction("max", _fold(max), None),
    "min": PrimitiveFunction("min", _fold(min), None),
}
