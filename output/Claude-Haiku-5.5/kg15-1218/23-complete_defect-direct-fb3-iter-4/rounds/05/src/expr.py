"""Expression AST nodes, runtime values and the evaluator."""


def _describe(value):
    if isinstance(value, Number):
        return "number"
    if isinstance(value, (PrimitiveFunction, LambdaFunction)):
        return "function"
    return type(value).__name__


class Value:
    """Base class of runtime values."""


class Number(Value):
    """A numeric value."""

    def __init__(self, value):
        self.value = value

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"


class PrimitiveFunction(Value):
    """A built-in function implemented in Python."""

    def __init__(self, name, function):
        self.name = name
        self.function = function

    def apply(self, args):
        values = []
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments for '{self.name}': "
                    f"expected numbers, got {_describe(arg)}"
                )
            values.append(arg.value)
        try:
            result = self.function(*values)
        except (TypeError, ValueError) as exc:
            raise TypeError(f"Invalid arguments for '{self.name}': {exc}") from exc
        return Number(result)

    def __str__(self):
        return f"<built-in function {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r})"


class LambdaFunction(Value):
    """A user-defined function with a closure environment."""

    def __init__(self, parameters, body, env):
        self.parameters = parameters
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
    """A name reference. Evaluates to None when the name is not defined."""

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
            raise NameError(_undefined_message(self.operator))
        args = []
        for operand in self.operands:
            value = operand.eval(env)
            if value is None:
                raise NameError(_undefined_message(operand))
            args.append(value)
        if isinstance(fn, (PrimitiveFunction, LambdaFunction)):
            return fn.apply(args)
        raise TypeError(
            f"Invalid arguments: {_describe(fn)} '{fn}' is not callable"
        )

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression; evaluates to a closure capturing the environment."""

    def __init__(self, parameters, body):
        self.parameters = parameters
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env.copy())

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _undefined_message(expr):
    if isinstance(expr, Name):
        return f"name '{expr.string}' is not defined"
    return "an undefined name was referenced"


def _add(*xs):
    return sum(xs)


def _sub(a, b):
    return a - b


def _mul(*xs):
    result = 1
    for x in xs:
        result *= x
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


def _max(*xs):
    return max(xs)


def _min(*xs):
    return min(xs)


global_env = {
    "add": PrimitiveFunction("add", _add),
    "sub": PrimitiveFunction("sub", _sub),
    "mul": PrimitiveFunction("mul", _mul),
    "truediv": PrimitiveFunction("truediv", _truediv),
    "floordiv": PrimitiveFunction("floordiv", _floordiv),
    "mod": PrimitiveFunction("mod", _mod),
    "pow": PrimitiveFunction("pow", _pow),
    "abs": PrimitiveFunction("abs", _abs),
    "max": PrimitiveFunction("max", _max),
    "min": PrimitiveFunction("min", _min),
}
