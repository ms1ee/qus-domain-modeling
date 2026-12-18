"""Expression classes, runtime values, and the built-in environment."""


class Number:
    """A numeric runtime value."""

    def __init__(self, value):
        self.value = value

    def __str__(self):
        value = self.value
        if isinstance(value, float) and value.is_integer():
            return str(int(value))
        return str(value)

    def __repr__(self):
        return f"Number({self.value!r})"


class PrimitiveProcedure:
    """A built-in function implemented in Python."""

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
                f"Invalid arguments: {self.name} expects {expected} argument(s), got {n}"
            )
        for a in args:
            if not isinstance(a, Number):
                raise TypeError(
                    f"Invalid arguments: {self.name} expects numeric arguments, "
                    f"got {type(a).__name__}"
                )
        result = self.fn(*[a.value for a in args])
        return Number(result)

    def __str__(self):
        return f"#[primitive {self.name}]"

    def __repr__(self):
        return f"PrimitiveProcedure({self.name!r})"


class LambdaProcedure:
    """A user-defined function (closure) created by a lambda expression."""

    def __init__(self, parameters, body, env):
        self.parameters = parameters
        self.body = body
        self.env = env

    def apply(self, args):
        n = len(args)
        if n != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: lambda expects {len(self.parameters)} "
                f"argument(s), got {n}"
            )
        local = self.env.copy()
        local.update(zip(self.parameters, args))
        return self.body.eval(local)

    def __str__(self):
        return f"#[lambda ({', '.join(self.parameters)})]"

    def __repr__(self):
        return f"LambdaProcedure({self.parameters!r})"


class Expr:
    """Base class for expression AST nodes."""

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
    """A name reference. Evaluates to None if the name is not in env."""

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
        fn = self.operator.eval(env)
        if fn is None:
            return None
        args = []
        for operand in self.operands:
            value = operand.eval(env)
            if value is None:
                return None
            args.append(value)
        if isinstance(fn, (PrimitiveProcedure, LambdaProcedure)):
            return fn.apply(args)
        raise TypeError(
            f"Invalid arguments: {type(fn).__name__} {fn} is not callable"
        )

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression that creates a closure."""

    def __init__(self, parameters, body):
        self.parameters = parameters
        self.body = body

    def eval(self, env):
        return LambdaProcedure(self.parameters, self.body, env.copy())

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _add(*xs):
    result = 0
    for x in xs:
        result += x
    return result


def _mul(*xs):
    result = 1
    for x in xs:
        result *= x
    return result


def _sub(first, *rest):
    if not rest:
        return -first
    result = first
    for x in rest:
        result -= x
    return result


def _truediv(first, *rest):
    result = first
    for x in rest:
        if x == 0:
            raise ZeroDivisionError("division by zero")
        result /= x
    return result


def _floordiv(first, *rest):
    result = first
    for x in rest:
        if x == 0:
            raise ZeroDivisionError("division by zero")
        result //= x
    return result


def _mod(first, *rest):
    result = first
    for x in rest:
        if x == 0:
            raise ZeroDivisionError("modulo by zero")
        result %= x
    return result


def _pow(base, exponent):
    return base ** exponent


def _max(*xs):
    return max(xs)


def _min(*xs):
    return min(xs)


def _abs(x):
    return abs(x)


def _int(x):
    return int(x)


def _float(x):
    return float(x)


global_env = {
    "add": PrimitiveProcedure("add", _add, 1),
    "sub": PrimitiveProcedure("sub", _sub, 1),
    "mul": PrimitiveProcedure("mul", _mul, 1),
    "truediv": PrimitiveProcedure("truediv", _truediv, 2),
    "floordiv": PrimitiveProcedure("floordiv", _floordiv, 2),
    "mod": PrimitiveProcedure("mod", _mod, 2),
    "pow": PrimitiveProcedure("pow", _pow, 2, 2),
    "abs": PrimitiveProcedure("abs", _abs, 1, 1),
    "max": PrimitiveProcedure("max", _max, 1),
    "min": PrimitiveProcedure("min", _min, 1),
    "int": PrimitiveProcedure("int", _int, 1, 1),
    "float": PrimitiveProcedure("float", _float, 1, 1),
}
