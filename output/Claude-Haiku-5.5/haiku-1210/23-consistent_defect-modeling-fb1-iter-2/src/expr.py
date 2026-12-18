"""Expression tree, runtime values, and evaluation for PyCombinator."""

import builtins
import operator


class Value:
    """Base class for all runtime values."""

    def __str__(self):
        return object.__repr__(self)


def _type_name(value):
    """Return a human-readable description of a runtime value's type."""
    if value is None:
        return "undefined value"
    if isinstance(value, Number):
        return "number"
    if isinstance(value, LambdaFunction):
        return "lambda function"
    if isinstance(value, PrimitiveFunction):
        return "primitive function"
    return type(value).__name__


class Number(Value):
    """A numeric value wrapping a Python int or float."""

    def __init__(self, value):
        self.value = value

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"


class PrimitiveFunction(Value):
    """A built-in function implemented in Python.

    ``arity`` is the exact number of arguments, or None for a variadic
    function that requires at least one argument.
    """

    def __init__(self, name, arity, fn):
        self.name = name
        self.arity = arity
        self.fn = fn

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r}, {self.arity!r})"

    def apply(self, args):
        """Apply the primitive to a list of Values and return a Value."""
        if self.arity is None:
            if len(args) < 1:
                raise TypeError(
                    f"Invalid arguments: {self.name} expects at least 1 argument, got 0"
                )
        elif len(args) != self.arity:
            raise TypeError(
                f"Invalid arguments: {self.name} expects {self.arity} argument(s), "
                f"got {len(args)}"
            )
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: {self.name} expects number arguments, "
                    f"got {_type_name(arg)}"
                )
        result = self.fn(*[arg.value for arg in args])
        if isinstance(result, complex):
            raise ValueError(f"{self.name}: math domain error")
        return Number(result)


class LambdaFunction(Value):
    """A user-defined function value.

    Evaluation uses dynamic scoping: the body runs in a copy of the caller's
    environment extended with the parameter bindings. Variables that the
    caller does not define are looked up in the environment captured when the
    lambda was created, which provides closure behaviour.
    """

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def __str__(self):
        if not self.parameters:
            return "<lambda>"
        return f"<lambda {', '.join(self.parameters)}>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"

    def apply(self, args, caller_env):
        """Apply the lambda to Values, evaluating its body in the caller's scope."""
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} argument(s), "
                f"got {len(args)}"
            )
        new_env = dict(caller_env)
        for name, value in self.env.items():
            new_env.setdefault(name, value)
        new_env.update(zip(self.parameters, args))
        return evaluate(self.body, new_env)


class Expr:
    """Base class for expression tree nodes."""

    def eval(self, env):
        raise NotImplementedError("eval must be implemented by subclasses")


class Literal(Expr):
    """A numeric literal."""

    def __init__(self, value):
        self.value = value

    def eval(self, env):
        return Number(self.value)

    def __repr__(self):
        return f"Literal({self.value!r})"


class Name(Expr):
    """A variable or built-in function name.

    eval returns None when the name is not bound in env.
    """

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
        func = evaluate(self.operator, env)
        args = [evaluate(operand, env) for operand in self.operands]
        return apply_procedure(func, args, env)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression that produces a LambdaFunction."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def evaluate(expr, env):
    """Evaluate an expression, raising NameError if it yields no value."""
    value = expr.eval(env)
    if value is None:
        if isinstance(expr, Name):
            raise NameError(f"name '{expr.string}' is not defined")
        raise NameError("undefined value")
    return value


def apply_procedure(func, args, env):
    """Apply a function value to a list of argument values."""
    if isinstance(func, LambdaFunction):
        return func.apply(args, env)
    if isinstance(func, PrimitiveFunction):
        return func.apply(args)
    raise TypeError(f"{func} is not a function")


global_env = {
    "add": PrimitiveFunction("add", 2, operator.add),
    "sub": PrimitiveFunction("sub", 2, operator.sub),
    "mul": PrimitiveFunction("mul", 2, operator.mul),
    "truediv": PrimitiveFunction("truediv", 2, operator.truediv),
    "floordiv": PrimitiveFunction("floordiv", 2, operator.floordiv),
    "mod": PrimitiveFunction("mod", 2, operator.mod),
    "pow": PrimitiveFunction("pow", 2, builtins.pow),
    "abs": PrimitiveFunction("abs", 1, builtins.abs),
    "max": PrimitiveFunction("max", None, builtins.max),
    "min": PrimitiveFunction("min", None, builtins.min),
    "int": PrimitiveFunction("int", 1, builtins.int),
    "float": PrimitiveFunction("float", 1, builtins.float),
}
