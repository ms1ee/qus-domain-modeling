"""Abstract syntax tree nodes, runtime values and built-in functions."""

import operator

from src.buffer import Buffer  # noqa: F401  (kept for package consistency)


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


class Primitive(Value):
    """A built-in function implemented in Python."""

    def __init__(self, name, fn, arity):
        self.name = name
        self.fn = fn
        # arity is (min_count, max_count); max_count None means unbounded.
        self.arity = arity

    def apply(self, args):
        if not all(isinstance(a, Number) for a in args):
            raise TypeError(
                f"Invalid arguments: '{self.name}' requires numeric arguments"
            )
        low, high = self.arity
        n = len(args)
        if n < low or (high is not None and n > high):
            if high is None:
                expected = f"at least {low}"
            elif low == high:
                expected = f"{low}"
            else:
                expected = f"{low} to {high}"
            raise TypeError(
                f"Invalid arguments: '{self.name}' takes {expected} argument(s), got {n}"
            )
        result = self.fn(*[a.value for a in args])
        if isinstance(result, complex):
            raise TypeError("Invalid arguments: result is not a real number")
        return Number(result)

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"Primitive({self.name!r})"


class LambdaFunction(Value):
    """A user-defined function (closure) created by a lambda expression."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def apply(self, args):
        n = len(args)
        expected = len(self.parameters)
        if n != expected:
            raise TypeError(
                f"Invalid arguments: lambda expects {expected} argument(s), got {n}"
            )
        new_env = dict(self.env)
        new_env.update(zip(self.parameters, args))
        return self.body.eval(new_env)

    def __str__(self):
        return f"<lambda {', '.join(self.parameters)}>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r})"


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
    """A reference to a variable or built-in function name."""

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
        f = self.operator.eval(env)
        if f is None:
            return None
        args = []
        for operand in self.operands:
            v = operand.eval(env)
            if v is None:
                return None
            args.append(v)
        if not isinstance(f, (Primitive, LambdaFunction)):
            raise TypeError(f"Invalid arguments: '{f}' is not a function")
        return f.apply(args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression that creates a closure."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, dict(env))

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def first_undefined_name(expr, env, bound=frozenset()):
    """Return the first name in expr that is neither bound lexically nor in env, else None."""
    if isinstance(expr, Name):
        if expr.string not in bound and expr.string not in env:
            return expr.string
        return None
    if isinstance(expr, CallExpr):
        found = first_undefined_name(expr.operator, env, bound)
        if found is not None:
            return found
        for operand in expr.operands:
            found = first_undefined_name(operand, env, bound)
            if found is not None:
                return found
        return None
    if isinstance(expr, LambdaExpr):
        return first_undefined_name(expr.body, env, bound | frozenset(expr.parameters))
    return None


def _make_primitives():
    binary = (2, 2)
    unary = (1, 1)
    table = [
        ("add", operator.add, binary),
        ("sub", operator.sub, binary),
        ("mul", operator.mul, binary),
        ("truediv", operator.truediv, binary),
        ("floordiv", operator.floordiv, binary),
        ("mod", operator.mod, binary),
        ("pow", pow, binary),
        ("abs", abs, unary),
        ("max", max, (2, None)),
        ("min", min, (2, None)),
        ("int", int, unary),
        ("float", float, unary),
    ]
    return {name: Primitive(name, fn, arity) for name, fn, arity in table}


global_env = _make_primitives()
