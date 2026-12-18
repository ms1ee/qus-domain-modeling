"""Expression tree, value types, evaluation and built-in functions."""

import math
import operator


class Value:
    """Base class of all runtime values."""

    type_name = "value"

    def apply(self, args):
        raise TypeError(f"Invalid arguments: '{self}' is not a function")


class Number(Value):
    """A numeric value."""

    type_name = "number"

    def __init__(self, value):
        self.value = value

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"


class LambdaFunction(Value):
    """A user-defined function with a captured environment (closure)."""

    type_name = "lambda"

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} "
                f"argument(s), got {len(args)}"
            )
        frame = self.env.copy()
        frame.update(zip(self.parameters, args))
        result = self.body.eval(frame)
        if result is None:
            raise _undefined_error(self.body)
        return result

    def __str__(self):
        if self.parameters:
            return f"<lambda {', '.join(self.parameters)}>"
        return "<lambda>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


class PrimitiveFunction(Value):
    """A built-in function implemented in Python.

    arity >= 0 means exactly that many arguments; arity == -1 means one or more.
    """

    type_name = "primitive"

    def __init__(self, name, arity, fn):
        self.name = name
        self.arity = arity
        self.fn = fn

    def apply(self, args):
        if self.arity >= 0 and len(args) != self.arity:
            raise TypeError(
                f"Invalid arguments: {self.name} expects {self.arity} "
                f"argument(s), got {len(args)}"
            )
        if self.arity < 0 and not args:
            raise TypeError(
                f"Invalid arguments: {self.name} expects at least one argument"
            )
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: {self.name} expects numbers, "
                    f"got {arg.type_name}"
                )
        raw = [arg.value for arg in args]
        return Number(self.fn(*raw))

    def __str__(self):
        return f"<built-in function {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r}, {self.arity})"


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
    """A name reference. eval returns None if the name is not bound."""

    def __init__(self, string):
        self.string = string

    def eval(self, env):
        return env.get(self.string)

    def __repr__(self):
        return f"Name({self.string!r})"


class CallExpr(Expr):
    """A call expression: operator(operand, ...)."""

    def __init__(self, operator, operands):
        self.operator = operator
        self.operands = list(operands)

    def eval(self, env):
        fn = self.operator.eval(env)
        if fn is None:
            raise _undefined_error(self.operator)
        args = []
        for operand in self.operands:
            value = operand.eval(env)
            if value is None:
                raise _undefined_error(operand)
            args.append(value)
        if not isinstance(fn, Value):
            raise TypeError(f"Invalid arguments: '{fn}' is not a function")
        return fn.apply(args)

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


def _undefined_error(expr):
    if isinstance(expr, Name):
        return NameError(f"Undefined name: {expr.string}")
    return NameError("Undefined value")


def evaluate(expr, env):
    """Evaluate an expression, raising NameError for unbound names."""
    value = expr.eval(env)
    if value is None:
        raise _undefined_error(expr)
    return value


def _safe_floor(x):
    return math.floor(x)


def _safe_ceil(x):
    return math.ceil(x)


def _make_builtins():
    builtins = {}

    def add_primitive(name, arity, fn):
        builtins[name] = PrimitiveFunction(name, arity, fn)

    # Binary arithmetic
    add_primitive("add", 2, operator.add)
    add_primitive("sub", 2, operator.sub)
    add_primitive("mul", 2, operator.mul)
    add_primitive("div", 2, operator.truediv)
    add_primitive("mod", 2, operator.mod)
    add_primitive("pow", 2, operator.pow)

    # Unary arithmetic and conversion
    add_primitive("neg", 1, operator.neg)
    add_primitive("abs", 1, abs)
    add_primitive("sqrt", 1, math.sqrt)
    add_primitive("floor", 1, _safe_floor)
    add_primitive("ceil", 1, _safe_ceil)
    add_primitive("round", 1, lambda x: round(x))
    add_primitive("int", 1, int)
    add_primitive("float", 1, float)

    # Variadic extremum functions
    add_primitive("max", -1, lambda *xs: max(xs))
    add_primitive("min", -1, lambda *xs: min(xs))

    return builtins


global_env = _make_builtins()
global_env["pi"] = Number(math.pi)
global_env["e"] = Number(math.e)
