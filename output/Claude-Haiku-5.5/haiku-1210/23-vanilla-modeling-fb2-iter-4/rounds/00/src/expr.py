"""Expressions, values, and evaluation for PyCombinator."""

import operator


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


class LambdaFunction(Value):
    """A user-defined function with a closure environment."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def __str__(self):
        return f"<lambda ({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


class PrimitiveFunction(Value):
    """A built-in function. arity < 0 means variadic (at least one argument)."""

    def __init__(self, name, arity, fn):
        self.name = name
        self.arity = arity
        self.fn = fn

    def apply(self, args):
        if self.arity >= 0 and len(args) != self.arity:
            raise TypeError(
                f"Invalid arguments: {self.name} expects {self.arity} "
                f"argument(s) but got {len(args)}"
            )
        if self.arity < 0 and len(args) == 0:
            raise TypeError(
                f"Invalid arguments: {self.name} expects at least one argument"
            )
        for a in args:
            if not isinstance(a, Number):
                raise TypeError(
                    f"Invalid arguments: {self.name} expects numeric arguments"
                )
        result = self.fn(*[a.value for a in args])
        return Number(result)

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r}, {self.arity!r})"


class Expr:
    """Base class of all expressions."""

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
    """A name reference. Evaluates to None if the name is not bound."""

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
            if len(args) != len(func.parameters):
                raise TypeError(
                    f"Invalid arguments: expected {len(func.parameters)} "
                    f"argument(s) but got {len(args)}"
                )
            frame = dict(func.env)
            frame.update(zip(func.parameters, args))
            return func.body.eval(frame)

        raise TypeError(f"Invalid arguments: {func} is not a function")

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression; evaluates to a closure over the current environment."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _make_global_env():
    primitives = [
        PrimitiveFunction("add", 2, operator.add),
        PrimitiveFunction("sub", 2, operator.sub),
        PrimitiveFunction("mul", 2, operator.mul),
        PrimitiveFunction("truediv", 2, operator.truediv),
        PrimitiveFunction("floordiv", 2, operator.floordiv),
        PrimitiveFunction("mod", 2, operator.mod),
        PrimitiveFunction("pow", 2, operator.pow),
        PrimitiveFunction("abs", 1, abs),
        PrimitiveFunction("max", -1, max),
        PrimitiveFunction("min", -1, min),
        PrimitiveFunction("int", 1, int),
        PrimitiveFunction("float", 1, float),
    ]
    return {p.name: p for p in primitives}


global_env = _make_global_env()
