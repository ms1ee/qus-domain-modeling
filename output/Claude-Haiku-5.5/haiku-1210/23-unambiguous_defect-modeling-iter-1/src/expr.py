"""Expression tree, values, and evaluation for PyCombinator."""

import math


class Value:
    """Base class of all runtime values."""

    type_name = "value"

    def apply(self, args):
        raise TypeError(f"Invalid arguments: {self} is not callable")

    def __repr__(self):
        return f"{self.__class__.__name__}({str(self)!r})"


class Number(Value):
    """A numeric value."""

    type_name = "number"

    def __init__(self, value):
        self.value = value

    def apply(self, args):
        raise TypeError(f"Invalid arguments: number {self.value} is not callable")

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"


class LambdaFunction(Value):
    """A user-defined function with a captured environment (closure)."""

    type_name = "function"

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = dict(env)

    @property
    def parameter_count(self):
        return len(self.parameters)

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} argument(s) "
                f"but got {len(args)}"
            )
        new_env = self.env.copy()
        new_env.update(zip(self.parameters, args))
        return _eval_checked(self.body, new_env)

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"


class Primitive(Value):
    """A built-in function implemented in Python."""

    type_name = "primitive"

    def __init__(self, name, func, arity):
        self.name = name
        self.func = func
        self.arity = arity  # -1 means variadic

    @property
    def functionName(self):
        return self.name

    def apply(self, args):
        if self.arity >= 0 and len(args) != self.arity:
            raise TypeError(
                f"Invalid arguments: {self.name} expects {self.arity} argument(s) "
                f"but got {len(args)}"
            )
        for a in args:
            if not isinstance(a, Number):
                raise TypeError(
                    f"Invalid arguments: {self.name} expects numeric arguments "
                    f"but got {a.type_name}"
                )
        result = self.func(*[a.value for a in args])
        return Number(result)

    def __str__(self):
        return f"<primitive {self.name}>"


class Expr:
    """Base class of expression tree nodes."""

    def eval(self, env):
        raise NotImplementedError

    def __repr__(self):
        return f"{self.__class__.__name__}()"


def _undefined_message(expr):
    if isinstance(expr, Name):
        return f"name '{expr.string}' is not defined"
    return "expression refers to an undefined name"


def _eval_checked(expr, env):
    value = expr.eval(env)
    if value is None:
        raise NameError(_undefined_message(expr))
    return value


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
        fn = _eval_checked(self.operator, env)
        args = [_eval_checked(o, env) for o in self.operands]
        return fn.apply(args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _sub(*xs):
    if not xs:
        raise TypeError("Invalid arguments: sub expects at least one argument")
    if len(xs) == 1:
        return -xs[0]
    result = xs[0]
    for x in xs[1:]:
        result -= x
    return result


def _add(*xs):
    return sum(xs)


def _mul(*xs):
    return math.prod(xs)


def _div(a, b):
    return a / b


def _mod(a, b):
    return a % b


def _pow(a, b):
    result = a ** b
    if isinstance(result, complex):
        raise ValueError("result is not a real number")
    return result


def _max(*xs):
    if not xs:
        raise TypeError("Invalid arguments: max expects at least one argument")
    return max(xs)


def _min(*xs):
    if not xs:
        raise TypeError("Invalid arguments: min expects at least one argument")
    return min(xs)


def _abs(x):
    return abs(x)


def _round(x):
    return round(x)


def _floor(x):
    return math.floor(x)


def _ceil(x):
    return math.ceil(x)


def _sqrt(x):
    if x < 0:
        raise ValueError("math domain error")
    return math.sqrt(x)


def _int(x):
    return int(x)


def _float(x):
    return float(x)


global_env = {}


def _register(names, func, arity):
    for name in names:
        global_env[name] = Primitive(name, func, arity)


_register(("add", "+"), _add, -1)
_register(("sub", "-"), _sub, -1)
_register(("mul", "*"), _mul, -1)
_register(("div", "/"), _div, 2)
_register(("mod", "%"), _mod, 2)
_register(("pow",), _pow, 2)
_register(("max",), _max, -1)
_register(("min",), _min, -1)
_register(("abs",), _abs, 1)
_register(("round",), _round, 1)
_register(("floor",), _floor, 1)
_register(("ceil",), _ceil, 1)
_register(("sqrt",), _sqrt, 1)
_register(("int",), _int, 1)
_register(("float",), _float, 1)
