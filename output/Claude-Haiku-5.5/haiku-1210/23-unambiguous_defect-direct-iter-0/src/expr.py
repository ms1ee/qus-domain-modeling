"""Abstract syntax tree, runtime values and the evaluator for PyCombinator."""

import operator


def describe(value):
    """Return a short human-readable type description of a value."""
    if isinstance(value, Number):
        return "number"
    if isinstance(value, (PrimitiveFunction, LambdaFunction)):
        return "function"
    return type(value).__name__


class Value:
    """Base class for runtime values."""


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

    fn receives the raw Python numbers of the arguments and returns a number.
    """

    def __init__(self, name, fn, min_args, max_args=None):
        self.name = name
        self.fn = fn
        self.min_args = min_args
        self.max_args = max_args

    def _expectation(self):
        if self.max_args is None:
            return f"at least {self.min_args}"
        if self.min_args == self.max_args:
            return f"exactly {self.min_args}"
        return f"{self.min_args} to {self.max_args}"

    def call(self, args):
        """Apply the primitive to a list of Values and return a Value."""
        count = len(args)
        if count < self.min_args or (
            self.max_args is not None and count > self.max_args
        ):
            raise TypeError(
                f"Invalid arguments: {self.name} expects {self._expectation()} "
                f"argument(s), got {count}"
            )
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: {self.name} expects numbers, "
                    f"got {describe(arg)}"
                )
        result = self.fn(*[arg.value for arg in args])
        if isinstance(result, bool):
            result = int(result)
        return Number(result)

    def __str__(self):
        return f"<built-in function {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r})"


class LambdaFunction(Value):
    """A user-defined function closing over the environment it was created in."""

    def __init__(self, parameters, body, env):
        self.parameters = parameters
        self.body = body
        self.env = env

    def __str__(self):
        return f"<lambda {', '.join(self.parameters)}>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


class Expr:
    """Base class for expression nodes."""

    def eval(self, env):
        raise NotImplementedError

    def __repr__(self):
        return f"{type(self).__name__}()"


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
        """Return the bound value, or None if the name is not in env."""
        return env.get(self.string)

    def __repr__(self):
        return f"Name({self.string!r})"


class CallExpr(Expr):
    """A function call expression."""

    def __init__(self, operator, operands):
        self.operator = operator
        self.operands = list(operands)

    def eval(self, env):
        fn = evaluate(self.operator, env)
        args = [evaluate(operand, env) for operand in self.operands]
        return apply_procedure(fn, args)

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


def evaluate(expr, env):
    """Evaluate expr in env and guarantee a Value result.

    Raises NameError for undefined names.
    """
    value = expr.eval(env)
    if value is None:
        if isinstance(expr, Name):
            raise NameError(f"name '{expr.string}' is not defined")
        raise NameError("expression has no value")
    return value


def apply_procedure(fn, args):
    """Apply a function Value to a list of argument Values."""
    if isinstance(fn, PrimitiveFunction):
        return fn.call(args)
    if isinstance(fn, LambdaFunction):
        if len(args) != len(fn.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(fn.parameters)} argument(s), "
                f"got {len(args)}"
            )
        frame = fn.env.copy()
        frame.update(zip(fn.parameters, args))
        return evaluate(fn.body, frame)
    raise TypeError(f"Invalid arguments: {describe(fn)} is not callable")


def _add(*xs):
    total = 0
    for x in xs:
        total += x
    return total


def _mul(*xs):
    product = 1
    for x in xs:
        product *= x
    return product


def _max(*xs):
    return max(xs)


def _min(*xs):
    return min(xs)


def _abs(x):
    return abs(x)


_NUMERIC_FUNCTIONS = [
    ("add", _add, 0, None),
    ("mul", _mul, 0, None),
    ("sub", operator.sub, 2, 2),
    ("div", operator.truediv, 2, 2),
    ("floordiv", operator.floordiv, 2, 2),
    ("mod", operator.mod, 2, 2),
    ("pow", operator.pow, 2, 2),
    ("neg", operator.neg, 1, 1),
    ("abs", _abs, 1, 1),
    ("max", _max, 1, None),
    ("min", _min, 1, None),
    ("int", int, 1, 1),
    ("float", float, 1, 1),
    ("round", round, 1, 1),
    ("eq", operator.eq, 2, 2),
    ("lt", operator.lt, 2, 2),
    ("le", operator.le, 2, 2),
    ("gt", operator.gt, 2, 2),
    ("ge", operator.ge, 2, 2),
]

global_env = {
    name: PrimitiveFunction(name, fn, min_args, max_args)
    for name, fn, min_args, max_args in _NUMERIC_FUNCTIONS
}
