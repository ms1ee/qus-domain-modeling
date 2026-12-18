"""Expression classes (AST nodes), values, and the evaluator."""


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

    def apply(self, args):
        raise NotImplementedError


class PrimitiveProcedure(Procedure):
    """A built-in function implemented in Python."""

    def __init__(self, name, fn, min_args, max_args=None):
        self.name = name
        self.fn = fn
        self.min_args = min_args
        self.max_args = max_args

    def apply(self, args):
        count = len(args)
        if count < self.min_args or (self.max_args is not None and count > self.max_args):
            expected = self._arity_text()
            raise TypeError(
                f"Invalid arguments for '{self.name}': expected {expected} "
                f"argument(s) but got {count}")
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments for '{self.name}': all arguments must be numbers")
        result = self.fn(*[arg.value for arg in args])
        return Number(result)

    def _arity_text(self):
        if self.max_args is None:
            return f"at least {self.min_args}"
        if self.min_args == self.max_args:
            return f"{self.min_args}"
        return f"{self.min_args} to {self.max_args}"

    def __str__(self):
        return f"<primitive {self.name}>"


class LambdaProcedure(Procedure):
    """A user-defined function with a closure environment."""

    def __init__(self, parameters, body, env):
        self.parameters = parameters
        self.body = body
        self.env = env

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} argument(s) "
                f"but got {len(args)}")
        new_env = self.env.copy()
        for name, value in zip(self.parameters, args):
            new_env[name] = value
        return checked_eval(self.body, new_env)

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"


def checked_eval(expr, env):
    """Evaluate an expression, raising NameError if a name is undefined."""
    value = expr.eval(env)
    if value is None:
        if isinstance(expr, Name):
            raise NameError(f"name '{expr.string}' is not defined")
        raise NameError("undefined name")
    return value


class Expr:
    """Base class for expression nodes."""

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
    """A variable or built-in name reference."""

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
        procedure = checked_eval(self.operator, env)
        args = [checked_eval(operand, env) for operand in self.operands]
        if not isinstance(procedure, Procedure):
            raise TypeError(f"'{procedure}' is not a function")
        return procedure.apply(args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression creating a closure."""

    def __init__(self, parameters, body):
        self.parameters = parameters
        self.body = body

    def eval(self, env):
        return LambdaProcedure(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _sub(*xs):
    if len(xs) == 1:
        return -xs[0]
    result = xs[0]
    for x in xs[1:]:
        result -= x
    return result


def _truediv(*xs):
    result = xs[0]
    for x in xs[1:]:
        result = result / x
    return result


def _mul(*xs):
    result = 1
    for x in xs:
        result *= x
    return result


global_env = {
    'add': PrimitiveProcedure('add', lambda *xs: sum(xs), 0, None),
    'sub': PrimitiveProcedure('sub', _sub, 1, None),
    'mul': PrimitiveProcedure('mul', _mul, 0, None),
    'truediv': PrimitiveProcedure('truediv', _truediv, 2, None),
    'abs': PrimitiveProcedure('abs', lambda x: abs(x), 1, 1),
    'max': PrimitiveProcedure('max', lambda *xs: max(xs), 1, None),
    'min': PrimitiveProcedure('min', lambda *xs: min(xs), 1, None),
}
