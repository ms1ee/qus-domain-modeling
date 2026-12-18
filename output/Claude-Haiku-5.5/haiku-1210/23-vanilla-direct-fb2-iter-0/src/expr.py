"""Expression classes, value classes, and the global environment."""

import functools
import operator


class Value:
    """Base class for all runtime values."""

    def apply(self, args):
        raise TypeError("Not a function: " + str(self))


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

    def __init__(self, name, fn, min_args, max_args=None):
        self.name = name
        self.fn = fn
        self.min_args = min_args
        self.max_args = max_args

    def apply(self, args):
        count = len(args)
        if count < self.min_args or (self.max_args is not None and count > self.max_args):
            if self.max_args is None:
                expected = f"at least {self.min_args}"
            elif self.min_args == self.max_args:
                expected = f"{self.min_args}"
            else:
                expected = f"{self.min_args} to {self.max_args}"
            raise TypeError(
                f"Invalid arguments: {self.name} expects {expected} argument(s), got {count}"
            )
        if not all(isinstance(a, Number) for a in args):
            raise TypeError(f"Invalid arguments: {self.name} requires numeric arguments")
        result = self.fn(*[a.value for a in args])
        return Number(result)

    def __str__(self):
        return f"<primitive {self.name}>"


class LambdaProcedure(Value):
    """A user-defined function (closure) created by a lambda expression."""

    def __init__(self, parameters, body, env):
        self.parameters = parameters
        self.body = body
        self.env = env

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} argument(s), got {len(args)}"
            )
        call_env = self.env.copy()
        call_env.update(zip(self.parameters, args))
        return self.body.eval(call_env)

    def __str__(self):
        return f"<lambda ({', '.join(self.parameters)})>"


class Expr:
    """Base class for all expressions."""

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
    """A function call expression."""

    def __init__(self, operator, operands):
        self.operator = operator
        self.operands = operands

    def eval(self, env):
        op = self.operator.eval(env)
        if op is None:
            return None
        args = []
        for operand in self.operands:
            value = operand.eval(env)
            if value is None:
                return None
            args.append(value)
        return op.apply(args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression that creates a closure."""

    def __init__(self, parameters, body):
        self.parameters = parameters
        self.body = body

    def eval(self, env):
        return LambdaProcedure(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _reduce(fn):
    return lambda *xs: functools.reduce(fn, xs)


global_env = {
    "add": PrimitiveProcedure("add", _reduce(operator.add), 2, None),
    "sub": PrimitiveProcedure("sub", operator.sub, 2, 2),
    "mul": PrimitiveProcedure("mul", _reduce(operator.mul), 2, None),
    "truediv": PrimitiveProcedure("truediv", operator.truediv, 2, 2),
    "floordiv": PrimitiveProcedure("floordiv", operator.floordiv, 2, 2),
    "mod": PrimitiveProcedure("mod", operator.mod, 2, 2),
    "pow": PrimitiveProcedure("pow", operator.pow, 2, 2),
    "abs": PrimitiveProcedure("abs", abs, 1, 1),
    "max": PrimitiveProcedure("max", max, 1, None),
    "min": PrimitiveProcedure("min", min, 1, None),
    "int": PrimitiveProcedure("int", int, 1, 1),
    "float": PrimitiveProcedure("float", float, 1, 1),
}
