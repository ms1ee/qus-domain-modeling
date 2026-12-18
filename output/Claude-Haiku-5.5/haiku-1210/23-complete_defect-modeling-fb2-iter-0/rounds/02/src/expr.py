"""Expression tree, runtime values, and evaluation for PyCombinator."""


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


def _describe(value):
    if isinstance(value, Number):
        return f"number {value}"
    if isinstance(value, Value):
        return type(value).__name__
    return repr(value)


class PrimitiveFunction(Value):
    """A built-in function implemented in Python."""

    def __init__(self, name, fn, min_args=0, max_args=None):
        self.name = name
        self.fn = fn
        self.min_args = min_args
        self.max_args = max_args

    def _arity_text(self):
        if self.max_args is None:
            return f"at least {self.min_args}"
        if self.min_args == self.max_args:
            return f"exactly {self.min_args}"
        return f"{self.min_args} to {self.max_args}"

    def apply(self, args):
        count = len(args)
        if count < self.min_args or (self.max_args is not None and count > self.max_args):
            raise TypeError(
                f"Invalid arguments: {self.name} expects {self._arity_text()} "
                f"argument(s), got {count}"
            )
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: {self.name} expects numeric arguments, "
                    f"got {_describe(arg)}"
                )
        result = self.fn(*[arg.value for arg in args])
        return Number(result)

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r})"


class LambdaFunction(Value):
    """A user-defined function together with its closure environment."""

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
        frame = self.env.copy()
        frame.update(zip(self.parameters, args))
        return self.body.eval(frame)

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


class Expr:
    """Base class for expression tree nodes."""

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
    """A name reference. Evaluates to None if the name is not bound."""

    def __init__(self, string):
        self.string = string

    def eval(self, env):
        return env.get(self.string)

    def __repr__(self):
        return f"Name({self.string!r})"


class CallExpr(Expr):
    """A call expression: operator applied to operands."""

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
        if isinstance(fn, (PrimitiveFunction, LambdaFunction)):
            return fn.apply(args)
        raise TypeError(f"Invalid arguments: {_describe(fn)} is not a function")

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression that creates a closure over the current environment."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _add(*args):
    return sum(args)


def _sub(a, b):
    return a - b


def _mul(*args):
    result = 1
    for arg in args:
        result *= arg
    return result


def _truediv(a, b):
    return a / b


def _floordiv(a, b):
    return a // b


def _mod(a, b):
    return a % b


def _pow(a, b):
    return a ** b


def _abs(a):
    return abs(a)


def _max(*args):
    return max(args)


def _min(*args):
    return min(args)


def _int(a):
    return int(a)


def _float(a):
    return float(a)


global_env = {
    "add": PrimitiveFunction("add", _add, 0, None),
    "sub": PrimitiveFunction("sub", _sub, 2, 2),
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
