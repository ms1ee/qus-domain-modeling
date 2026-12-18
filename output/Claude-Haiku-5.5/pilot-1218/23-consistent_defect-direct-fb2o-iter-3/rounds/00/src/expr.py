"""Expression tree, values, evaluator and built-in functions."""

import operator as _op
from functools import reduce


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


class PrimitiveFunction(Value):
    """A built-in function implemented in Python."""

    def __init__(self, name, fn, min_args, max_args):
        self.name = name
        self.fn = fn
        self.min_args = min_args
        self.max_args = max_args

    def apply(self, args, env=None):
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
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: {self.name} expects numeric arguments, "
                    f"got {type(arg).__name__}"
                )
        nums = [arg.value for arg in args]
        try:
            result = self.fn(*nums)
        except (TypeError, ValueError) as e:
            raise TypeError(f"Invalid arguments: {e}") from e
        return Number(result)

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r})"


class LambdaFunction(Value):
    """A user-defined function (closure)."""

    def __init__(self, parameters, body, env):
        self.parameters = parameters
        self.body = body
        self.env = env

    def apply(self, args, env):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} argument(s), "
                f"got {len(args)}"
            )
        # Dynamic scoping: start from the caller's environment, then apply the
        # captured (closure) bindings, then bind the parameters.
        new_env = dict(env) if env is not None else {}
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
    """A variable or function name."""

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
        fn = self.operator.eval(env)
        if fn is None:
            return None
        args = []
        for operand in self.operands:
            value = operand.eval(env)
            if value is None:
                return None
            args.append(value)
        if isinstance(fn, PrimitiveFunction):
            return fn.apply(args, env)
        if isinstance(fn, LambdaFunction):
            return fn.apply(args, env)
        raise TypeError(f"Invalid arguments: {fn} is not a function")

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression: lambda [params]: body."""

    def __init__(self, parameters, body):
        self.parameters = parameters
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


global_env = {
    "add": PrimitiveFunction("add", lambda *xs: reduce(_op.add, xs), 1, None),
    "sub": PrimitiveFunction("sub", _op.sub, 2, 2),
    "mul": PrimitiveFunction("mul", lambda *xs: reduce(_op.mul, xs), 1, None),
    "truediv": PrimitiveFunction("truediv", _op.truediv, 2, 2),
    "floordiv": PrimitiveFunction("floordiv", _op.floordiv, 2, 2),
    "mod": PrimitiveFunction("mod", _op.mod, 2, 2),
    "pow": PrimitiveFunction("pow", _op.pow, 2, 2),
    "abs": PrimitiveFunction("abs", abs, 1, 1),
    "max": PrimitiveFunction("max", lambda *xs: max(xs), 2, None),
    "min": PrimitiveFunction("min", lambda *xs: min(xs), 2, None),
    "int": PrimitiveFunction("int", int, 1, 1),
    "float": PrimitiveFunction("float", float, 1, 1),
}
