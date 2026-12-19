"""Abstract syntax tree nodes, runtime values and the evaluator."""


class Value:
    """Base class for runtime values."""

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


class LambdaFunction(Value):
    """A user-defined function (closure over its defining environment)."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} "
                f"argument(s), got {len(args)}"
            )
        env = self.env.copy()
        env.update(zip(self.parameters, args))
        return self.body.eval(env)

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


class PrimitiveFunction(Value):
    """A built-in function implemented in Python."""

    def __init__(self, name, fn, min_args, max_args):
        self.name = name
        self.fn = fn
        self.min_args = min_args
        self.max_args = max_args

    def apply(self, args):
        if not all(isinstance(a, Number) for a in args):
            raise TypeError(
                f"Invalid arguments: '{self.name}' requires numeric arguments"
            )
        n = len(args)
        if n < self.min_args or (self.max_args is not None and n > self.max_args):
            raise TypeError(
                f"Invalid arguments: '{self.name}' got {n} argument(s)"
            )
        return Number(self.fn([a.value for a in args]))

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r})"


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
        self.operands = list(operands)

    def eval(self, env):
        op = self.operator.eval(env)
        if op is None:
            return None
        args = []
        for operand in self.operands:
            value = operand.eval(env)
            if value is None:
                return None
            args.append(value)
        return op.apply(args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression creating a closure."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _add(xs):
    total = 0
    for x in xs:
        total += x
    return total


def _mul(xs):
    product = 1
    for x in xs:
        product *= x
    return product


def _sub(xs):
    if len(xs) == 1:
        return -xs[0]
    return xs[0] - xs[1]


def _truediv(xs):
    if xs[1] == 0:
        raise ZeroDivisionError("division by zero")
    return xs[0] / xs[1]


def _floordiv(xs):
    if xs[1] == 0:
        raise ZeroDivisionError("division by zero")
    return xs[0] // xs[1]


def _mod(xs):
    if xs[1] == 0:
        raise ZeroDivisionError("modulo by zero")
    return xs[0] % xs[1]


def _pow(xs):
    return xs[0] ** xs[1]


def _abs(xs):
    return abs(xs[0])


def _max(xs):
    return max(xs)


def _min(xs):
    return min(xs)


def _int(xs):
    return int(xs[0])


def _float(xs):
    return float(xs[0])


global_env = {
    "add": PrimitiveFunction("add", _add, 0, None),
    "sub": PrimitiveFunction("sub", _sub, 1, 2),
    "mul": PrimitiveFunction("mul", _mul, 0, None),
    "truediv": PrimitiveFunction("truediv", _truediv, 2, 2),
    "floordiv": PrimitiveFunction("floordiv", _floordiv, 2, 2),
    "mod": PrimitiveFunction("mod", _mod, 2, 2),
    "pow": PrimitiveFunction("pow", _pow, 2, 2),
    "abs": PrimitiveFunction("abs", _abs, 1, 1),
    "max": PrimitiveFunction("max", _max, 1, None),
    "min": PrimitiveFunction("min", _min, 1, None),
    "int": PrimitiveFunction("int", _int, 1, 1),
    "float": PrimitiveFunction("float", _float, 1, 1),
}
