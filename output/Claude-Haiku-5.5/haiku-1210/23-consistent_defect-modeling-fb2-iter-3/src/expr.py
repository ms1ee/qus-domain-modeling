"""Expressions, runtime values, and built-in functions for PyCombinator."""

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
    if isinstance(value, LambdaFunction):
        return "lambda function"
    if isinstance(value, PrimitiveFunction):
        return "primitive function"
    return type(value).__name__


class PrimitiveFunction(Value):
    """A built-in function implemented in Python.

    fn receives a list of Values and returns a Value.
    arity is an int for exact argument count, or None for one-or-more arguments.
    """

    def __init__(self, name, fn, arity):
        self.name = name
        self.fn = fn
        self.arity = arity

    def apply(self, args):
        if self.arity is None:
            if len(args) < 1:
                raise TypeError(
                    f"Invalid arguments for '{self.name}': expected at least 1 argument, got 0"
                )
        elif len(args) != self.arity:
            raise TypeError(
                f"Invalid arguments for '{self.name}': expected {self.arity} argument(s), "
                f"got {len(args)}"
            )
        return self.fn(args)

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r}, arity={self.arity!r})"


class LambdaFunction(Value):
    """A user-defined function created by a lambda expression.

    It captures the environment in which it was defined. When called, the body
    is evaluated in a copy of the caller's environment (dynamic scoping); names
    not bound in the caller's environment fall back to the captured bindings
    (closure behaviour), and parameters are bound last.
    """

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def apply(self, args, caller_env):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} argument(s), "
                f"got {len(args)}"
            )
        env = dict(caller_env)
        for name, value in self.env.items():
            env.setdefault(name, value)
        for name, value in zip(self.parameters, args):
            env[name] = value
        return self.body.eval(env)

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
    """A variable or function name. Evaluates to None if unbound."""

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
            return None
        args = []
        for operand in self.operands:
            value = operand.eval(env)
            if value is None:
                return None
            args.append(value)
        if isinstance(func, PrimitiveFunction):
            return func.apply(args)
        if isinstance(func, LambdaFunction):
            return func.apply(args, env)
        raise TypeError(f"Invalid arguments: {_type_name(func)} is not a function")

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression: creates a closure over the current environment."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _check_numbers(args, name):
    values = []
    for arg in args:
        if not isinstance(arg, Number):
            raise TypeError(
                f"Invalid arguments for '{name}': expected numbers, got {_type_name(arg)}"
            )
        values.append(arg.value)
    return values


def _fold(name, op):
    def fn(args):
        values = _check_numbers(args, name)
        result = values[0]
        for value in values[1:]:
            result = op(result, value)
        return Number(result)
    return fn


def _binary(name, op):
    def fn(args):
        values = _check_numbers(args, name)
        return Number(op(values[0], values[1]))
    return fn


def _unary(name, op):
    def fn(args):
        values = _check_numbers(args, name)
        return Number(op(values[0]))
    return fn


_BUILTINS = [
    ("add", _fold("add", operator.add), None),
    ("sub", _binary("sub", operator.sub), 2),
    ("mul", _fold("mul", operator.mul), None),
    ("truediv", _binary("truediv", operator.truediv), 2),
    ("floordiv", _binary("floordiv", operator.floordiv), 2),
    ("mod", _binary("mod", operator.mod), 2),
    ("pow", _binary("pow", operator.pow), 2),
    ("abs", _unary("abs", abs), 1),
    ("max", _fold("max", max), None),
    ("min", _fold("min", min), None),
    ("int", _unary("int", int), 1),
    ("float", _unary("float", float), 1),
]

global_env = {
    _name: PrimitiveFunction(_name, _fn, _arity)
    for _name, _fn, _arity in _BUILTINS
}
