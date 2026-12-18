"""Expression classes, runtime values and built-in functions."""

import functools
import operator


class Value:
    """Base class for all runtime values."""


class Number(Value):
    """A numeric value."""

    def __init__(self, value):
        self.value = value

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return "Number(%r)" % (self.value,)


def _type_name(v):
    if isinstance(v, Number):
        return "number"
    if isinstance(v, LambdaFunction):
        return "lambda function"
    if isinstance(v, PrimitiveFunction):
        return "primitive function"
    return type(v).__name__


class PrimitiveFunction(Value):
    """A built-in function implemented in Python."""

    def __init__(self, name, fn):
        self.name = name
        self.fn = fn

    def apply(self, args):
        return self.fn(args)

    def __str__(self):
        return "<built-in function %s>" % self.name

    def __repr__(self):
        return "PrimitiveFunction(%r)" % (self.name,)


class LambdaFunction(Value):
    """A user-defined function (closure)."""

    def __init__(self, parameters, body, env):
        self.parameters = parameters
        self.body = body
        self.env = env

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                "Invalid arguments: expected %d argument(s), got %d"
                % (len(self.parameters), len(args))
            )
        new_env = self.env.copy()
        new_env.update(zip(self.parameters, args))
        return eval_checked(self.body, new_env)

    def __str__(self):
        return "<lambda(%s)>" % ", ".join(self.parameters)

    def __repr__(self):
        return "LambdaFunction(%r, %r)" % (self.parameters, self.body)


def eval_checked(expr, env):
    """Evaluate an expression and raise NameError if it yields no value."""
    value = expr.eval(env)
    if value is None:
        if isinstance(expr, Name):
            raise NameError("name '%s' is not defined" % expr.string)
        raise NameError("undefined value in expression")
    return value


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
        return "Literal(%r)" % (self.value,)


class Name(Expr):
    """A variable or function name."""

    def __init__(self, string):
        self.string = string

    def eval(self, env):
        return env.get(self.string)

    def __repr__(self):
        return "Name(%r)" % (self.string,)


class CallExpr(Expr):
    """A function call expression."""

    def __init__(self, operator, operands):
        self.operator = operator
        self.operands = list(operands)

    def eval(self, env):
        fn = eval_checked(self.operator, env)
        args = [eval_checked(o, env) for o in self.operands]
        if not isinstance(fn, (LambdaFunction, PrimitiveFunction)):
            raise TypeError(
                "Invalid arguments: %s is not a function" % _type_name(fn)
            )
        return fn.apply(args)

    def __repr__(self):
        return "CallExpr(%r, %r)" % (self.operator, self.operands)


class LambdaExpr(Expr):
    """A lambda expression that creates a closure."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return "LambdaExpr(%r, %r)" % (self.parameters, self.body)


# ---------------------------------------------------------------------------
# Built-in primitive functions
# ---------------------------------------------------------------------------

def _numbers(args, name):
    values = []
    for a in args:
        if not isinstance(a, Number):
            raise TypeError(
                "Invalid arguments: %s expects numbers, got %s"
                % (name, _type_name(a))
            )
        values.append(a.value)
    return values


def _check_arity(args, name, low, high=None):
    n = len(args)
    if high is None:
        if n < low:
            raise TypeError(
                "Invalid arguments: %s expects at least %d argument(s), got %d"
                % (name, low, n)
            )
    elif not (low <= n <= high):
        raise TypeError(
            "Invalid arguments: %s expects %d argument(s), got %d"
            % (name, low, n)
        )


def _add(args):
    return Number(sum(_numbers(args, "add")))


def _sub(args):
    _check_arity(args, "sub", 2, 2)
    a, b = _numbers(args, "sub")
    return Number(a - b)


def _mul(args):
    values = _numbers(args, "mul")
    return Number(functools.reduce(operator.mul, values, 1))


def _truediv(args):
    _check_arity(args, "truediv", 2, 2)
    a, b = _numbers(args, "truediv")
    if b == 0:
        raise ZeroDivisionError("division by zero")
    return Number(a / b)


def _floordiv(args):
    _check_arity(args, "floordiv", 2, 2)
    a, b = _numbers(args, "floordiv")
    if b == 0:
        raise ZeroDivisionError("division by zero")
    return Number(a // b)


def _mod(args):
    _check_arity(args, "mod", 2, 2)
    a, b = _numbers(args, "mod")
    if b == 0:
        raise ZeroDivisionError("modulo by zero")
    return Number(a % b)


def _pow(args):
    _check_arity(args, "pow", 2, 2)
    a, b = _numbers(args, "pow")
    return Number(a ** b)


def _abs(args):
    _check_arity(args, "abs", 1, 1)
    (a,) = _numbers(args, "abs")
    return Number(abs(a))


def _max(args):
    _check_arity(args, "max", 1)
    return Number(max(_numbers(args, "max")))


def _min(args):
    _check_arity(args, "min", 1)
    return Number(min(_numbers(args, "min")))


def _int(args):
    _check_arity(args, "int", 1, 1)
    (a,) = _numbers(args, "int")
    return Number(int(a))


def _float(args):
    _check_arity(args, "float", 1, 1)
    (a,) = _numbers(args, "float")
    return Number(float(a))


global_env = {
    "add": PrimitiveFunction("add", _add),
    "sub": PrimitiveFunction("sub", _sub),
    "mul": PrimitiveFunction("mul", _mul),
    "truediv": PrimitiveFunction("truediv", _truediv),
    "floordiv": PrimitiveFunction("floordiv", _floordiv),
    "mod": PrimitiveFunction("mod", _mod),
    "pow": PrimitiveFunction("pow", _pow),
    "abs": PrimitiveFunction("abs", _abs),
    "max": PrimitiveFunction("max", _max),
    "min": PrimitiveFunction("min", _min),
    "int": PrimitiveFunction("int", _int),
    "float": PrimitiveFunction("float", _float),
}
