"""Expression classes, runtime values, and built-in functions."""

import functools
import operator

_last_error = None


def set_last_error(message):
    """Record the reason for the most recent evaluation failure."""
    global _last_error
    _last_error = message


def get_last_error():
    """Return the reason recorded for the most recent evaluation failure."""
    return _last_error


class Value:
    """Base class of all runtime values."""


class Number(Value):
    """A numeric value; str(Number) is the Python string of the number."""

    def __init__(self, value):
        self.value = value

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"

    def __eq__(self, other):
        if isinstance(other, Number):
            return self.value == other.value
        if isinstance(other, (int, float)) and not isinstance(other, bool):
            return self.value == other
        return NotImplemented

    def __hash__(self):
        return hash(self.value)


class PrimitiveFunction(Value):
    """A built-in function implemented in Python.

    fn takes a list of Values and returns a Value.
    Instances may also be called directly with Values or plain numbers.
    """

    def __init__(self, name, fn):
        self.name = name
        self.fn = fn

    def __call__(self, *args):
        values = [a if isinstance(a, Value) else Number(a) for a in args]
        return self.fn(values)

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r})"


class LambdaFunction(Value):
    """A user-defined function with a captured environment (closure)."""

    def __init__(self, parameters, body, env):
        self.parameters = parameters
        self.body = body
        self.env = env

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


class Name(Expr):
    """A variable or function name."""

    def __init__(self, string):
        self.string = string

    def eval(self, env):
        if self.string in env:
            return env[self.string]
        set_last_error(f"未定义的名称 '{self.string}'")
        return None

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
            return fn.fn(args)
        if isinstance(fn, LambdaFunction):
            if len(args) != len(fn.parameters):
                raise TypeError(
                    f"Invalid arguments: 函数需要 {len(fn.parameters)} 个参数, "
                    f"实际传入 {len(args)} 个")
            frame = fn.env.copy()
            frame.update(zip(fn.parameters, args))
            return fn.body.eval(frame)
        raise TypeError(f"Invalid arguments: {fn} 不是函数, 无法调用")

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression; evaluating it creates a closure."""

    def __init__(self, parameters, body):
        self.parameters = parameters
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _values(name, args, min_args, max_args):
    """Validate arguments of a built-in function and return Python numbers."""
    if len(args) < min_args or (max_args is not None and len(args) > max_args):
        raise TypeError(
            f"Invalid arguments to {name}: 参数个数不正确 (得到 {len(args)} 个)")
    values = []
    for arg in args:
        if not isinstance(arg, Number):
            raise TypeError(
                f"Invalid arguments to {name}: 需要数值参数, "
                f"实际为 {type(arg).__name__}")
        values.append(arg.value)
    return values


def _primitive(name, fn, min_args, max_args=None):
    """Wrap a function over Python numbers as a PrimitiveFunction."""
    def call(args):
        return Number(fn(_values(name, args, min_args, max_args)))
    return PrimitiveFunction(name, call)


def _sub(values):
    if len(values) == 1:
        return -values[0]
    return functools.reduce(operator.sub, values)


def _round(values):
    if len(values) == 1:
        return round(values[0])
    return round(values[0], int(values[1]))


_add = _primitive("add", lambda v: sum(v), 0)
_sub_fn = _primitive("sub", _sub, 1)
_mul = _primitive("mul", lambda v: functools.reduce(operator.mul, v, 1), 0)
_div = _primitive("div", lambda v: functools.reduce(operator.truediv, v), 2)
_floordiv = _primitive("floordiv", lambda v: functools.reduce(operator.floordiv, v), 2)
_mod = _primitive("mod", lambda v: v[0] % v[1], 2, 2)
_pow = _primitive("pow", lambda v: v[0] ** v[1], 2, 2)
_neg = _primitive("neg", lambda v: -v[0], 1, 1)
_abs = _primitive("abs", lambda v: abs(v[0]), 1, 1)
_max = _primitive("max", lambda v: max(v), 1)
_min = _primitive("min", lambda v: min(v), 1)
_int = _primitive("int", lambda v: int(v[0]), 1, 1)
_float = _primitive("float", lambda v: float(v[0]), 1, 1)
_round_fn = _primitive("round", _round, 1, 2)

global_env = {
    # Operator-symbol names (used as "+(1, 2)" or infix "1 + 2")
    "+": _add,
    "-": _sub_fn,
    "*": _mul,
    "/": _div,
    "//": _floordiv,
    "%": _mod,
    "**": _pow,
    # Named aliases
    "add": _add,
    "sub": _sub_fn,
    "mul": _mul,
    "div": _div,
    "floordiv": _floordiv,
    "mod": _mod,
    "pow": _pow,
    "neg": _neg,
    "abs": _abs,
    "max": _max,
    "min": _min,
    "int": _int,
    "float": _float,
    "round": _round_fn,
    # Word aliases
    "plus": _add,
    "minus": _sub_fn,
    "subtract": _sub_fn,
    "times": _mul,
    "multiply": _mul,
    "divide": _div,
    "quotient": _floordiv,
    "modulo": _mod,
    "power": _pow,
}
