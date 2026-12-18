"""Expression AST, runtime values, primitive functions and the evaluator."""
import operator as _op


def _type_name(v):
    if v is None:
        return "undefined"
    if isinstance(v, Number):
        return "number"
    if isinstance(v, Procedure):
        return "function"
    return type(v).__name__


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


class Procedure(Value):
    """Base class of callable values."""


class PrimitiveFunction(Procedure):
    """A built-in function operating on numbers."""

    def __init__(self, name, fn, min_args, max_args=None):
        self.name = name
        self.fn = fn
        self.min_args = min_args
        self.max_args = max_args

    def apply(self, args):
        n = len(args)
        if n < self.min_args or (self.max_args is not None and n > self.max_args):
            if self.max_args is None:
                expected = f"at least {self.min_args}"
            elif self.min_args == self.max_args:
                expected = f"{self.min_args}"
            else:
                expected = f"{self.min_args} to {self.max_args}"
            raise TypeError(
                f"Invalid arguments: '{self.name}' expects {expected} argument(s), got {n}"
            )
        for a in args:
            if not isinstance(a, Number):
                raise TypeError(
                    f"Invalid arguments: '{self.name}' expects numbers, got {_type_name(a)}"
                )
        result = self.fn(*[a.value for a in args])
        return Number(result)

    def __str__(self):
        return f"<built-in function {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r})"


class LambdaFunction(Procedure):
    """A user-defined function together with the environment it was created in."""

    def __init__(self, parameters, body, env):
        self.parameters = parameters
        self.body = body
        self.env = env

    def __str__(self):
        if self.parameters:
            return f"<lambda {', '.join(self.parameters)}>"
        return "<lambda>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


def apply_procedure(fn, args, env):
    """Apply a procedure to evaluated arguments in the caller's environment.

    Dynamic scoping: the body is evaluated in a copy of the caller's
    environment. The lambda's captured environment (closure) takes precedence
    over the caller's bindings, and parameters take precedence over both.
    """
    if isinstance(fn, PrimitiveFunction):
        return fn.apply(args)
    if isinstance(fn, LambdaFunction):
        if len(args) != len(fn.parameters):
            raise TypeError(
                f"Invalid arguments: {fn} expects {len(fn.parameters)} argument(s), got {len(args)}"
            )
        new_env = dict(env)
        new_env.update(fn.env)
        new_env.update(zip(fn.parameters, args))
        return fn.body.eval(new_env)
    raise TypeError(f"Invalid arguments: {_type_name(fn)} is not callable")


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
    """A variable or function name. Evaluates to None if undefined."""

    def __init__(self, string):
        self.string = string

    def eval(self, env):
        return env.get(self.string)

    def __repr__(self):
        return f"Name({self.string!r})"


class CallExpr(Expr):
    """A call expression."""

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
        return apply_procedure(fn, args, env)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression creating a closure."""

    def __init__(self, parameters, body):
        self.parameters = parameters
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _max(*xs):
    return max(xs)


def _min(*xs):
    return min(xs)


_PRIMITIVE_SPECS = [
    ("add", _op.add, 2, 2),
    ("sub", _op.sub, 2, 2),
    ("mul", _op.mul, 2, 2),
    ("truediv", _op.truediv, 2, 2),
    ("floordiv", _op.floordiv, 2, 2),
    ("mod", _op.mod, 2, 2),
    ("pow", _op.pow, 2, 2),
    ("abs", abs, 1, 1),
    ("max", _max, 1, None),
    ("min", _min, 1, None),
    ("int", int, 1, 1),
    ("float", float, 1, 1),
]

global_env = {
    name: PrimitiveFunction(name, fn, lo, hi)
    for name, fn, lo, hi in _PRIMITIVE_SPECS
}
