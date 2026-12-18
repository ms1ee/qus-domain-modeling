"""Expressions, runtime values and the evaluator."""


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


def _type_name(v):
    if isinstance(v, Number):
        return "数值"
    if isinstance(v, (PrimitiveProc, LambdaProc)):
        return "函数"
    return type(v).__name__


class PrimitiveProc(Value):
    """A built-in function implemented in Python."""

    def __init__(self, name, fn, min_args, max_args=None):
        self.name = name
        self.fn = fn
        self.min_args = min_args
        self.max_args = max_args

    def apply(self, args):
        n = len(args)
        if n < self.min_args or (self.max_args is not None and n > self.max_args):
            raise TypeError(
                f"Invalid arguments: 内置函数 {self.name} 参数个数错误, 实际 {n} 个"
            )
        values = []
        for a in args:
            if not isinstance(a, Number):
                raise TypeError(
                    f"Invalid arguments: 内置函数 {self.name} 只接受数值参数, "
                    f"实际得到 {_type_name(a)}"
                )
            values.append(a.value)
        return Number(self.fn(values))

    def __repr__(self):
        return f"PrimitiveProc({self.name!r})"


class LambdaProc(Value):
    """A user-defined function (closure)."""

    def __init__(self, parameters, body, env):
        self.parameters = parameters
        self.body = body
        self.env = env

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: 需要 {len(self.parameters)} 个参数, "
                f"实际 {len(args)} 个"
            )
        call_env = self.env.copy()
        call_env.update(zip(self.parameters, args))
        return self.body.eval(call_env)

    def __repr__(self):
        return f"LambdaProc({self.parameters!r}, {self.body!r})"


class Expr:
    """Base class for expressions."""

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
        return env.get(self.string)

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
        if isinstance(fn, (PrimitiveProc, LambdaProc)):
            return fn.apply(args)
        raise TypeError(f"Invalid arguments: {_type_name(fn)} 不可调用")

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression."""

    def __init__(self, parameters, body):
        self.parameters = parameters
        self.body = body

    def eval(self, env):
        return LambdaProc(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _sum(xs):
    total = 0
    for x in xs:
        total += x
    return total


def _product(xs):
    result = 1
    for x in xs:
        result *= x
    return result


def _sub(xs):
    if len(xs) == 1:
        return -xs[0]
    result = xs[0]
    for x in xs[1:]:
        result -= x
    return result


def _truediv(xs):
    return xs[0] / xs[1]


def _floordiv(xs):
    return xs[0] // xs[1]


def _mod(xs):
    return xs[0] % xs[1]


def _pow(xs):
    return xs[0] ** xs[1]


def _abs(xs):
    return abs(xs[0])


def _int(xs):
    return int(xs[0])


def _float(xs):
    return float(xs[0])


global_env = {
    "add": PrimitiveProc("add", _sum, 0),
    "sub": PrimitiveProc("sub", _sub, 1),
    "mul": PrimitiveProc("mul", _product, 0),
    "truediv": PrimitiveProc("truediv", _truediv, 2, 2),
    "floordiv": PrimitiveProc("floordiv", _floordiv, 2, 2),
    "mod": PrimitiveProc("mod", _mod, 2, 2),
    "pow": PrimitiveProc("pow", _pow, 2, 2),
    "abs": PrimitiveProc("abs", _abs, 1, 1),
    "max": PrimitiveProc("max", max, 1),
    "min": PrimitiveProc("min", min, 1),
    "int": PrimitiveProc("int", _int, 1, 1),
    "float": PrimitiveProc("float", _float, 1, 1),
}


def find_undefined_name(expr, env, bound=frozenset()):
    """Return the first name in expr that is neither bound nor in env, else None."""
    if isinstance(expr, Literal):
        return None
    if isinstance(expr, Name):
        if expr.string in bound or expr.string in env:
            return None
        return expr.string
    if isinstance(expr, CallExpr):
        for sub in [expr.operator] + list(expr.operands):
            missing = find_undefined_name(sub, env, bound)
            if missing is not None:
                return missing
        return None
    if isinstance(expr, LambdaExpr):
        return find_undefined_name(expr.body, env, bound | frozenset(expr.parameters))
    return None
