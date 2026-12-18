"""Expression tree, evaluation, values and built-in functions."""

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


class PrimitiveProcedure(Value):
    """A built-in function implemented in Python."""

    def __init__(self, name, fn, arity):
        self.name = name
        self.fn = fn
        self.arity = arity  # None means variadic

    def apply(self, args):
        if self.arity is not None and len(args) != self.arity:
            raise TypeError(
                f"Invalid arguments: {self.name} expects {self.arity} "
                f"argument(s), got {len(args)}"
            )
        raw = []
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: {self.name} expects numeric arguments, "
                    f"got {type(arg).__name__}"
                )
            raw.append(arg.value)
        result = self.fn(*raw)
        if isinstance(result, Value):
            return result
        return Number(result)

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveProcedure({self.name!r}, arity={self.arity!r})"


class LambdaFunction(Value):
    """A user-defined function closing over its defining environment."""

    def __init__(self, parameters, body, env):
        self.parameters = parameters
        self.body = body
        self.env = env

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} "
                f"argument(s), got {len(args)}"
            )
        new_env = dict(self.env)
        for name, value in zip(self.parameters, args):
            new_env[name] = value
        return self.body.eval(new_env)

    def __str__(self):
        return f"<lambda ({', '.join(self.parameters)})>"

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
        if isinstance(func, (PrimitiveProcedure, LambdaFunction)):
            return func.apply(args)
        raise TypeError(f"Invalid arguments: {func} is not callable")

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression that creates a closure."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _floordiv(a, b):
    return a // b


def _max(*xs):
    return max(xs)


def _min(*xs):
    return min(xs)


def _int(x):
    return int(x)


def _float(x):
    return float(x)


def _abs(x):
    return abs(x)


global_env = {
    "add": PrimitiveProcedure("add", operator.add, 2),
    "sub": PrimitiveProcedure("sub", operator.sub, 2),
    "mul": PrimitiveProcedure("mul", operator.mul, 2),
    "truediv": PrimitiveProcedure("truediv", operator.truediv, 2),
    "floordiv": PrimitiveProcedure("floordiv", _floordiv, 2),
    "mod": PrimitiveProcedure("mod", operator.mod, 2),
    "pow": PrimitiveProcedure("pow", operator.pow, 2),
    "abs": PrimitiveProcedure("abs", _abs, 1),
    "max": PrimitiveProcedure("max", _max, None),
    "min": PrimitiveProcedure("min", _min, None),
    "int": PrimitiveProcedure("int", _int, 1),
    "float": PrimitiveProcedure("float", _float, 1),
}
