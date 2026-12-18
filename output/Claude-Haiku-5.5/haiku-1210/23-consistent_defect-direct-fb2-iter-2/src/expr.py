"""Expression tree (AST), values, built-in functions and evaluation."""

import functools
import operator


# ---------------------------------------------------------------------------
# Values
# ---------------------------------------------------------------------------

class Value:
    """Base class of all runtime values."""


class Number(Value):
    """A numeric value."""

    def __init__(self, value):
        self.value = value

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"

    def __eq__(self, other):
        return isinstance(other, Number) and self.value == other.value

    def __hash__(self):
        return hash(self.value)


class Function(Value):
    """Base class of callable values."""

    def apply(self, args, env):
        raise NotImplementedError


class PrimitiveFunction(Function):
    """A built-in function implemented in Python."""

    def __init__(self, name, func, min_args, max_args):
        self.name = name
        self.func = func
        self.min_args = min_args
        self.max_args = max_args

    def apply(self, args, env):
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
        for a in args:
            if not isinstance(a, Number):
                raise TypeError(
                    f"Invalid arguments: {self.name} expects number arguments, "
                    f"got {type_name(a)}"
                )
        return Number(self.func(*[a.value for a in args]))

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r})"


class LambdaFunction(Function):
    """A user-defined function created by a lambda expression.

    The function captures the environment in which it was created (closure).
    When called, the body is evaluated in the caller's environment extended
    with the captured bindings and the parameter bindings (dynamic scoping
    for names not captured).
    """

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = dict(env)

    def apply(self, args, env):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} argument(s), "
                f"got {len(args)}"
            )
        call_env = dict(env)
        call_env.update(self.env)
        call_env.update(zip(self.parameters, args))
        return checked_eval(self.body, call_env)

    def __str__(self):
        return f"<lambda ({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


def type_name(value):
    """Return a human-readable type name of a runtime value."""
    if isinstance(value, Number):
        return "number"
    if isinstance(value, Function):
        return "function"
    if value is None:
        return "undefined"
    return type(value).__name__


# ---------------------------------------------------------------------------
# Built-in functions
# ---------------------------------------------------------------------------

def _add(*xs):
    return sum(xs)


def _sub(x, *rest):
    if not rest:
        return -x
    result = x
    for y in rest:
        result -= y
    return result


def _mul(*xs):
    return functools.reduce(operator.mul, xs, 1)


def _max(*xs):
    return max(xs)


def _min(*xs):
    return min(xs)


def _make_builtins():
    specs = [
        ("add", _add, 0, None),
        ("sub", _sub, 1, None),
        ("mul", _mul, 0, None),
        ("truediv", operator.truediv, 2, 2),
        ("floordiv", operator.floordiv, 2, 2),
        ("mod", operator.mod, 2, 2),
        ("pow", operator.pow, 2, 2),
        ("abs", operator.abs, 1, 1),
        ("max", _max, 1, None),
        ("min", _min, 1, None),
        ("int", int, 1, 1),
        ("float", float, 1, 1),
    ]
    return {name: PrimitiveFunction(name, func, lo, hi) for name, func, lo, hi in specs}


global_env = _make_builtins()


# ---------------------------------------------------------------------------
# Expressions
# ---------------------------------------------------------------------------

def checked_eval(expr, env):
    """Evaluate an expression, raising NameError if it yields no value."""
    value = expr.eval(env)
    if value is None:
        if isinstance(expr, Name):
            raise NameError(f"Undefined name: {expr.string}")
        raise NameError("Undefined name")
    return value


class Expr:
    """Base class of expression tree nodes."""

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
    """A variable reference. Evaluates to None if the name is not bound."""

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
        fn = checked_eval(self.operator, env)
        args = [checked_eval(o, env) for o in self.operands]
        if not isinstance(fn, Function):
            raise TypeError(f"Invalid arguments: {type_name(fn)} is not callable")
        return fn.apply(args, env)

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
