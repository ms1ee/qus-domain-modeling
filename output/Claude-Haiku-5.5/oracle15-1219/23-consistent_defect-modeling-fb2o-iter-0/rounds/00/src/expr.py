"""Expression tree, values, and evaluation for PyCombinator."""

import builtins
import operator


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


def _type_name(value):
    if isinstance(value, Number):
        return "number"
    if isinstance(value, PrimitiveFunction):
        return "primitive function"
    if isinstance(value, LambdaFunction):
        return "lambda function"
    return type(value).__name__


class PrimitiveFunction(Value):
    """A built-in function implemented in Python.

    arity >= 0 means exactly that many arguments; arity < 0 means
    variadic with at least one argument.
    """

    def __init__(self, name, arity, fn):
        self.name = name
        self.arity = arity
        self.fn = fn

    def apply(self, args, caller_env=None):
        if self.arity >= 0:
            if len(args) != self.arity:
                raise TypeError(
                    f"Invalid arguments: {self.name} expects {self.arity} "
                    f"argument(s), got {len(args)}")
        elif not args:
            raise TypeError(
                f"Invalid arguments: {self.name} expects at least 1 argument")
        numbers = []
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: {self.name} expects numeric "
                    f"arguments, got {_type_name(arg)}")
            numbers.append(arg.value)
        return Number(self.fn(*numbers))

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r}, {self.arity!r})"


class LambdaFunction(Value):
    """A user-defined function.

    The body is evaluated in a environment built from the caller's
    environment (dynamic scoping), overlaid with the environment captured
    at definition time (closure), and finally with the parameter bindings.
    """

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def apply(self, args, caller_env=None):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} "
                f"argument(s), got {len(args)}")
        new_env = dict(caller_env) if caller_env is not None else {}
        new_env.update(self.env)
        new_env.update(zip(self.parameters, args))
        return self.body.eval(new_env)

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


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
    """A variable or function name. Evaluates to None if undefined."""

    def __init__(self, string):
        self.string = string

    def eval(self, env):
        return env.get(self.string)

    def __repr__(self):
        return f"Name({self.string!r})"


class CallExpr(Expr):
    """A function call: operator(operands...)."""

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
        if isinstance(fn, (PrimitiveFunction, LambdaFunction)):
            return fn.apply(args, env)
        raise TypeError(
            f"Invalid arguments: {_type_name(fn)} is not callable")

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """An anonymous function: lambda parameters: body."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _make_builtins():
    specs = [
        ("add", 2, operator.add),
        ("sub", 2, operator.sub),
        ("mul", 2, operator.mul),
        ("truediv", 2, operator.truediv),
        ("floordiv", 2, operator.floordiv),
        ("mod", 2, operator.mod),
        ("pow", 2, operator.pow),
        ("abs", 1, builtins.abs),
        ("max", -1, builtins.max),
        ("min", -1, builtins.min),
        ("int", 1, builtins.int),
        ("float", 1, builtins.float),
    ]
    return {name: PrimitiveFunction(name, arity, fn)
            for name, arity, fn in specs}


global_env = _make_builtins()
