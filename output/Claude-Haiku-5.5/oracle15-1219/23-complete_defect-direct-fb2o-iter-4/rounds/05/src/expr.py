"""Expression classes, values, and the evaluator for PyCombinator."""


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


class PrimitiveProcedure(Value):
    """A built-in function implemented in Python."""

    def __init__(self, name, fn, min_args, max_args=None):
        self.name = name
        self.fn = fn
        self.min_args = min_args
        self.max_args = max_args

    def _expected(self):
        if self.max_args is None:
            return f"at least {self.min_args}"
        if self.min_args == self.max_args:
            return f"exactly {self.min_args}"
        return f"{self.min_args} to {self.max_args}"

    def apply(self, args):
        n = len(args)
        if n < self.min_args or (self.max_args is not None and n > self.max_args):
            raise TypeError(
                f"Invalid arguments for '{self.name}': expected {self._expected()} "
                f"argument(s), got {n}"
            )
        numbers = []
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments for '{self.name}': type mismatch, "
                    f"expected a number but got {arg}"
                )
            numbers.append(arg.value)
        return Number(self.fn(*numbers))

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveProcedure({self.name!r})"


class LambdaProcedure(Value):
    """A user-defined function together with its defining environment (closure)."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} argument(s) "
                f"but got {len(args)}"
            )
        new_env = self.env.copy()
        new_env.update(zip(self.parameters, args))
        return evaluate_checked(self.body, new_env)

    def __str__(self):
        if self.parameters:
            return f"<lambda {', '.join(self.parameters)}>"
        return "<lambda>"

    def __repr__(self):
        return f"LambdaProcedure({self.parameters!r}, {self.body!r})"


def apply_procedure(func, args):
    """Apply a procedure value to a list of argument values."""
    if isinstance(func, (PrimitiveProcedure, LambdaProcedure)):
        return func.apply(args)
    raise TypeError(f"type mismatch: '{func}' is not a function and cannot be called")


def evaluate_checked(expr, env):
    """Evaluate an expression and raise NameError if it yields no value."""
    value = expr.eval(env)
    if value is None:
        if isinstance(expr, Name):
            raise NameError(f"undefined name '{expr.string}'")
        raise NameError("expression has no value")
    return value


class Expr:
    """Base class of all expressions."""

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
    """A call expression: operator(operand, ...)."""

    def __init__(self, operator, operands):
        self.operator = operator
        self.operands = list(operands)

    def eval(self, env):
        func = evaluate_checked(self.operator, env)
        args = [evaluate_checked(operand, env) for operand in self.operands]
        return apply_procedure(func, args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression: lambda p1, p2: body."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaProcedure(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _add(*xs):
    total = xs[0]
    for x in xs[1:]:
        total = total + x
    return total


def _mul(*xs):
    product = xs[0]
    for x in xs[1:]:
        product = product * x
    return product


def _sub(a, b=None):
    if b is None:
        return -a
    return a - b


global_env = {
    'add': PrimitiveProcedure('add', _add, 1),
    'sub': PrimitiveProcedure('sub', _sub, 1, 2),
    'mul': PrimitiveProcedure('mul', _mul, 1),
    'truediv': PrimitiveProcedure('truediv', lambda a, b: a / b, 2, 2),
    'floordiv': PrimitiveProcedure('floordiv', lambda a, b: a // b, 2, 2),
    'mod': PrimitiveProcedure('mod', lambda a, b: a % b, 2, 2),
    'pow': PrimitiveProcedure('pow', lambda a, b: a ** b, 2, 2),
    'abs': PrimitiveProcedure('abs', lambda a: abs(a), 1, 1),
    'max': PrimitiveProcedure('max', lambda *xs: max(xs), 1),
    'min': PrimitiveProcedure('min', lambda *xs: min(xs), 1),
    'int': PrimitiveProcedure('int', lambda a: int(a), 1, 1),
    'float': PrimitiveProcedure('float', lambda a: float(a), 1, 1),
}
