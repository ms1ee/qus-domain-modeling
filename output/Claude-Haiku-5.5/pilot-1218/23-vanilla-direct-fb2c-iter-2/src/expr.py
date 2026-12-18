import functools
import operator as _operator


def _type_name(value):
    """Return a human-readable type name for a runtime value."""
    if isinstance(value, Number):
        return "number"
    if isinstance(value, Procedure):
        return "function"
    return type(value).__name__


def evaluate(expr, env):
    """Evaluate an expression and make sure it produced a value.

    Expr.eval returns None for undefined names; this helper turns that
    situation into a NameError with a meaningful message.
    """
    value = expr.eval(env)
    if value is None:
        if isinstance(expr, Name):
            raise NameError(f"name '{expr.string}' is not defined")
        raise NameError("undefined value")
    return value


class Expr:
    """Base class of all expressions."""

    def eval(self, env):
        raise NotImplementedError


class Literal(Expr):
    def __init__(self, value):
        self.value = value

    def eval(self, env):
        return Number(self.value)

    def __repr__(self):
        return f"Literal({self.value!r})"


class Name(Expr):
    def __init__(self, string):
        self.string = string

    def eval(self, env):
        return env.get(self.string)

    def __repr__(self):
        return f"Name({self.string!r})"


class CallExpr(Expr):
    def __init__(self, operator, operands):
        self.operator = operator
        self.operands = list(operands)

    def eval(self, env):
        procedure = evaluate(self.operator, env)
        args = [evaluate(operand, env) for operand in self.operands]
        if not isinstance(procedure, Procedure):
            raise TypeError(
                f"Invalid arguments: '{_type_name(procedure)}' value is not callable"
            )
        return procedure.apply(args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaProcedure(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


class Number:
    """A numeric value."""

    def __init__(self, value):
        self.value = value

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"


class Procedure:
    """Base class for callable values."""

    def apply(self, args):
        raise NotImplementedError


class PrimitiveProcedure(Procedure):
    """A built-in function implemented in Python.

    fn receives the list of argument Values and returns a Value.
    """

    def __init__(self, name, fn):
        self.name = name
        self.fn = fn

    def apply(self, args):
        return self.fn(args)

    def __str__(self):
        return f"<built-in function {self.name}>"

    def __repr__(self):
        return f"PrimitiveProcedure({self.name!r})"


class LambdaProcedure(Procedure):
    """A user-defined function closing over its defining environment."""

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
        new_env = self.env.copy()
        new_env.update(zip(self.parameters, args))
        return evaluate(self.body, new_env)

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaProcedure({self.parameters!r}, {self.body!r})"


def _check_numbers(name, args, count=None, minimum=0):
    """Validate arguments of a built-in function and return their Python values."""
    if count is not None and len(args) != count:
        raise TypeError(
            f"Invalid arguments: {name} expects {count} argument(s), got {len(args)}"
        )
    if len(args) < minimum:
        raise TypeError(
            f"Invalid arguments: {name} expects at least {minimum} argument(s), "
            f"got {len(args)}"
        )
    values = []
    for index, arg in enumerate(args, start=1):
        if not isinstance(arg, Number):
            raise TypeError(
                f"Invalid arguments: {name} expects number arguments, "
                f"but argument {index} is {_type_name(arg)}"
            )
        values.append(arg.value)
    return values


def _binary(name, op):
    def apply_op(args):
        a, b = _check_numbers(name, args, count=2)
        return Number(op(a, b))
    return PrimitiveProcedure(name, apply_op)


def _unary(name, fn):
    def apply_op(args):
        (a,) = _check_numbers(name, args, count=1)
        return Number(fn(a))
    return PrimitiveProcedure(name, apply_op)


def _variadic(name, fn, minimum):
    def apply_op(args):
        values = _check_numbers(name, args, minimum=minimum)
        return Number(fn(values))
    return PrimitiveProcedure(name, apply_op)


global_env = {}
for _proc in [
    _variadic("add", lambda vals: sum(vals), 0),
    _variadic("mul", lambda vals: functools.reduce(_operator.mul, vals, 1), 0),
    _binary("sub", _operator.sub),
    _binary("truediv", _operator.truediv),
    _binary("floordiv", _operator.floordiv),
    _binary("mod", _operator.mod),
    _binary("pow", _operator.pow),
    _unary("abs", abs),
    _variadic("max", max, 1),
    _variadic("min", min, 1),
    _unary("int", int),
    _unary("float", float),
]:
    global_env[_proc.name] = _proc
