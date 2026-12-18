"""Expression tree, runtime values, evaluator and built-in environment.

Scoping: a lambda call evaluates its body in a new environment built from the
caller's environment (dynamic scoping), updated with the variables captured
when the lambda was created (closure) and finally with the parameter bindings.

Undefined names make eval() return None and record a reason which can be
retrieved with get_error().
"""
import functools
import operator

_error_message = None


def set_error(message):
    """Record the reason of the most recent evaluation failure."""
    global _error_message
    _error_message = message


def get_error():
    """Return the reason of the most recent evaluation failure, or None."""
    return _error_message


def clear_error():
    """Forget any recorded evaluation failure."""
    global _error_message
    _error_message = None


def _type_name(value):
    if isinstance(value, Number):
        return "number"
    if isinstance(value, (PrimitiveFunction, LambdaFunction)):
        return "function"
    return type(value).__name__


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


class PrimitiveFunction(Value):
    """A built-in function implemented in Python."""

    def __init__(self, name, fn, min_args, max_args=None):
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
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: {self.name} expects number arguments, "
                    f"got {_type_name(arg)}"
                )
        result = self.fn(*[arg.value for arg in args])
        return Number(result)

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r})"


class LambdaFunction(Value):
    """A user-defined function with its captured environment."""

    def __init__(self, parameters, body, env):
        self.parameters = parameters
        self.body = body
        self.env = env

    def apply(self, args, env=None):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} argument(s), "
                f"got {len(args)}"
            )
        caller_env = env if env is not None else {}
        new_env = caller_env.copy()
        new_env.update(self.env)
        new_env.update(zip(self.parameters, args))
        return self.body.eval(new_env)

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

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
    """A name reference."""

    def __init__(self, string):
        self.string = string

    def eval(self, env):
        if self.string in env:
            return env[self.string]
        set_error(f"未定义的名称：{self.string}")
        return None

    def __repr__(self):
        return f"Name({self.string!r})"


class CallExpr(Expr):
    """A function call expression."""

    def __init__(self, operator, operands):
        self.operator = operator
        self.operands = operands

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
        if not isinstance(func, (PrimitiveFunction, LambdaFunction)):
            raise TypeError(f"'{_type_name(func)}' object is not callable: {func}")
        return func.apply(args, env)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression creating a function value."""

    def __init__(self, parameters, body):
        self.parameters = parameters
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _make_global_env():
    primitives = [
        ("add", lambda *xs: functools.reduce(operator.add, xs), 2, None),
        ("sub", operator.sub, 2, 2),
        ("mul", lambda *xs: functools.reduce(operator.mul, xs), 2, None),
        ("truediv", operator.truediv, 2, 2),
        ("floordiv", operator.floordiv, 2, 2),
        ("mod", operator.mod, 2, 2),
        ("pow", operator.pow, 2, 2),
        ("abs", abs, 1, 1),
        ("max", max, 2, None),
        ("min", min, 2, None),
        ("int", int, 1, 1),
        ("float", float, 1, 1),
    ]
    env = {}
    for name, fn, min_args, max_args in primitives:
        env[name] = PrimitiveFunction(name, fn, min_args, max_args)
    return env


global_env = _make_global_env()
