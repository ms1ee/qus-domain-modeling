"""Expressions (AST nodes), runtime values, and the evaluator for PyCombinator."""
import math


# ---------------------------------------------------------------------------
# Values
# ---------------------------------------------------------------------------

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


class Procedure(Value):
    """Base class for callable values."""

    def apply(self, args, env):
        raise NotImplementedError


def _describe_args(args):
    return "(" + ", ".join(str(a) for a in args) + ")"


class PrimitiveProcedure(Procedure):
    """A built-in function operating on Python numbers."""

    def __init__(self, name, fn, min_args, max_args=None):
        self.name = name
        self.fn = fn
        self.min_args = min_args
        self.max_args = max_args

    def apply(self, args, env):
        count_ok = len(args) >= self.min_args and (
            self.max_args is None or len(args) <= self.max_args)
        if not count_ok or not all(isinstance(a, Number) for a in args):
            raise TypeError(
                f"Invalid arguments for '{self.name}': {_describe_args(args)}")
        return Number(self.fn(*[a.value for a in args]))

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveProcedure({self.name!r})"


class LambdaProcedure(Procedure):
    """A user-defined lambda function together with its defining environment."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env  # captured (lexical) environment for closures

    def apply(self, args, env):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: {self} expects {len(self.parameters)} "
                f"argument(s), got {len(args)}")
        # Dynamic scoping: start from the caller's environment; the captured
        # closure bindings and the parameters are layered on top of it.
        new_env = dict(env)
        new_env.update(self.env)
        new_env.update(zip(self.parameters, args))
        result = self.body.eval(new_env)
        if result is None:
            name = self.body.find_undefined(new_env)
            raise NameError(f"Undefined name: '{name}'")
        return result

    def __str__(self):
        return f"<lambda {', '.join(self.parameters)}>"

    def __repr__(self):
        return f"LambdaProcedure({self.parameters!r}, {self.body!r})"


# ---------------------------------------------------------------------------
# Expressions
# ---------------------------------------------------------------------------

class Expr:
    """Base class for all expression (AST) nodes."""

    def eval(self, env):
        raise NotImplementedError

    def find_undefined(self, env):
        """Return the name of the first undefined name in this expression."""
        return None


def _eval_required(expr, env):
    value = expr.eval(env)
    if value is None:
        name = expr.find_undefined(env)
        raise NameError(f"Undefined name: '{name}'")
    return value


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

    def find_undefined(self, env):
        return None if self.string in env else self.string

    def __repr__(self):
        return f"Name({self.string!r})"


class CallExpr(Expr):
    """A call expression: operator applied to zero or more operands."""

    def __init__(self, operator, operands):
        self.operator = operator
        self.operands = list(operands)

    def eval(self, env):
        fn = _eval_required(self.operator, env)
        args = [_eval_required(op, env) for op in self.operands]
        if not isinstance(fn, Procedure):
            raise TypeError(f"'{fn}' is not a function")
        return fn.apply(args, env)

    def find_undefined(self, env):
        for sub in [self.operator] + self.operands:
            name = sub.find_undefined(env)
            if name is not None:
                return name
        return None

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression; evaluates to a closure."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaProcedure(self.parameters, self.body, env)

    def find_undefined(self, env):
        scope = dict(env)
        for p in self.parameters:
            scope[p] = None
        return self.body.find_undefined(scope)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


# ---------------------------------------------------------------------------
# Built-in environment
# ---------------------------------------------------------------------------

def _make_builtins():
    spec = [
        ('add', lambda *xs: sum(xs), 0, None),
        ('sub', lambda a, b: a - b, 2, 2),
        ('mul', lambda *xs: math.prod(xs), 0, None),
        ('truediv', lambda a, b: a / b, 2, 2),
        ('floordiv', lambda a, b: a // b, 2, 2),
        ('mod', lambda a, b: a % b, 2, 2),
        ('pow', lambda a, b: a ** b, 2, 2),
        ('abs', lambda a: abs(a), 1, 1),
        ('max', lambda *xs: max(xs), 1, None),
        ('min', lambda *xs: min(xs), 1, None),
        ('int', lambda a: int(a), 1, 1),
        ('float', lambda a: float(a), 1, 1),
    ]
    return {name: PrimitiveProcedure(name, fn, lo, hi)
            for name, fn, lo, hi in spec}


global_env = _make_builtins()
