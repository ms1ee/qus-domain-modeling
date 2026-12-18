"""Expression tree, runtime values, and evaluation for PyCombinator."""


class Value:
    """Base class for all runtime values."""

    def __repr__(self):
        return f"{type(self).__name__}()"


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
        self.arity = len(self.parameters)

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


class PrimitiveFunction(Value):
    """A built-in function implemented in Python."""

    VARIADIC = -1

    def __init__(self, functionName, fn, arity):
        self.functionName = functionName
        self.fn = fn
        self.arity = arity

    def apply(self, args):
        name = self.functionName
        if self.arity == PrimitiveFunction.VARIADIC:
            if not args:
                raise TypeError(
                    f"Invalid arguments: {name} expects at least 1 argument, got 0"
                )
        elif len(args) != self.arity:
            raise TypeError(
                f"Invalid arguments: {name} expects {self.arity} argument(s), "
                f"got {len(args)}"
            )
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: {name} expects numeric arguments, "
                    f"got {_type_name(arg)}"
                )
        result = self.fn(*(arg.value for arg in args))
        return Number(result)

    def __str__(self):
        return f"<built-in function {self.functionName}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.functionName!r}, {self.arity})"


def _type_name(value):
    if isinstance(value, LambdaFunction):
        return "lambda"
    if isinstance(value, PrimitiveFunction):
        return "built-in function"
    return type(value).__name__


def apply_function(func, args):
    """Apply a function value to a list of argument values.

    User-defined functions use dynamic scoping: the body is evaluated in a copy
    of the caller's environment, updated with the captured closure bindings and
    the parameter bindings.
    """
    if isinstance(func, PrimitiveFunction):
        return func.apply(args)
    if isinstance(func, LambdaFunction):
        if len(args) != func.arity:
            raise TypeError(
                f"Invalid arguments: lambda expects {func.arity} argument(s), "
                f"got {len(args)}"
            )
        return func.body.eval(func.frame_env(args))
    raise TypeError(f"Invalid arguments: {_type_name(func)} is not callable")


def _frame_env(self, args, caller_env):
    frame = dict(caller_env)
    frame.update(self.env)
    frame.update(zip(self.parameters, args))
    return frame


LambdaFunction.frame_env = lambda self, args: self._pending_frame(args)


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


def _undefined_error(expr):
    if isinstance(expr, Name):
        return NameError(f"Undefined name: {expr.string}")
    return NameError("Undefined name in expression")


class CallExpr(Expr):
    """A function call expression."""

    def __init__(self, operator, operands):
        self.operator = operator
        self.operands = list(operands)

    def eval(self, env):
        func = self.operator.eval(env)
        if func is None:
            raise _undefined_error(self.operator)
        args = []
        for operand in self.operands:
            value = operand.eval(env)
            if value is None:
                raise _undefined_error(operand)
            args.append(value)
        if isinstance(func, LambdaFunction):
            if len(args) != func.arity:
                raise TypeError(
                    f"Invalid arguments: lambda expects {func.arity} argument(s), "
                    f"got {len(args)}"
                )
            frame = dict(env)
            frame.update(func.env)
            frame.update(zip(func.parameters, args))
            return func.body.eval(frame)
        return apply_function(func, args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression that creates a LambdaFunction closure."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _primitive_table():
    return {
        "add": PrimitiveFunction("add", lambda a, b: a + b, 2),
        "sub": PrimitiveFunction("sub", lambda a, b: a - b, 2),
        "mul": PrimitiveFunction("mul", lambda a, b: a * b, 2),
        "truediv": PrimitiveFunction("truediv", lambda a, b: a / b, 2),
        "floordiv": PrimitiveFunction("floordiv", lambda a, b: a // b, 2),
        "mod": PrimitiveFunction("mod", lambda a, b: a % b, 2),
        "pow": PrimitiveFunction("pow", lambda a, b: a ** b, 2),
        "abs": PrimitiveFunction("abs", lambda a: abs(a), 1),
        "max": PrimitiveFunction("max", lambda *xs: max(xs), PrimitiveFunction.VARIADIC),
        "min": PrimitiveFunction("min", lambda *xs: min(xs), PrimitiveFunction.VARIADIC),
        "int": PrimitiveFunction("int", lambda a: int(a), 1),
        "float": PrimitiveFunction("float", lambda a: float(a), 1),
    }


global_env = _primitive_table()
