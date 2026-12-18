"""Abstract syntax tree, runtime values and evaluation for PyCombinator."""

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


def _lambda_text(parameters, body):
    params = ", ".join(parameters)
    head = f"lambda {params}" if params else "lambda"
    return f"{head}: {body}"


class LambdaFunction(Value):
    """A user-defined function together with its captured environment."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def __str__(self):
        return _lambda_text(self.parameters, self.body)

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


def _is_plain_number(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


class PrimitiveFunction(Value):
    """A built-in function implemented in Python."""

    def __init__(self, name, fn, min_args, max_args=None):
        self.name = name
        self.fn = fn
        self.min_args = min_args
        self.max_args = max_args

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r})"

    def apply(self, args):
        if self.max_args is None:
            expected = f"at least {self.min_args}"
        elif self.min_args == self.max_args:
            expected = str(self.min_args)
        else:
            expected = f"{self.min_args} to {self.max_args}"
        if len(args) < self.min_args or (
                self.max_args is not None and len(args) > self.max_args):
            raise TypeError(
                f"Invalid arguments: '{self.name}' takes {expected} "
                f"argument(s), got {len(args)}")
        raw = []
        for arg in args:
            if isinstance(arg, Number):
                raw.append(arg.value)
            elif _is_plain_number(arg):
                raw.append(arg)
            else:
                raise TypeError(
                    f"Invalid arguments: '{self.name}' expects numbers, "
                    f"got {type(arg).__name__}")
        result = self.fn(*raw)
        return Number(result)


def apply_procedure(fn, args):
    """Call a function value with already evaluated arguments."""
    if isinstance(fn, PrimitiveFunction):
        return fn.apply(args)
    if isinstance(fn, LambdaFunction):
        if len(args) != len(fn.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(fn.parameters)} "
                f"argument(s), got {len(args)}")
        new_env = fn.env.copy()
        new_env.update(zip(fn.parameters, args))
        return fn.body.eval(new_env)
    raise TypeError(f"Invalid arguments: '{fn}' is not a function")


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

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return f"Literal({self.value!r})"


class Name(Expr):
    """A variable or built-in function name."""

    def __init__(self, string):
        self.string = string

    def eval(self, env):
        return env.get(self.string)

    def __str__(self):
        return self.string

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
        return apply_procedure(fn, args)

    def __str__(self):
        op = str(self.operator)
        if isinstance(self.operator, LambdaExpr):
            op = f"({op})"
        return f"{op}({', '.join(str(o) for o in self.operands)})"

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression; evaluating it creates a closure."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __str__(self):
        return _lambda_text(self.parameters, self.body)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _mul(*xs):
    return math.prod(xs)


def _to_int(x):
    return int(x)


def _to_float(x):
    return float(x)


global_env = {}
for _name, _fn, _lo, _hi in [
    ("add", lambda *xs: sum(xs), 0, None),
    ("sub", lambda a, b: a - b, 2, 2),
    ("mul", _mul, 0, None),
    ("truediv", lambda a, b: a / b, 2, 2),
    ("floordiv", lambda a, b: a // b, 2, 2),
    ("mod", lambda a, b: a % b, 2, 2),
    ("pow", lambda a, b: a ** b, 2, 2),
    ("abs", lambda a: abs(a), 1, 1),
    ("max", lambda *xs: max(xs), 1, None),
    ("min", lambda *xs: min(xs), 1, None),
    ("int", _to_int, 1, 1),
    ("float", _to_float, 1, 1),
]:
    global_env[_name] = PrimitiveFunction(_name, _fn, _lo, _hi)


def undefined_names(expr, env):
    """Return the free names of expr that are neither bound nor in env."""
    found = []

    def collect(node, bound):
        if isinstance(node, Name):
            name = node.string
            if name not in bound and name not in env and name not in found:
                found.append(name)
        elif isinstance(node, CallExpr):
            collect(node.operator, bound)
            for operand in node.operands:
                collect(operand, bound)
        elif isinstance(node, LambdaExpr):
            collect(node.body, bound | set(node.parameters))

    collect(expr, frozenset())
    return found
