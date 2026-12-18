"""Expression trees, runtime values and evaluation for PyCombinator."""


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


def _normalize_number(result):
    """Convert integral floats (e.g. 3.0) to int so exact results display cleanly."""
    if isinstance(result, float) and result.is_integer():
        return int(result)
    return result


class PrimitiveProcedure(Value):
    """A built-in function implemented in Python."""

    def __init__(self, name, fn, min_args=0, max_args=None):
        self.name = name
        self.fn = fn
        self.min_args = min_args
        self.max_args = max_args

    def apply(self, args):
        count = len(args)
        if count < self.min_args or (self.max_args is not None and count > self.max_args):
            if self.max_args is None:
                expected = f"at least {self.min_args}"
            elif self.min_args == self.max_args:
                expected = f"{self.min_args}"
            else:
                expected = f"{self.min_args} to {self.max_args}"
            raise TypeError(
                f"Invalid arguments: {self.name} expects {expected} argument(s), got {count}"
            )
        values = []
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: {self.name} expects number arguments, "
                    f"got {type_name(arg)}"
                )
            values.append(arg.value)
        try:
            result = self.fn(*values)
        except ZeroDivisionError:
            raise TypeError(f"Invalid arguments: {self.name} division by zero")
        return Number(_normalize_number(result))

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveProcedure({self.name!r})"


class LambdaProcedure(Value):
    """A user-defined function closing over its defining environment."""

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
        call_env = self.env.copy()
        call_env.update(zip(self.parameters, args))
        return evaluate_required(self.body, call_env)

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaProcedure({self.parameters!r}, {self.body!r})"


def type_name(value):
    """Return a human-readable type name of a runtime value."""
    if isinstance(value, Number):
        return "number"
    if isinstance(value, (PrimitiveProcedure, LambdaProcedure)):
        return "function"
    return type(value).__name__


def apply_procedure(fn, args):
    """Apply a procedure value to a list of argument values."""
    if isinstance(fn, (PrimitiveProcedure, LambdaProcedure)):
        return fn.apply(args)
    raise TypeError(f"Invalid arguments: '{fn}' is not a function")


def evaluate_required(expr, env):
    """Evaluate an expression, raising NameError if it yields no value."""
    value = expr.eval(env)
    if value is None:
        if isinstance(expr, Name):
            raise NameError(f"name '{expr.string}' is not defined")
        raise NameError("expression has no value")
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
    """A variable or built-in function name."""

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
        fn = evaluate_required(self.operator, env)
        args = [evaluate_required(operand, env) for operand in self.operands]
        return apply_procedure(fn, args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression creating a closure."""

    def __init__(self, parameters, body):
        self.parameters = parameters
        self.body = body

    def eval(self, env):
        return LambdaProcedure(self.parameters, self.body, env.copy())

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _product(*xs):
    result = 1
    for x in xs:
        result *= x
    return result


_BUILTIN_SPECS = [
    ("add", lambda *xs: sum(xs), 0, None),
    ("mul", _product, 0, None),
    ("sub", lambda a, b: a - b, 2, 2),
    ("div", lambda a, b: a / b, 2, 2),
    ("floordiv", lambda a, b: a // b, 2, 2),
    ("mod", lambda a, b: a % b, 2, 2),
    ("pow", lambda a, b: a ** b, 2, 2),
    ("neg", lambda a: -a, 1, 1),
    ("abs", lambda a: abs(a), 1, 1),
    ("max", lambda *xs: max(xs), 1, None),
    ("min", lambda *xs: min(xs), 1, None),
    ("int", lambda a: int(a), 1, 1),
    ("float", lambda a: float(a), 1, 1),
    ("round", lambda a: round(a), 1, 1),
]

_ALIASES = {
    "plus": "add",
    "sum": "add",
    "subtract": "sub",
    "minus": "sub",
    "multiply": "mul",
    "times": "mul",
    "divide": "div",
    "quotient": "floordiv",
    "remainder": "mod",
    "modulo": "mod",
    "power": "pow",
    "negate": "neg",
    "absolute": "abs",
    "maximum": "max",
    "minimum": "min",
}

global_env = {
    name: PrimitiveProcedure(name, fn, min_args, max_args)
    for name, fn, min_args, max_args in _BUILTIN_SPECS
}

for _alias, _target in _ALIASES.items():
    global_env[_alias] = global_env[_target]
