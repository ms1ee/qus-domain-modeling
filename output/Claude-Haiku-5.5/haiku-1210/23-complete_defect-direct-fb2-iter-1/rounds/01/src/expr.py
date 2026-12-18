"""Expression tree classes, runtime values and the built-in environment."""

import functools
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


class Procedure(Value):
    """Base class for callable values."""

    def apply(self, args):
        raise NotImplementedError


class PrimitiveProcedure(Procedure):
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
                expected = f"exactly {self.min_args}"
            else:
                expected = f"{self.min_args} to {self.max_args}"
            raise TypeError(
                f"Invalid arguments: '{self.name}' expects {expected} argument(s), got {count}"
            )
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: '{self.name}' requires number arguments, "
                    f"got {type_name(arg)}"
                )
        return Number(self.fn(*[arg.value for arg in args]))

    def __str__(self):
        return f"<built-in function {self.name}>"

    def __repr__(self):
        return f"PrimitiveProcedure({self.name!r})"


class LambdaProcedure(Procedure):
    """A user-defined function (closure) created by a lambda expression."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} argument(s), "
                f"got {len(args)}"
            )
        frame = self.env.copy()
        frame.update(zip(self.parameters, args))
        return self.body.eval(frame)

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaProcedure({self.parameters!r}, {self.body!r})"


def type_name(value):
    """Return a human-readable type name for error messages."""
    if isinstance(value, Number):
        return "number"
    if isinstance(value, Procedure):
        return "function"
    return type(value).__name__


class Expr:
    """Base class for expression tree nodes."""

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
    """A name (variable or function reference)."""

    def __init__(self, string):
        self.string = string

    def eval(self, env):
        # Returns None when the name is not defined in env.
        return env.get(self.string)

    def __repr__(self):
        return f"Name({self.string!r})"


class CallExpr(Expr):
    """A call expression: operator(operand, ...)."""

    def __init__(self, operator, operands):
        self.operator = operator
        self.operands = list(operands)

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
        if not isinstance(op, Procedure):
            raise TypeError(f"Invalid arguments: {type_name(op)} value is not callable")
        return op.apply(args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression: lambda parameters: body."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaProcedure(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _sub(*xs):
    return functools.reduce(operator.sub, xs)


def _truediv(*xs):
    return functools.reduce(operator.truediv, xs)


def _floordiv(*xs):
    return functools.reduce(operator.floordiv, xs)


def _mul(*xs):
    return functools.reduce(operator.mul, xs)


global_env = {
    "add": PrimitiveProcedure("add", lambda *xs: sum(xs), 1),
    "sub": PrimitiveProcedure("sub", _sub, 2),
    "mul": PrimitiveProcedure("mul", _mul, 1),
    "truediv": PrimitiveProcedure("truediv", _truediv, 2),
    "floordiv": PrimitiveProcedure("floordiv", _floordiv, 2),
    "mod": PrimitiveProcedure("mod", operator.mod, 2, 2),
    "pow": PrimitiveProcedure("pow", operator.pow, 2, 2),
    "abs": PrimitiveProcedure("abs", lambda x: abs(x), 1, 1),
    "max": PrimitiveProcedure("max", lambda *xs: max(xs), 1),
    "min": PrimitiveProcedure("min", lambda *xs: min(xs), 1),
    "int": PrimitiveProcedure("int", lambda x: int(x), 1, 1),
    "float": PrimitiveProcedure("float", lambda x: float(x), 1, 1),
}
