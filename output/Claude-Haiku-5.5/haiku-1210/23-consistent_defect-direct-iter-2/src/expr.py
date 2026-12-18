"""Expression tree, runtime values, and evaluation for PyCombinator."""

import operator


# ---------------------------------------------------------------------------
# Runtime values
# ---------------------------------------------------------------------------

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
    """A built-in function implemented in Python."""

    def __init__(self, name, fn, min_args, max_args):
        self.name = name
        self.fn = fn
        self.min_args = min_args
        self.max_args = max_args

    def apply(self, args, env=None):
        n = len(args)
        if n < self.min_args or (self.max_args is not None and n > self.max_args):
            if self.max_args is None:
                expected = f"at least {self.min_args}"
            elif self.min_args == self.max_args:
                expected = f"{self.min_args}"
            else:
                expected = f"{self.min_args} to {self.max_args}"
            raise TypeError(
                f"Invalid arguments: {self.name} expects {expected} argument(s), got {n}"
            )
        values = []
        for arg in args:
            if not isinstance(arg, Number) or not isinstance(arg.value, (int, float)):
                raise TypeError(
                    f"Invalid arguments: {self.name} requires numeric arguments, "
                    f"got {type(arg).__name__}"
                )
            values.append(arg.value)
        return Number(self.fn(*values))

    def __str__(self):
        return f"<built-in function {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r})"


class LambdaFunction(Value):
    """A user-defined function created by a lambda expression.

    The body is evaluated in a copy of the caller's environment (dynamic scoping).
    Names that the caller does not define fall back to the environment captured
    when the lambda was created (closure behaviour).
    """

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def apply(self, args, env):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} argument(s), got {len(args)}"
            )
        frame = dict(env)
        for name, val in self.env.items():
            frame.setdefault(name, val)
        frame.update(zip(self.parameters, args))
        result = self.body.eval(frame)
        if result is None:
            raise NameError("name is not defined in function body")
        return result

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


# ---------------------------------------------------------------------------
# Expressions
# ---------------------------------------------------------------------------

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
    """A name reference. Evaluates to None if the name is not defined."""

    def __init__(self, string):
        self.string = string

    def eval(self, env):
        return env.get(self.string)

    def __repr__(self):
        return f"Name({self.string!r})"


def _undefined_error(expr):
    if isinstance(expr, Name):
        return NameError(f"name '{expr.string}' is not defined")
    return NameError("expression refers to an undefined name")


class CallExpr(Expr):
    """A function call expression."""

    def __init__(self, operator, operands):
        self.operator = operator
        self.operands = list(operands)

    def eval(self, env):
        fn = self.operator.eval(env)
        if fn is None:
            raise _undefined_error(self.operator)
        args = []
        for operand in self.operands:
            value = operand.eval(env)
            if value is None:
                raise _undefined_error(operand)
            args.append(value)
        if isinstance(fn, (PrimitiveFunction, LambdaFunction)):
            return fn.apply(args, env)
        raise TypeError(f"'{fn}' is not a function")

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression: fn [parameters]: body."""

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

def _max(*xs):
    return max(xs)


def _min(*xs):
    return min(xs)


_BUILTINS = [
    ("add", operator.add, 2, 2),
    ("sub", operator.sub, 2, 2),
    ("mul", operator.mul, 2, 2),
    ("truediv", operator.truediv, 2, 2),
    ("floordiv", operator.floordiv, 2, 2),
    ("mod", operator.mod, 2, 2),
    ("pow", operator.pow, 2, 2),
    ("abs", abs, 1, 1),
    ("max", _max, 1, None),
    ("min", _min, 1, None),
    ("int", int, 1, 1),
    ("float", float, 1, 1),
]

global_env = {
    name: PrimitiveFunction(name, fn, lo, hi) for name, fn, lo, hi in _BUILTINS
}
