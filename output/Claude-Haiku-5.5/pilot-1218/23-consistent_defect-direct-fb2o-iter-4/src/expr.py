"""Abstract syntax tree nodes, runtime values and the evaluator."""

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
    """A user-defined function created by a lambda expression."""

    def __init__(self, parameters, body, env):
        self.parameters = parameters
        self.body = body
        self.env = env

    def apply(self, args, caller_env):
        """Apply the function. The body is evaluated in the caller's environment,
        extended with the captured defining environment and the bound parameters."""
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} argument(s), "
                f"got {len(args)}"
            )
        frame = dict(caller_env)
        frame.update(self.env)
        frame.update(zip(self.parameters, args))
        return self.body.eval(frame)

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


class PrimitiveFunction(Value):
    """A built-in function implemented in Python."""

    def __init__(self, name, fn):
        self.name = name
        self.fn = fn

    def apply(self, args):
        return self.fn(args)

    def __str__(self):
        return f"<built-in function {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r})"


def _type_name(value):
    if isinstance(value, Number):
        return "number"
    return "function"


def _check(name, args, count=None, minimum=1):
    """Validate arguments of a primitive and return their raw Python values."""
    if count is not None and len(args) != count:
        raise TypeError(
            f"Invalid arguments: {name} expects {count} argument(s), got {len(args)}"
        )
    if len(args) < minimum:
        raise TypeError(
            f"Invalid arguments: {name} expects at least {minimum} argument(s), "
            f"got {len(args)}"
        )
    for arg in args:
        if not isinstance(arg, Number):
            raise TypeError(
                f"Invalid arguments: {name} expects numbers, got {_type_name(arg)}"
            )
    return [arg.value for arg in args]


def _make_binary(name, op):
    def fn(args):
        a, b = _check(name, args, count=2)
        return Number(op(a, b))

    return fn


def _prim_abs(args):
    (a,) = _check("abs", args, count=1)
    return Number(abs(a))


def _prim_max(args):
    return Number(max(_check("max", args, minimum=1)))


def _prim_min(args):
    return Number(min(_check("min", args, minimum=1)))


def _prim_int(args):
    (a,) = _check("int", args, count=1)
    return Number(int(a))


def _prim_float(args):
    (a,) = _check("float", args, count=1)
    return Number(float(a))


_BUILTINS = {
    "add": _make_binary("add", operator.add),
    "sub": _make_binary("sub", operator.sub),
    "mul": _make_binary("mul", operator.mul),
    "truediv": _make_binary("truediv", operator.truediv),
    "floordiv": _make_binary("floordiv", operator.floordiv),
    "mod": _make_binary("mod", operator.mod),
    "pow": _make_binary("pow", operator.pow),
    "abs": _prim_abs,
    "max": _prim_max,
    "min": _prim_min,
    "int": _prim_int,
    "float": _prim_float,
}

global_env = {name: PrimitiveFunction(name, fn) for name, fn in _BUILTINS.items()}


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
        func = self.operator.eval(env)
        if func is None:
            raise NameError(f"Undefined name: {self.operator!r}")
        args = []
        for operand in self.operands:
            value = operand.eval(env)
            if value is None:
                raise NameError(f"Undefined name: {operand!r}")
            args.append(value)
        if isinstance(func, PrimitiveFunction):
            return func.apply(args)
        if isinstance(func, LambdaFunction):
            return func.apply(args, env)
        raise TypeError(f"Invalid arguments: {_type_name(func)} is not callable")

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression: fn [parameters]: body."""

    def __init__(self, parameters, body):
        self.parameters = parameters
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"
