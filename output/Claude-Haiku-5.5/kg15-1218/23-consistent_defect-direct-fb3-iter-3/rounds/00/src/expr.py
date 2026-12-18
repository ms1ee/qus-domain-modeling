"""Expression AST, runtime values, evaluation and built-in functions."""

import operator as _operator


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


class Expr:
    """Base class of all expression nodes."""

    def eval(self, env):
        raise NotImplementedError


def _checked_eval(expr, env):
    """Evaluate an expression and make sure it produced a value."""
    value = expr.eval(env)
    if value is None:
        if isinstance(expr, Name):
            raise NameError(f"name '{expr.string}' is not defined")
        raise NameError(f"undefined value in {expr!r}")
    return value


def _apply(fn, args, env):
    """Apply a runtime function value to already-evaluated arguments."""
    if isinstance(fn, (LambdaFunction, PrimitiveFunction)):
        return fn.apply(args, env)
    raise TypeError(f"Invalid arguments: {fn} is not a function")


class Literal(Expr):
    """A numeric literal."""

    def __init__(self, value):
        self.value = value

    def eval(self, env):
        return Number(self.value)

    def __repr__(self):
        return f"Literal({self.value!r})"


class Name(Expr):
    """A name (variable or function name)."""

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
        fn = _checked_eval(self.operator, env)
        args = [_checked_eval(operand, env) for operand in self.operands]
        return _apply(fn, args, env)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression: fn [params]: body."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


class LambdaFunction(Value):
    """A user-defined function value.

    Scoping: when called, the body is evaluated in a copy of the caller's
    environment (dynamic scoping). The bindings captured when the lambda was
    created are layered on top of that, so closures keep the variables they
    captured, and the parameters are bound last.
    """

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = dict(env)

    def apply(self, args, caller_env):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: {self} expects {len(self.parameters)} "
                f"argument(s) but got {len(args)}"
            )
        new_env = dict(caller_env)
        new_env.update(self.env)
        new_env.update(zip(self.parameters, args))
        return _checked_eval(self.body, new_env)

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


class PrimitiveFunction(Value):
    """A built-in function value.

    func is called as func(name, args) where args is a list of Values and
    must return a Value.
    """

    def __init__(self, name, func, min_args, max_args=None):
        self.name = name
        self.func = func
        self.min_args = min_args
        self.max_args = max_args

    def apply(self, args, caller_env):
        count = len(args)
        if count < self.min_args or (self.max_args is not None and count > self.max_args):
            expected = str(self.min_args) if self.min_args == self.max_args else (
                f"at least {self.min_args}" if self.max_args is None
                else f"{self.min_args} to {self.max_args}"
            )
            raise TypeError(
                f"Invalid arguments: {self.name} expects {expected} argument(s) "
                f"but got {count}"
            )
        return self.func(self.name, args)

    def __str__(self):
        return f"<built-in function {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r})"


def _numeric_args(name, args):
    values = []
    for arg in args:
        if not isinstance(arg, Number):
            raise TypeError(
                f"Invalid arguments: {name} expects numeric arguments, got {arg}"
            )
        values.append(arg.value)
    return values


def _binary(name, pyop):
    def func(fname, args):
        x, y = _numeric_args(fname, args)
        try:
            result = pyop(x, y)
        except TypeError as exc:
            raise TypeError(f"Invalid arguments: {fname} ({exc})") from exc
        return Number(result)
    return PrimitiveFunction(name, func, 2, 2)


def _unary(name, pyop):
    def func(fname, args):
        (x,) = _numeric_args(fname, args)
        try:
            result = pyop(x)
        except (TypeError, ValueError, OverflowError) as exc:
            raise TypeError(f"Invalid arguments: {fname} ({exc})") from exc
        return Number(result)
    return PrimitiveFunction(name, func, 1, 1)


def _variadic(name, pyop):
    def func(fname, args):
        values = _numeric_args(fname, args)
        return Number(pyop(values))
    return PrimitiveFunction(name, func, 1, None)


global_env = {
    'add': _binary('add', _operator.add),
    'sub': _binary('sub', _operator.sub),
    'mul': _binary('mul', _operator.mul),
    'truediv': _binary('truediv', _operator.truediv),
    'floordiv': _binary('floordiv', _operator.floordiv),
    'mod': _binary('mod', _operator.mod),
    'pow': _binary('pow', _operator.pow),
    'abs': _unary('abs', abs),
    'max': _variadic('max', max),
    'min': _variadic('min', min),
    'int': _unary('int', int),
    'float': _unary('float', float),
}
