"""Expression tree, values, primitive functions and evaluation."""

import functools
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


def type_name(value):
    """Return a human-readable type name for error messages."""
    if isinstance(value, Number):
        return "number"
    if isinstance(value, LambdaFunction):
        return "lambda function"
    if isinstance(value, Primitive):
        return "primitive function"
    return type(value).__name__


class Primitive(Value):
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
                f"Invalid arguments for {self.name}: expected {expected} "
                f"argument(s), got {count}"
            )
        values = []
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments for {self.name}: expected numbers, "
                    f"got {type_name(arg)}"
                )
            values.append(arg.value)
        return Number(self.fn(*values))

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"Primitive({self.name!r})"


class LambdaFunction(Value):
    """A user-defined function created by a lambda expression.

    Evaluation uses dynamic scoping: the body runs in an environment derived
    from the caller's environment. Names captured when the lambda was created
    are available as a fallback so that closures still work.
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
        frame = dict(self.env)
        frame.update(caller_env)
        frame.update(zip(self.parameters, args))
        return self.body.eval(frame)

    def __str__(self):
        return f"<lambda ({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


def apply_procedure(procedure, args, env):
    """Apply a procedure value to a list of argument values."""
    if isinstance(procedure, Primitive):
        return procedure.apply(args)
    if isinstance(procedure, LambdaFunction):
        return procedure.apply(args, env)
    raise TypeError(f"'{type_name(procedure)}' object is not callable")


# ---------------------------------------------------------------------------
# Expressions
# ---------------------------------------------------------------------------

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
    """A variable or function name."""

    def __init__(self, string):
        self.string = string

    def eval(self, env):
        """Return the bound value, or None if the name is not in env."""
        return env.get(self.string)

    def __repr__(self):
        return f"Name({self.string!r})"


class CallExpr(Expr):
    """A call expression: operator(operand, ...)."""

    def __init__(self, operator, operands):
        self.operator = operator
        self.operands = list(operands)

    def eval(self, env):
        procedure = self.operator.eval(env)
        if procedure is None:
            return None
        args = []
        for operand in self.operands:
            value = operand.eval(env)
            if value is None:
                return None
            args.append(value)
        return apply_procedure(procedure, args, env)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression: lambda parameters: body."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


# ---------------------------------------------------------------------------
# Built-in environment
# ---------------------------------------------------------------------------

def _reduce(op):
    def combine(*xs):
        return functools.reduce(op, xs)
    return combine


def _py_max(*xs):
    return max(xs)


def _py_min(*xs):
    return min(xs)


global_env = {
    "add": Primitive("add", _reduce(operator.add), 1),
    "sub": Primitive("sub", operator.sub, 2, 2),
    "mul": Primitive("mul", _reduce(operator.mul), 1),
    "truediv": Primitive("truediv", operator.truediv, 2, 2),
    "floordiv": Primitive("floordiv", operator.floordiv, 2, 2),
    "mod": Primitive("mod", operator.mod, 2, 2),
    "pow": Primitive("pow", operator.pow, 2, 2),
    "abs": Primitive("abs", abs, 1, 1),
    "max": Primitive("max", _py_max, 1),
    "min": Primitive("min", _py_min, 1),
    "int": Primitive("int", int, 1, 1),
    "float": Primitive("float", float, 1, 1),
}
