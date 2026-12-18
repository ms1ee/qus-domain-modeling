"""Expression classes, runtime values, and the evaluator for PyCombinator."""

import math


class Value:
    """Base class for runtime values."""


class Number(Value):
    """A numeric value."""

    def __init__(self, value):
        self.value = value

    def __eq__(self, other):
        if isinstance(other, Number):
            return self.value == other.value
        if isinstance(other, (int, float)) and not isinstance(other, bool):
            return self.value == other
        return NotImplemented

    def __hash__(self):
        return hash(self.value)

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

    def __init__(self, name, fn):
        self.name = name
        self.fn = fn

    def apply(self, args):
        return self.fn(args)

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveProcedure({self.name!r})"


class LambdaProcedure(Procedure):
    """A user-defined function with a closure environment."""

    def __init__(self, parameters, body, env):
        self.parameters = parameters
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
        result = self.body.eval(new_env)
        if result is None:
            raise NameError("name is not defined in lambda body")
        return result

    def __str__(self):
        return f"<lambda {', '.join(self.parameters)}>"

    def __repr__(self):
        return f"LambdaProcedure({self.parameters!r}, {self.body!r})"


class Expr:
    """Base class for abstract syntax tree nodes."""

    def eval(self, env):
        raise NotImplementedError


class Literal(Expr):
    """A numeric literal."""

    def __init__(self, value):
        self.value = value

    def eval(self, env):
        return Number(self.value)

    def __eq__(self, other):
        return isinstance(other, Literal) and self.value == other.value

    def __repr__(self):
        return f"Literal({self.value!r})"


class Name(Expr):
    """A variable or function name. Evaluates to None if undefined."""

    def __init__(self, string):
        self.string = string

    def eval(self, env):
        return env.get(self.string)

    def __eq__(self, other):
        return isinstance(other, Name) and self.string == other.string

    def __repr__(self):
        return f"Name({self.string!r})"


def _undefined_error(expr):
    if isinstance(expr, Name):
        return NameError(f"name '{expr.string}' is not defined")
    return NameError("undefined value")


class CallExpr(Expr):
    """A function call expression."""

    def __init__(self, operator, operands):
        self.operator = operator
        self.operands = operands

    def eval(self, env):
        op = self.operator.eval(env)
        if op is None:
            raise _undefined_error(self.operator)
        args = []
        for operand in self.operands:
            value = operand.eval(env)
            if value is None:
                raise _undefined_error(operand)
            args.append(value)
        if not isinstance(op, Procedure):
            raise TypeError(f"Invalid arguments: {op} is not a function")
        return op.apply(args)

    def __eq__(self, other):
        return (
            isinstance(other, CallExpr)
            and self.operator == other.operator
            and self.operands == other.operands
        )

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression: lambda parameters: body."""

    def __init__(self, parameters, body):
        self.parameters = parameters
        self.body = body

    def eval(self, env):
        return LambdaProcedure(self.parameters, self.body, env)

    def __eq__(self, other):
        return (
            isinstance(other, LambdaExpr)
            and self.parameters == other.parameters
            and self.body == other.body
        )

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _check_numbers(name, args, min_count, max_count=None):
    """Validate argument count and types, returning the raw Python numbers."""
    count = len(args)
    if count < min_count or (max_count is not None and count > max_count):
        if max_count is None:
            expected = f"at least {min_count}"
        elif min_count == max_count:
            expected = f"exactly {min_count}"
        else:
            expected = f"between {min_count} and {max_count}"
        raise TypeError(
            f"Invalid arguments for '{name}': expected {expected} argument(s), got {count}"
        )
    for arg in args:
        if not isinstance(arg, Number):
            raise TypeError(
                f"Invalid arguments for '{name}': expected numbers, "
                f"got {type(arg).__name__}"
            )
    return [arg.value for arg in args]


def _make_numeric_primitive(name, fold, min_count, max_count=None):
    def apply_fn(args):
        values = _check_numbers(name, args, min_count, max_count)
        return Number(fold(values))

    return PrimitiveProcedure(name, apply_fn)


def _fold_sub(values):
    if len(values) == 1:
        return -values[0]
    result = values[0]
    for value in values[1:]:
        result = result - value
    return result


def _fold_truediv(values):
    result = values[0]
    for value in values[1:]:
        result = result / value
    return result


def _fold_abs(values):
    return abs(values[0])


def _fold_mod(values):
    return values[0] % values[1]


def _fold_floordiv(values):
    return values[0] // values[1]


def _fold_pow(values):
    return values[0] ** values[1]


def _fold_int(values):
    return int(values[0])


def _fold_float(values):
    return float(values[0])


global_env = {
    "add": _make_numeric_primitive("add", lambda v: sum(v), 0),
    "sub": _make_numeric_primitive("sub", _fold_sub, 1),
    "mul": _make_numeric_primitive("mul", lambda v: math.prod(v), 0),
    "truediv": _make_numeric_primitive("truediv", _fold_truediv, 2),
    "abs": _make_numeric_primitive("abs", _fold_abs, 1, 1),
    "max": _make_numeric_primitive("max", lambda v: max(v), 1),
    "min": _make_numeric_primitive("min", lambda v: min(v), 1),
    "mod": _make_numeric_primitive("mod", _fold_mod, 2, 2),
    "floordiv": _make_numeric_primitive("floordiv", _fold_floordiv, 2, 2),
    "pow": _make_numeric_primitive("pow", _fold_pow, 2, 2),
    "int": _make_numeric_primitive("int", _fold_int, 1, 1),
    "float": _make_numeric_primitive("float", _fold_float, 1, 1),
}
