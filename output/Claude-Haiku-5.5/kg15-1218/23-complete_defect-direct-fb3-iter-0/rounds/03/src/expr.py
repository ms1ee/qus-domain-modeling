"""Abstract syntax tree, values, primitive functions and evaluation."""


class Value:
    """Base class of all runtime values."""

    type_name = "value"

    def apply(self, args):
        raise TypeError(f"Invalid arguments: {self} is not a function")


class Number(Value):
    """A numeric value."""

    type_name = "number"

    def __init__(self, value):
        self.value = value

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"


class PrimitiveFunction(Value):
    """A built-in function implemented in Python."""

    type_name = "primitive"

    def __init__(self, name, fn, arity=None, min_args=1):
        self.name = name
        self.fn = fn
        self.arity = arity
        self.min_args = min_args

    def apply(self, args):
        if self.arity is not None:
            if len(args) != self.arity:
                raise TypeError(
                    f"Invalid arguments: {self.name} expects {self.arity} "
                    f"argument(s) but got {len(args)}"
                )
        elif len(args) < self.min_args:
            raise TypeError(
                f"Invalid arguments: {self.name} expects at least "
                f"{self.min_args} argument(s) but got {len(args)}"
            )
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: {self.name} expects number arguments "
                    f"but got {arg.type_name}"
                )
        return Number(self.fn(*[arg.value for arg in args]))

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r})"


class LambdaFunction(Value):
    """A user-defined function closing over its defining environment."""

    type_name = "lambda"

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} "
                f"argument(s) but got {len(args)}"
            )
        new_env = self.env.copy()
        new_env.update(zip(self.parameters, args))
        return self.body.eval(new_env)

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


def eval_expr(expr, env):
    """Evaluate an expression. Returns None if it refers to an unbound name."""
    return expr.eval(env)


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
    """A name reference; evaluates to None if the name is not bound."""

    def __init__(self, string):
        self.string = string

    def eval(self, env):
        return env.get(self.string)

    def __repr__(self):
        return f"Name({self.string!r})"


class CallExpr(Expr):
    """A function call expression. Evaluates to None if any part is unbound."""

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
        return fn.apply(args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression; evaluates to a closure over a copy of env."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env.copy())

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _add(*xs):
    total = 0
    for x in xs:
        total += x
    return total


def _sub(a, b):
    return a - b


def _mul(*xs):
    product = 1
    for x in xs:
        product *= x
    return product


def _truediv(a, b):
    return a / b


def _floordiv(a, b):
    return a // b


def _mod(a, b):
    return a % b


def _pow(a, b):
    return a ** b


def _max(*xs):
    return max(xs)


def _min(*xs):
    return min(xs)


global_env = {
    "add": PrimitiveFunction("add", _add, min_args=1),
    "sub": PrimitiveFunction("sub", _sub, arity=2),
    "mul": PrimitiveFunction("mul", _mul, min_args=1),
    "truediv": PrimitiveFunction("truediv", _truediv, arity=2),
    "floordiv": PrimitiveFunction("floordiv", _floordiv, arity=2),
    "mod": PrimitiveFunction("mod", _mod, arity=2),
    "pow": PrimitiveFunction("pow", _pow, arity=2),
    "abs": PrimitiveFunction("abs", abs, arity=1),
    "max": PrimitiveFunction("max", _max, min_args=1),
    "min": PrimitiveFunction("min", _min, min_args=1),
}
