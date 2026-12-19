"""Expression AST, runtime values, and built-in functions."""

import operator


# ---------------------------------------------------------------------------
# Values
# ---------------------------------------------------------------------------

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

    def apply(self, args, caller_env):
        raise NotImplementedError


class LambdaProcedure(Procedure):
    """A user-defined function created by a lambda expression."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env  # captured defining environment (closure)

    def apply(self, args, caller_env):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} argument(s), "
                f"got {len(args)}"
            )
        # Dynamic scoping: start from the caller's environment, then layer the
        # captured closure environment, then bind the parameters.
        new_env = caller_env.copy()
        new_env.update(self.env)
        new_env.update(zip(self.parameters, args))
        return self.body.eval(new_env)

    def __str__(self):
        return f"<lambda {', '.join(self.parameters)}>"

    def __repr__(self):
        return f"LambdaProcedure({self.parameters!r}, {self.body!r})"


class PrimitiveProcedure(Procedure):
    """A built-in function implemented in Python."""

    def __init__(self, name, fn, min_args, max_args):
        self.name = name
        self.fn = fn
        self.min_args = min_args
        self.max_args = max_args  # None means unlimited

    def apply(self, args, caller_env):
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
        return self.fn(args)

    def __str__(self):
        return f"<built-in function {self.name}>"

    def __repr__(self):
        return f"PrimitiveProcedure({self.name!r})"


def _nums(args):
    """Extract Python numbers from Number values, raising TypeError otherwise."""
    result = []
    for arg in args:
        if not isinstance(arg, Number):
            raise TypeError(
                f"Invalid arguments: expected a number, got {type(arg).__name__} '{arg}'"
            )
        result.append(arg.value)
    return result


def _binary(op):
    def run(args):
        x, y = _nums(args)
        return Number(op(x, y))
    return run


def _unary(fn):
    def run(args):
        (x,) = _nums(args)
        return Number(fn(x))
    return run


def _variadic(fn):
    def run(args):
        return Number(fn(_nums(args)))
    return run


# ---------------------------------------------------------------------------
# Expressions
# ---------------------------------------------------------------------------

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
    """A variable or function name."""

    def __init__(self, string):
        self.string = string

    def eval(self, env):
        # Returns None if the name is not defined in env.
        return env.get(self.string)

    def __repr__(self):
        return f"Name({self.string!r})"


class CallExpr(Expr):
    """A function call expression."""

    def __init__(self, operator, operands):
        self.operator = operator
        self.operands = list(operands)

    def eval(self, env):
        proc = self.operator.eval(env)
        if proc is None:
            return None
        args = []
        for operand in self.operands:
            value = operand.eval(env)
            if value is None:
                return None
            args.append(value)
        if not isinstance(proc, Procedure):
            raise TypeError(f"Type error: '{proc}' is not a function")
        return proc.apply(args, env)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression: lambda p1, p2: body."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaProcedure(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


# ---------------------------------------------------------------------------
# Global environment
# ---------------------------------------------------------------------------

global_env = {
    "add": PrimitiveProcedure("add", _binary(operator.add), 2, 2),
    "sub": PrimitiveProcedure("sub", _binary(operator.sub), 2, 2),
    "mul": PrimitiveProcedure("mul", _binary(operator.mul), 2, 2),
    "truediv": PrimitiveProcedure("truediv", _binary(operator.truediv), 2, 2),
    "floordiv": PrimitiveProcedure("floordiv", _binary(operator.floordiv), 2, 2),
    "mod": PrimitiveProcedure("mod", _binary(operator.mod), 2, 2),
    "pow": PrimitiveProcedure("pow", _binary(operator.pow), 2, 2),
    "abs": PrimitiveProcedure("abs", _unary(abs), 1, 1),
    "max": PrimitiveProcedure("max", _variadic(max), 1, None),
    "min": PrimitiveProcedure("min", _variadic(min), 1, None),
    "int": PrimitiveProcedure("int", _unary(int), 1, 1),
    "float": PrimitiveProcedure("float", _unary(float), 1, 1),
}
