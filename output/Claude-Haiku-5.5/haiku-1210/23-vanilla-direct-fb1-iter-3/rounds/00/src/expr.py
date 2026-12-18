"""Expression AST nodes, runtime values, evaluation and built-in functions."""
import operator


class Expr:
    """Base class for expression nodes."""

    def eval(self, env):
        raise NotImplementedError


class Value:
    """Base class for runtime values."""


def _type_name(value):
    if isinstance(value, Number):
        return "number"
    return "function"


class Number(Value):
    """A numeric value."""

    def __init__(self, value):
        self.value = value

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"


class PrimitiveProcedure(Value):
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
        return self.fn(args)

    def __str__(self):
        return f"<built-in function {self.name}>"

    def __repr__(self):
        return f"PrimitiveProcedure({self.name!r})"


class LambdaProcedure(Value):
    """A user-defined function with a closure environment."""

    def __init__(self, parameters, body, env):
        self.parameters = parameters
        self.body = body
        self.env = env

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} argument(s), got {len(args)}"
            )
        env = self.env.copy()
        env.update(zip(self.parameters, args))
        return self.body.eval(env)

    def __str__(self):
        return f"<lambda ({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaProcedure({self.parameters!r}, {self.body!r})"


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
        if self.string in env:
            return env[self.string]
        return None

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
            return None
        args = []
        for operand in self.operands:
            value = operand.eval(env)
            if value is None:
                return None
            args.append(value)
        if isinstance(func, (PrimitiveProcedure, LambdaProcedure)):
            return func.apply(args)
        raise TypeError(f"Invalid arguments: {func!r} is not callable")

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression creating a closure."""

    def __init__(self, parameters, body):
        self.parameters = parameters
        self.body = body

    def eval(self, env):
        return LambdaProcedure(self.parameters, self.body, env.copy())

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def undefined_name(expr, env, bound=frozenset()):
    """Return the first name in expr that is neither bound nor defined in env, or None."""
    if isinstance(expr, Name):
        if expr.string in bound or expr.string in env:
            return None
        return expr.string
    if isinstance(expr, CallExpr):
        for sub in [expr.operator, *expr.operands]:
            result = undefined_name(sub, env, bound)
            if result is not None:
                return result
        return None
    if isinstance(expr, LambdaExpr):
        return undefined_name(expr.body, env, bound | frozenset(expr.parameters))
    return None


def _values(name, args):
    """Extract Python numbers from Number arguments, checking types."""
    result = []
    for arg in args:
        if not isinstance(arg, Number):
            raise TypeError(
                f"Invalid arguments: '{name}' expects numeric arguments, got {_type_name(arg)}"
            )
        result.append(arg.value)
    return result


def _fold(name, op):
    def fn(args):
        values = _values(name, args)
        result = values[0]
        for value in values[1:]:
            result = op(result, value)
        return Number(result)
    return fn


def _unary(name, op):
    def fn(args):
        values = _values(name, args)
        return Number(op(values[0]))
    return fn


def _builtin_all(name, builtin):
    def fn(args):
        values = _values(name, args)
        return Number(builtin(values))
    return fn


_PRIMITIVE_TABLE = [
    ("add", _fold("add", operator.add), 1, None),
    ("sub", _fold("sub", operator.sub), 2, None),
    ("mul", _fold("mul", operator.mul), 1, None),
    ("truediv", _fold("truediv", operator.truediv), 2, None),
    ("floordiv", _fold("floordiv", operator.floordiv), 2, None),
    ("mod", _fold("mod", operator.mod), 2, None),
    ("pow", _fold("pow", operator.pow), 2, 2),
    ("abs", _unary("abs", abs), 1, 1),
    ("max", _builtin_all("max", max), 1, None),
    ("min", _builtin_all("min", min), 1, None),
    ("int", _unary("int", int), 1, 1),
    ("float", _unary("float", float), 1, 1),
]

global_env = {
    _name: PrimitiveProcedure(_name, _fn, _min, _max)
    for _name, _fn, _min, _max in _PRIMITIVE_TABLE
}
