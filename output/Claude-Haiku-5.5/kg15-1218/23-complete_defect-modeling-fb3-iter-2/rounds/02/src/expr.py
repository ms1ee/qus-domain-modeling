"""Expression AST nodes, runtime values, and the evaluator."""

import operator
from functools import reduce


def type_name(value):
    """Return a human-readable type name for a runtime value."""
    if isinstance(value, Number):
        return "number"
    if isinstance(value, Function):
        return "function"
    if value is None:
        return "undefined"
    return type(value).__name__


class Value:
    """Base class for runtime values."""


class Number(Value):
    """A numeric runtime value."""

    def __init__(self, value):
        self.value = value

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"


class Function(Value):
    """Base class for callable runtime values."""

    def apply(self, args):
        raise NotImplementedError


class PrimitiveFunction(Function):
    """A built-in function implemented in Python.

    arity: exact number of arguments, or None for a variadic function
           that accepts one or more arguments.
    """

    def __init__(self, name, fn, arity):
        self.name = name
        self.fn = fn
        self.arity = arity

    def apply(self, args):
        if self.arity is None:
            if len(args) < 1:
                raise TypeError(
                    f"Invalid arguments: {self.name} expects at least 1 argument")
        elif len(args) != self.arity:
            raise TypeError(
                f"Invalid arguments: {self.name} expects {self.arity} "
                f"argument(s), got {len(args)}")
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: {self.name} expects numeric "
                    f"arguments, got {type_name(arg)}")
        result = self.fn(*[arg.value for arg in args])
        return Number(result)

    def __str__(self):
        return f"<built-in function {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r})"


class LambdaFunction(Function):
    """A user-defined function closing over its defining environment."""

    def __init__(self, parameters, body, env):
        self.parameters = parameters
        self.body = body
        self.env = env

    @property
    def parameter_count(self):
        return len(self.parameters)

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} "
                f"argument(s), got {len(args)}")
        new_env = self.env.copy()
        new_env.update(zip(self.parameters, args))
        result = self.body.eval(new_env)
        if result is None:
            raise NameError("Undefined name in lambda body")
        return result

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


def _add(*xs):
    return sum(xs)


def _mul(*xs):
    return reduce(operator.mul, xs)


global_env = {
    'add': PrimitiveFunction('add', _add, None),
    'sub': PrimitiveFunction('sub', operator.sub, 2),
    'mul': PrimitiveFunction('mul', _mul, None),
    'truediv': PrimitiveFunction('truediv', operator.truediv, 2),
    'floordiv': PrimitiveFunction('floordiv', operator.floordiv, 2),
    'mod': PrimitiveFunction('mod', operator.mod, 2),
    'pow': PrimitiveFunction('pow', operator.pow, 2),
    'abs': PrimitiveFunction('abs', abs, 1),
    'max': PrimitiveFunction('max', max, None),
    'min': PrimitiveFunction('min', min, None),
}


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
    """A variable or built-in function reference.

    Evaluates to None if the name is not bound in env.
    """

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
        fn = self.operator.eval(env)
        args = [operand.eval(env) for operand in self.operands]
        if fn is None:
            raise NameError(f"Undefined name {_name_of(self.operator)}")
        for operand, value in zip(self.operands, args):
            if value is None:
                raise NameError(f"Undefined name {_name_of(operand)}")
        if not isinstance(fn, Function):
            raise TypeError(
                f"Invalid arguments: {type_name(fn)} is not callable")
        return fn.apply(args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


def _name_of(expr):
    if isinstance(expr, Name):
        return f"'{expr.string}'"
    return "(expression)"


class LambdaExpr(Expr):
    """A lambda expression; evaluates to a closure over env."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"
