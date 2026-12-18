"""Expression tree (AST) nodes, runtime values and the built-in environment."""

import math
import operator


class Value:
    """Base class of all runtime values."""

    type_name = "value"

    def apply(self, args):
        raise TypeError(f"Invalid arguments: {self} is not a function")


class Number(Value):
    """A numeric value."""

    type_name = "number"

    def __init__(self, value):
        self.value = value

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"


class PrimitiveFunction(Value):
    """A built-in function implemented in Python.

    arity is the required number of arguments, or None for variadic
    functions that accept one or more arguments.
    """

    type_name = "primitive"

    def __init__(self, name, fn, arity):
        self.name = name
        self.fn = fn
        self.arity = arity

    def apply(self, args):
        if self.arity is None:
            if len(args) == 0:
                raise TypeError(
                    f"Invalid arguments: {self.name} requires at least one argument")
        elif len(args) != self.arity:
            raise TypeError(
                f"Invalid arguments: {self.name} expects {self.arity} argument(s), "
                f"got {len(args)}")
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: {self.name} expects numeric arguments, "
                    f"got {arg.type_name}")
        return Number(self.fn(*[arg.value for arg in args]))

    def __str__(self):
        return f"<built-in function {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r})"


class LambdaValue(Value):
    """A user-defined function together with its closure environment."""

    type_name = "lambda"

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} argument(s), "
                f"got {len(args)}")
        frame = self.env.copy()
        frame.update(zip(self.parameters, args))
        return self.body.eval(frame)

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaValue({self.parameters!r}, {self.body!r})"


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
    """A name reference. Evaluates to None if the name is not bound."""

    def __init__(self, string):
        self.string = string

    def eval(self, env):
        return env.get(self.string)

    def __repr__(self):
        return f"Name({self.string!r})"


class CallExpr(Expr):
    """A function call. Evaluates to None if any sub-expression is unresolved."""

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
        return fn.apply(args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression that creates a closure."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaValue(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _power(a, b):
    result = a ** b
    if isinstance(result, complex):
        raise ValueError("result is not a real number")
    return result


_BUILTINS = [
    PrimitiveFunction("add", operator.add, 2),
    PrimitiveFunction("sub", operator.sub, 2),
    PrimitiveFunction("mul", operator.mul, 2),
    PrimitiveFunction("div", operator.truediv, 2),
    PrimitiveFunction("floordiv", operator.floordiv, 2),
    PrimitiveFunction("mod", operator.mod, 2),
    PrimitiveFunction("power", _power, 2),
    PrimitiveFunction("neg", operator.neg, 1),
    PrimitiveFunction("abs", abs, 1),
    PrimitiveFunction("max", max, None),
    PrimitiveFunction("min", min, None),
    PrimitiveFunction("sqrt", math.sqrt, 1),
    PrimitiveFunction("floor", math.floor, 1),
    PrimitiveFunction("ceil", math.ceil, 1),
    PrimitiveFunction("round", round, 1),
    PrimitiveFunction("to_int", int, 1),
    PrimitiveFunction("to_float", float, 1),
]

global_env = {fn.name: fn for fn in _BUILTINS}
