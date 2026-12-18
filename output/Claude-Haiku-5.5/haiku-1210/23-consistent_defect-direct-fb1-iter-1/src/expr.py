"""Abstract syntax tree nodes, runtime values and the evaluator for PyCombinator."""

import operator

from src.buffer import Buffer  # noqa: F401  (kept for convenience of importers)


class Value:
    """Base class of all runtime values."""

    def type_name(self):
        return "value"


class Number(Value):
    """A numeric value."""

    def __init__(self, value):
        self.value = value

    def type_name(self):
        return "number"

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"


class PrimitiveFunction(Value):
    """A built-in function implemented in Python."""

    def __init__(self, name, fn, min_args, max_args=None):
        self.name = name
        self.fn = fn
        self.min_args = min_args
        self.max_args = max_args

    def type_name(self):
        return "primitive function"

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
                f"Invalid arguments for '{self.name}': expected {expected}, got {n}"
            )
        for i, arg in enumerate(args):
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments for '{self.name}': argument {i + 1} "
                    f"must be a number, got {arg.type_name()}"
                )
        result = self.fn(*[arg.value for arg in args])
        return Number(result)

    def __str__(self):
        return f"<built-in function {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r})"


class LambdaFunction(Value):
    """A user-defined function with dynamic scoping and a captured environment."""

    def __init__(self, parameters, body, env):
        self.parameters = parameters
        self.body = body
        self.env = env

    def type_name(self):
        return "lambda function"

    def apply(self, args, caller_env):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} argument(s), "
                f"got {len(args)}"
            )
        # Lookup order: parameters > caller's environment (dynamic scoping)
        # > environment captured at definition time (closure).
        new_env = dict(self.env)
        new_env.update(caller_env)
        new_env.update(zip(self.parameters, args))
        return self.body.eval(new_env)

    def __str__(self):
        return f"<lambda ({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


class Expr:
    """Base class of abstract syntax tree nodes."""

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
        if isinstance(fn, PrimitiveFunction):
            return fn.apply(args)
        if isinstance(fn, LambdaFunction):
            return fn.apply(args, env)
        raise TypeError(f"{fn.type_name()} '{fn}' is not callable")

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression: `lambda p1, p2: body`."""

    def __init__(self, parameters, body):
        self.parameters = parameters
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def find_undefined(expr, env, bound=frozenset()):
    """Return the first name in expr that is neither in env nor a bound parameter."""
    if isinstance(expr, Name):
        if expr.string in env or expr.string in bound:
            return None
        return expr.string
    if isinstance(expr, CallExpr):
        found = find_undefined(expr.operator, env, bound)
        if found is not None:
            return found
        for operand in expr.operands:
            found = find_undefined(operand, env, bound)
            if found is not None:
                return found
        return None
    if isinstance(expr, LambdaExpr):
        return find_undefined(expr.body, env, bound | frozenset(expr.parameters))
    return None


def _make_primitives():
    return {
        "add": PrimitiveFunction("add", operator.add, 2, 2),
        "sub": PrimitiveFunction("sub", operator.sub, 2, 2),
        "mul": PrimitiveFunction("mul", operator.mul, 2, 2),
        "truediv": PrimitiveFunction("truediv", operator.truediv, 2, 2),
        "floordiv": PrimitiveFunction("floordiv", operator.floordiv, 2, 2),
        "mod": PrimitiveFunction("mod", operator.mod, 2, 2),
        "pow": PrimitiveFunction("pow", operator.pow, 2, 2),
        "abs": PrimitiveFunction("abs", abs, 1, 1),
        "max": PrimitiveFunction("max", lambda *xs: max(xs), 1, None),
        "min": PrimitiveFunction("min", lambda *xs: min(xs), 1, None),
        "int": PrimitiveFunction("int", int, 1, 1),
        "float": PrimitiveFunction("float", float, 1, 1),
    }


global_env = _make_primitives()
