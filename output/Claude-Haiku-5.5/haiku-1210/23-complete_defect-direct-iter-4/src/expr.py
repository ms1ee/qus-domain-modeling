"""Expression tree classes, value types, and built-in functions."""


DIGITS_CHARS = "0123456789"


class Value:
    """Base class for all runtime values."""

    def apply(self, args):
        raise TypeError(f"Invalid arguments: {self} is not a function")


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

    def __init__(self, name, function, min_args, max_args=None):
        self.name = name
        self.function = function
        self.min_args = min_args
        self.max_args = max_args

    def _arity_description(self):
        if self.max_args is None:
            return f"at least {self.min_args}"
        if self.min_args == self.max_args:
            return f"exactly {self.min_args}"
        return f"{self.min_args} to {self.max_args}"

    def apply(self, args):
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments for '{self.name}': "
                    f"expected numbers, got {type(arg).__name__}"
                )
        count = len(args)
        if count < self.min_args or (self.max_args is not None and count > self.max_args):
            raise TypeError(
                f"Invalid arguments for '{self.name}': expected "
                f"{self._arity_description()} argument(s), got {count}"
            )
        result = self.function(*[arg.value for arg in args])
        return Number(result)

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveProcedure({self.name!r})"


class LambdaProcedure(Value):
    """A user-defined function closing over its defining environment."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} argument(s), "
                f"got {len(args)}"
            )
        new_env = self.env.copy()
        new_env.update(zip(self.parameters, args))
        return eval_checked(self.body, new_env)

    def __str__(self):
        return f"<lambda {', '.join(self.parameters)}>"

    def __repr__(self):
        return f"LambdaProcedure({self.parameters!r}, {self.body!r})"


class Expr:
    """Base class for expression nodes."""

    def eval(self, env):
        raise NotImplementedError


def eval_checked(expr, env):
    """Evaluate an expression and fail if it yields no value (undefined name)."""
    value = expr.eval(env)
    if value is None:
        if isinstance(expr, Name):
            raise NameError(f"name '{expr.string}' is not defined")
        raise NameError("expression has no value")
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

    def __repr__(self):
        return f"Name({self.string!r})"


class CallExpr(Expr):
    """A function call expression."""

    def __init__(self, operator, operands):
        self.operator = operator
        self.operands = list(operands)

    def eval(self, env):
        fn = eval_checked(self.operator, env)
        args = [eval_checked(operand, env) for operand in self.operands]
        return fn.apply(args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression creating a closure."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaProcedure(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _add(*xs):
    total = 0
    for x in xs:
        total += x
    return total


def _sub(first, *rest):
    if not rest:
        return -first
    result = first
    for x in rest:
        result -= x
    return result


def _mul(*xs):
    product = 1
    for x in xs:
        product *= x
    return product


def _truediv(a, b):
    return a / b


def _abs(x):
    return abs(x)


def _max(*xs):
    return max(xs)


def _min(*xs):
    return min(xs)


global_env = {
    "add": PrimitiveProcedure("add", _add, 0),
    "sub": PrimitiveProcedure("sub", _sub, 1),
    "mul": PrimitiveProcedure("mul", _mul, 0),
    "truediv": PrimitiveProcedure("truediv", _truediv, 2, 2),
    "abs": PrimitiveProcedure("abs", _abs, 1, 1),
    "max": PrimitiveProcedure("max", _max, 1),
    "min": PrimitiveProcedure("min", _min, 1),
}
