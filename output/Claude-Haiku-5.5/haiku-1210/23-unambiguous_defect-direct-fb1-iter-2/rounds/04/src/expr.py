"""Abstract syntax tree, value types, evaluation and built-in functions."""

import math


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

    def __eq__(self, other):
        if isinstance(other, Number):
            return self.value == other.value
        return NotImplemented

    def __hash__(self):
        return hash(("Number", self.value))


def _type_name(value):
    if isinstance(value, Number):
        return "number"
    if isinstance(value, (PrimitiveFunction, LambdaFunction)):
        return "function"
    return type(value).__name__


class PrimitiveFunction(Value):
    """A built-in function operating on numbers."""

    def __init__(self, name, fn, min_args, max_args=None):
        self.name = name
        self.fn = fn
        self.min_args = min_args
        self.max_args = max_args

    def apply(self, args):
        count = len(args)
        if count < self.min_args or (
            self.max_args is not None and count > self.max_args
        ):
            if self.max_args is None:
                expected = f"at least {self.min_args}"
            elif self.min_args == self.max_args:
                expected = f"{self.min_args}"
            else:
                expected = f"{self.min_args} to {self.max_args}"
            raise TypeError(
                f"Invalid arguments: {self.name} expects {expected} "
                f"argument(s), got {count}"
            )
        values = []
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: {self.name} expects numbers, "
                    f"got {_type_name(arg)}"
                )
            values.append(arg.value)
        return Number(self.fn(*values))

    def __str__(self):
        return f"<built-in function {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r})"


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
        env = self.env.copy()
        env.update(zip(self.parameters, args))
        return self.body.eval(env)

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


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

    def __eq__(self, other):
        if isinstance(other, Literal):
            return self.value == other.value
        return NotImplemented

    def __hash__(self):
        return hash(("Literal", self.value))


class Name(Expr):
    """A variable or function name. Evaluates to None if undefined."""

    def __init__(self, string):
        self.string = string

    def eval(self, env):
        return env.get(self.string)

    def __repr__(self):
        return f"Name({self.string!r})"

    def __eq__(self, other):
        if isinstance(other, Name):
            return self.string == other.string
        return NotImplemented

    def __hash__(self):
        return hash(("Name", self.string))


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
        if not isinstance(fn, (PrimitiveFunction, LambdaFunction)):
            raise TypeError(
                f"Invalid arguments: {_type_name(fn)} value is not callable"
            )
        return fn.apply(args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"

    def __eq__(self, other):
        if isinstance(other, CallExpr):
            return (
                self.operator == other.operator
                and list(self.operands) == list(other.operands)
            )
        return NotImplemented

    def __hash__(self):
        return hash(("CallExpr", repr(self)))


class LambdaExpr(Expr):
    """A lambda expression creating a closure."""

    def __init__(self, parameters, body):
        self.parameters = parameters
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"

    def __eq__(self, other):
        if isinstance(other, LambdaExpr):
            return (
                list(self.parameters) == list(other.parameters)
                and self.body == other.body
            )
        return NotImplemented

    def __hash__(self):
        return hash(("LambdaExpr", repr(self)))


def find_undefined_name(expr, env, bound=frozenset()):
    """Return the first name used in expr that is neither defined in env
    nor bound by an enclosing lambda, or None if there is none."""
    if isinstance(expr, Name):
        if expr.string in env or expr.string in bound:
            return None
        return expr.string
    if isinstance(expr, CallExpr):
        result = find_undefined_name(expr.operator, env, bound)
        if result is not None:
            return result
        for operand in expr.operands:
            result = find_undefined_name(operand, env, bound)
            if result is not None:
                return result
        return None
    if isinstance(expr, LambdaExpr):
        return find_undefined_name(
            expr.body, env, bound | frozenset(expr.parameters)
        )
    return None


def _sub(first, *rest):
    if not rest:
        return -first
    result = first
    for x in rest:
        result -= x
    return result


def _pow(base, exponent):
    result = base ** exponent
    if isinstance(result, complex):
        raise ValueError("math domain error: result is not real")
    return result


global_env = {
    "add": PrimitiveFunction("add", lambda *xs: sum(xs), 0),
    "sub": PrimitiveFunction("sub", _sub, 1),
    "mul": PrimitiveFunction("mul", lambda *xs: math.prod(xs), 0),
    "div": PrimitiveFunction("div", lambda a, b: a / b, 2, 2),
    "mod": PrimitiveFunction("mod", lambda a, b: a % b, 2, 2),
    "pow": PrimitiveFunction("pow", _pow, 2, 2),
    "max": PrimitiveFunction("max", lambda *xs: max(xs), 1),
    "min": PrimitiveFunction("min", lambda *xs: min(xs), 1),
    "abs": PrimitiveFunction("abs", abs, 1, 1),
    "floor": PrimitiveFunction("floor", math.floor, 1, 1),
    "ceil": PrimitiveFunction("ceil", math.ceil, 1, 1),
    "round": PrimitiveFunction("round", round, 1, 1),
    "sqrt": PrimitiveFunction("sqrt", math.sqrt, 1, 1),
    "int": PrimitiveFunction("int", int, 1, 1),
    "float": PrimitiveFunction("float", float, 1, 1),
}
