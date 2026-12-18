"""Expression tree, values and evaluation for PyCombinator."""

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


class PrimitiveFunction(Value):
    """A built-in function implemented in Python."""

    def __init__(self, name, fn, min_args, max_args):
        self.name = name
        self.fn = fn
        self.min_args = min_args
        self.max_args = max_args

    def apply(self, args):
        n = len(args)
        if n < self.min_args or (self.max_args is not None and n > self.max_args):
            if self.max_args is None:
                expect = f"at least {self.min_args}"
            elif self.min_args == self.max_args:
                expect = f"{self.min_args}"
            else:
                expect = f"{self.min_args} to {self.max_args}"
            raise TypeError(
                f"Invalid arguments: '{self.name}' expects {expect} argument(s), got {n}"
            )
        for a in args:
            if not isinstance(a, Number):
                raise TypeError(
                    f"Invalid arguments: '{self.name}' expects numeric arguments, "
                    f"got {type_name(a)}"
                )
        result = self.fn(*[a.value for a in args])
        return Number(result)

    def __str__(self):
        return f"<builtin {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r})"


class LambdaFunction(Value):
    """A user-defined function: parameters, body and captured environment."""

    def __init__(self, parameters, body, env):
        self.parameters = parameters
        self.body = body
        self.env = env

    @property
    def arity(self):
        return len(self.parameters)

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} argument(s), "
                f"got {len(args)}"
            )
        new_env = self.env.copy()
        for name, value in zip(self.parameters, args):
            new_env[name] = value
        return self.body.eval(new_env)

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


def type_name(value):
    """Return a human-readable (Chinese) type name of a runtime value."""
    if isinstance(value, Number):
        return "数值"
    if isinstance(value, PrimitiveFunction):
        return "内置函数"
    if isinstance(value, LambdaFunction):
        return "Lambda函数"
    return type(value).__name__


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
    """A variable or built-in function name."""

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
        self.operands = list(operands)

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
        if isinstance(fn, (PrimitiveFunction, LambdaFunction)):
            return fn.apply(args)
        raise TypeError(f"Invalid arguments: {type_name(fn)} is not callable")

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression; evaluates to a closure over the current env."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def undefined_name(expr, env, bound=frozenset()):
    """Return the first name used in expr that is neither bound nor in env.

    Returns None if every name is defined.
    """
    if isinstance(expr, Name):
        if expr.string in bound or expr.string in env:
            return None
        return expr.string
    if isinstance(expr, CallExpr):
        for sub in [expr.operator, *expr.operands]:
            missing = undefined_name(sub, env, bound)
            if missing is not None:
                return missing
        return None
    if isinstance(expr, LambdaExpr):
        return undefined_name(expr.body, env, bound | frozenset(expr.parameters))
    return None


def _num(value):
    return Number(value)


def _make_builtins():
    P = PrimitiveFunction
    builtins = [
        P("add", lambda *a: sum(a), 0, None),
        P("mul", lambda *a: math.prod(a), 0, None),
        P("sub", lambda a, b: a - b, 2, 2),
        P("div", lambda a, b: a / b, 2, 2),
        P("mod", lambda a, b: a % b, 2, 2),
        P("pow", lambda a, b: a ** b, 2, 2),
        P("neg", lambda a: -a, 1, 1),
        P("abs", lambda a: abs(a), 1, 1),
        P("max", lambda *a: max(a), 1, None),
        P("min", lambda *a: min(a), 1, None),
        P("floor", lambda a: math.floor(a), 1, 1),
        P("ceil", lambda a: math.ceil(a), 1, 1),
        P("int", lambda a: int(a), 1, 1),
        P("float", lambda a: float(a), 1, 1),
    ]
    return {fn.name: fn for fn in builtins}


global_env = _make_builtins()
