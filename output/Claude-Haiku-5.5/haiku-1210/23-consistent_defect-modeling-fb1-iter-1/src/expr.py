"""Expression tree classes, value classes, and built-in functions."""

import operator


# ---------------------------------------------------------------------------
# Values
# ---------------------------------------------------------------------------

class Value:
    """Base class for all runtime values."""


def type_name(value):
    """Return a human readable description of a value's type."""
    if isinstance(value, Number):
        return "number"
    if isinstance(value, LambdaFunction):
        return "lambda function"
    if isinstance(value, PrimitiveFunction):
        return "primitive function"
    return type(value).__name__


class Number(Value):
    """A numeric value."""

    def __init__(self, value):
        self.value = value

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"


class LambdaFunction(Value):
    """A user-defined anonymous function.

    Evaluation uses dynamic scoping: the body is evaluated in the environment
    of the caller. Bindings captured at definition time (closure) act as a
    fallback for names the caller does not define, and parameters always take
    precedence.
    """

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def apply(self, args, caller_env):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: lambda expects {len(self.parameters)} "
                f"argument(s), got {len(args)}"
            )
        new_env = dict(self.env)
        new_env.update(caller_env)
        new_env.update(zip(self.parameters, args))
        return self.body.eval(new_env)

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


class PrimitiveFunction(Value):
    """A built-in function implemented in Python.

    arity == -1 means the function accepts one or more arguments.
    """

    def __init__(self, name, arity, function):
        self.name = name
        self.arity = arity
        self.function = function

    def apply(self, args, caller_env=None):
        if self.arity >= 0:
            if len(args) != self.arity:
                raise TypeError(
                    f"Invalid arguments: {self.name} expects {self.arity} "
                    f"argument(s), got {len(args)}"
                )
        elif len(args) == 0:
            raise TypeError(
                f"Invalid arguments: {self.name} expects at least 1 argument"
            )

        raw = []
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: {self.name} expects numeric "
                    f"arguments, got {type_name(arg)}"
                )
            raw.append(arg.value)

        try:
            result = self.function(*raw)
        except TypeError as error:
            raise TypeError(f"Invalid arguments: {self.name}: {error}") from error

        if isinstance(result, complex):
            raise ValueError(f"{self.name} produced a non-real result")
        return Number(result)

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r}, {self.arity!r})"


# ---------------------------------------------------------------------------
# Expressions
# ---------------------------------------------------------------------------

class Expr:
    """Base class for all expression nodes."""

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
        func = self.operator.eval(env)
        if func is None:
            raise NameError(f"Undefined name in {self.operator!r}")

        args = []
        for operand in self.operands:
            value = operand.eval(env)
            if value is None:
                raise NameError(f"Undefined name in {operand!r}")
            args.append(value)

        if isinstance(func, LambdaFunction):
            return func.apply(args, env)
        if isinstance(func, PrimitiveFunction):
            return func.apply(args, env)
        raise TypeError(
            f"Invalid arguments: a {type_name(func)} is not callable"
        )

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """An anonymous function definition."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


# ---------------------------------------------------------------------------
# Built-in environment
# ---------------------------------------------------------------------------

def _max(*values):
    return max(values)


def _min(*values):
    return min(values)


global_env = {}


def _register(name, arity, function):
    global_env[name] = PrimitiveFunction(name, arity, function)


_register("add", 2, operator.add)
_register("sub", 2, operator.sub)
_register("mul", 2, operator.mul)
_register("truediv", 2, operator.truediv)
_register("floordiv", 2, operator.floordiv)
_register("mod", 2, operator.mod)
_register("pow", 2, operator.pow)
_register("abs", 1, abs)
_register("max", -1, _max)
_register("min", -1, _min)
_register("int", 1, int)
_register("float", 1, float)
