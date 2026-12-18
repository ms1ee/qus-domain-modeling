"""Expression tree, values, primitive procedures and evaluation for PyCombinator."""

import operator


def evaluate(expr, env):
    """Evaluate expr in env, raising NameError if it yields no value."""
    value = expr.eval(env)
    if value is None:
        if isinstance(expr, Name):
            raise NameError(f"name '{expr.string}' is not defined")
        raise NameError("expression has no value")
    return value


def _type_name(value) -> str:
    if isinstance(value, Number):
        return "number"
    if isinstance(value, Procedure):
        return "function"
    return type(value).__name__


# ---------------------------------------------------------------------------
# Values
# ---------------------------------------------------------------------------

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


class Procedure(Value):
    """Base class of callable values."""

    def apply(self, args):
        raise NotImplementedError


class LambdaProcedure(Procedure):
    """A user-defined function closing over the environment it was created in."""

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
        new_env = self.env.copy()
        new_env.update(zip(self.parameters, args))
        return evaluate(self.body, new_env)

    def __str__(self):
        return f"(lambda {', '.join(self.parameters)}: {self.body!r})"

    def __repr__(self):
        return f"LambdaProcedure({self.parameters!r}, {self.body!r})"


class PrimitiveProcedure(Procedure):
    """A built-in function implemented in Python.

    arity is the exact number of arguments, or None for a variadic
    primitive that accepts one or more arguments.
    """

    def __init__(self, name, fn, arity):
        self.name = name
        self.fn = fn
        self.arity = arity

    def apply(self, args):
        if self.arity is None:
            if len(args) == 0:
                raise TypeError(
                    f"Invalid arguments: {self.name} expects at least 1 argument"
                )
        elif len(args) != self.arity:
            raise TypeError(
                f"Invalid arguments: {self.name} expects {self.arity} "
                f"argument(s), got {len(args)}"
            )
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: {self.name} requires numbers, "
                    f"got {_type_name(arg)}"
                )
        return Number(self.fn(*[arg.value for arg in args]))

    def __str__(self):
        return f"#[primitive {self.name}]"

    def __repr__(self):
        return f"PrimitiveProcedure({self.name!r})"


# ---------------------------------------------------------------------------
# Expressions
# ---------------------------------------------------------------------------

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
    """A variable or function name. Evaluates to None if not bound in env."""

    def __init__(self, string):
        self.string = string

    def eval(self, env):
        return env.get(self.string)

    def __repr__(self):
        return f"Name({self.string!r})"


class CallExpr(Expr):
    """A call expression: operator applied to operands."""

    def __init__(self, operator, operands):
        self.operator = operator
        self.operands = operands

    def eval(self, env):
        procedure = evaluate(self.operator, env)
        args = [evaluate(operand, env) for operand in self.operands]
        if not isinstance(procedure, Procedure):
            raise TypeError(
                f"Invalid arguments: {_type_name(procedure)} is not callable"
            )
        return procedure.apply(args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression creating a closure over the current environment."""

    def __init__(self, parameters, body):
        self.parameters = parameters
        self.body = body

    def eval(self, env):
        return LambdaProcedure(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


# ---------------------------------------------------------------------------
# Built-in environment
# ---------------------------------------------------------------------------

def _max(*args):
    return max(args)


def _min(*args):
    return min(args)


def _make_global_env():
    env = {}

    def prim(name, fn, arity):
        env[name] = PrimitiveProcedure(name, fn, arity)

    prim("add", operator.add, 2)
    prim("sub", operator.sub, 2)
    prim("mul", operator.mul, 2)
    prim("truediv", operator.truediv, 2)
    prim("floordiv", operator.floordiv, 2)
    prim("mod", operator.mod, 2)
    prim("pow", operator.pow, 2)
    prim("abs", abs, 1)
    prim("max", _max, None)
    prim("min", _min, None)
    prim("int", int, 1)
    prim("float", float, 1)
    return env


global_env = _make_global_env()
