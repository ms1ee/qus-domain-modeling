"""Expression AST nodes, runtime values, and built-in functions for PyCombinator."""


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


class PrimitiveFunction(Value):
    """A built-in function implemented in Python.

    fn receives a list of Values and returns a Value.
    """

    def __init__(self, name, fn):
        self.name = name
        self.fn = fn

    def apply(self, args):
        return self.fn(args)

    def __str__(self):
        return f"<built-in function {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r})"


class LambdaFunction(Value):
    """A user-defined function together with its captured environment (closure)."""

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
        frame = self.env.copy()
        frame.update(zip(self.parameters, args))
        return _check(self.body.eval(frame), self.body)

    def __str__(self):
        return f"<lambda ({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


def _check(value, expr):
    """Raise NameError if evaluation produced no value (undefined name)."""
    if value is None:
        if isinstance(expr, Name):
            raise NameError(f"name '{expr.string}' is not defined")
        raise NameError("undefined name")
    return value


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
    """A name (variable or built-in function)."""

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
        self.operands = list(operands)

    def eval(self, env):
        proc = _check(self.operator.eval(env), self.operator)
        args = [_check(operand.eval(env), operand) for operand in self.operands]
        if isinstance(proc, (PrimitiveFunction, LambdaFunction)):
            return proc.apply(args)
        raise TypeError(f"Type mismatch: '{proc}' is not a function")

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression creating a closure."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(list(self.parameters), self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _type_name(value):
    if isinstance(value, Number):
        return "number"
    if isinstance(value, (PrimitiveFunction, LambdaFunction)):
        return "function"
    return type(value).__name__


def _describe_arity(low, high):
    if high is None:
        return f"at least {low}"
    if low == high:
        return f"exactly {low}"
    return f"{low} to {high}"


def _values(name, args, low, high=None):
    """Validate arguments of a built-in and return their Python numbers."""
    count = len(args)
    if count < low or (high is not None and count > high):
        raise TypeError(
            f"Invalid arguments for '{name}': expected {_describe_arity(low, high)} "
            f"argument(s), got {count}"
        )
    for arg in args:
        if not isinstance(arg, Number):
            raise TypeError(
                f"Invalid arguments for '{name}': expected number, "
                f"got {_type_name(arg)}"
            )
    return [arg.value for arg in args]


def _make_add(name):
    def _add(args):
        return Number(sum(_values(name, args, 0)))
    return _add


def _make_sub(name):
    def _sub(args):
        vals = _values(name, args, 1)
        if len(vals) == 1:
            return Number(-vals[0])
        result = vals[0]
        for v in vals[1:]:
            result -= v
        return Number(result)
    return _sub


def _make_mul(name):
    def _mul(args):
        result = 1
        for v in _values(name, args, 0):
            result *= v
        return Number(result)
    return _mul


def _make_div(name):
    def _div(args):
        vals = _values(name, args, 2)
        result = vals[0]
        for v in vals[1:]:
            if isinstance(result, int) and isinstance(v, int) and v != 0 \
                    and result % v == 0:
                result = result // v
            else:
                result = result / v
        return Number(result)
    return _div


def _make_floordiv(name):
    def _floordiv(args):
        vals = _values(name, args, 2)
        result = vals[0]
        for v in vals[1:]:
            result = result // v
        return Number(result)
    return _floordiv


def _make_mod(name):
    def _mod(args):
        vals = _values(name, args, 2, 2)
        return Number(vals[0] % vals[1])
    return _mod


def _make_pow(name):
    def _pow(args):
        vals = _values(name, args, 2, 2)
        return Number(vals[0] ** vals[1])
    return _pow


def _max(args):
    return Number(max(_values("max", args, 1)))


def _min(args):
    return Number(min(_values("min", args, 1)))


def _abs(args):
    return Number(abs(_values("abs", args, 1, 1)[0]))


def _round(args):
    vals = _values("round", args, 1, 2)
    if len(vals) == 1:
        return Number(round(vals[0]))
    ndigits = vals[1]
    if not isinstance(ndigits, int):
        raise TypeError("Invalid arguments for 'round': digits must be an integer")
    return Number(round(vals[0], ndigits))


def _int(args):
    return Number(int(_values("int", args, 1, 1)[0]))


def _float(args):
    return Number(float(_values("float", args, 1, 1)[0]))


_BUILTINS = []
for _names, _fn in [
    (("+", "add", "plus"), _make_add("add")),
    (("-", "sub", "subtract", "minus"), _make_sub("sub")),
    (("*", "mul", "mult", "multiply", "times", "prod", "product"), _make_mul("mul")),
    (("/", "div", "divide", "truediv", "true_div"), _make_div("div")),
    (("//", "floordiv", "quotient"), _make_floordiv("floordiv")),
    (("%", "mod", "modulo"), _make_mod("mod")),
    (("**", "pow", "expt", "power"), _make_pow("pow")),
    (("max",), _max),
    (("min",), _min),
    (("abs",), _abs),
    (("round",), _round),
    (("int",), _int),
    (("float",), _float),
]:
    for _n in _names:
        _BUILTINS.append((_n, _fn))

global_env = {name: PrimitiveFunction(name, fn) for name, fn in _BUILTINS}
