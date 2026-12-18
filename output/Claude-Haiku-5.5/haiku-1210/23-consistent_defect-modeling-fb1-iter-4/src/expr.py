import operator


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


class LambdaFunction(Value):
    """A user-defined function created by a lambda expression."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


class PrimitiveFunction(Value):
    """A built-in function. arity is None for variadic functions (at least one argument)."""

    def __init__(self, name, arity, fn):
        self.name = name
        self.arity = arity
        self.fn = fn

    def __str__(self):
        return f"<built-in function {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r}, {self.arity!r})"


def _type_name(value):
    if isinstance(value, Number):
        return "number"
    if isinstance(value, LambdaFunction):
        return "lambda function"
    if isinstance(value, PrimitiveFunction):
        return "primitive function"
    return type(value).__name__


class Expr:
    """Base class of all expression nodes."""

    def eval(self, env):
        raise NotImplementedError


class Literal(Expr):
    def __init__(self, value):
        self.value = value

    def eval(self, env):
        return Number(self.value)

    def __repr__(self):
        return f"Literal({self.value!r})"


class Name(Expr):
    def __init__(self, string):
        self.string = string

    def eval(self, env):
        return env.get(self.string)

    def __repr__(self):
        return f"Name({self.string!r})"


class CallExpr(Expr):
    def __init__(self, operator, operands):
        self.operator = operator
        self.operands = list(operands)

    def eval(self, env):
        fn = evaluate(self.operator, env)
        args = [evaluate(operand, env) for operand in self.operands]
        return apply_function(fn, args, env)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def evaluate(expr, env):
    """Evaluate an expression, raising NameError if it refers to an undefined name."""
    value = expr.eval(env)
    if value is None:
        if isinstance(expr, Name):
            raise NameError(f"name '{expr.string}' is not defined")
        raise NameError("expression has no value")
    return value


def apply_function(fn, args, env):
    """Apply a function value to a list of argument values.

    Lambda bodies are evaluated in the caller's environment (dynamic scoping),
    layered over the captured environment so closure variables remain visible.
    """
    if isinstance(fn, PrimitiveFunction):
        if fn.arity is None:
            if not args:
                raise TypeError(f"Invalid arguments: '{fn.name}' expects at least 1 argument, got 0")
        elif len(args) != fn.arity:
            raise TypeError(
                f"Invalid arguments: '{fn.name}' expects {fn.arity} argument(s), got {len(args)}"
            )
        return fn.fn(args)
    if isinstance(fn, LambdaFunction):
        if len(args) != len(fn.parameters):
            raise TypeError(
                f"Invalid arguments: lambda expects {len(fn.parameters)} argument(s), got {len(args)}"
            )
        new_env = dict(fn.env)
        new_env.update(env)
        new_env.update(zip(fn.parameters, args))
        return evaluate(fn.body, new_env)
    raise TypeError(f"Invalid arguments: {_type_name(fn)} is not callable")


def _numbers(name, args):
    values = []
    for arg in args:
        if not isinstance(arg, Number):
            raise TypeError(
                f"Invalid arguments: '{name}' expects numbers, got {_type_name(arg)}"
            )
        values.append(arg.value)
    return values


def _binary(name, op):
    def fn(args):
        a, b = _numbers(name, args)
        return Number(op(a, b))

    return PrimitiveFunction(name, 2, fn)


def _unary(name, op):
    def fn(args):
        (a,) = _numbers(name, args)
        return Number(op(a))

    return PrimitiveFunction(name, 1, fn)


def _variadic(name, op):
    def fn(args):
        return Number(op(_numbers(name, args)))

    return PrimitiveFunction(name, None, fn)


def _pow(a, b):
    result = a ** b
    if isinstance(result, complex):
        raise ValueError("math domain error")
    return result


global_env = {
    "add": _binary("add", operator.add),
    "sub": _binary("sub", operator.sub),
    "mul": _binary("mul", operator.mul),
    "truediv": _binary("truediv", operator.truediv),
    "floordiv": _binary("floordiv", operator.floordiv),
    "mod": _binary("mod", operator.mod),
    "pow": _binary("pow", _pow),
    "abs": _unary("abs", abs),
    "max": _variadic("max", max),
    "min": _variadic("min", min),
    "int": _unary("int", int),
    "float": _unary("float", float),
}
