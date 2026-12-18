"""Expression tree, values, and evaluation for PyCombinator."""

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


class PrimitiveFunction(Value):
    """A built-in function implemented in Python."""

    def __init__(self, name, fn, arity=None):
        self.name = name
        self.fn = fn
        self.arity = arity

    def apply(self, args, caller_env):
        for a in args:
            if not isinstance(a, Number):
                raise TypeError(
                    f"Invalid arguments for {self.name}: expected numbers, "
                    f"got {type(a).__name__}")
        if self.arity is not None and len(args) != self.arity:
            raise TypeError(
                f"Invalid arguments for {self.name}: expected {self.arity} "
                f"argument(s), got {len(args)}")
        if self.arity is None and len(args) == 0:
            raise TypeError(f"Invalid arguments for {self.name}: no arguments given")
        try:
            result = self.fn(*[a.value for a in args])
        except TypeError as e:
            raise TypeError(f"Invalid arguments for {self.name}: {e}") from e
        return Number(result)

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r})"


class LambdaFunction(Value):
    """A user-defined function with its captured environment."""

    def __init__(self, parameters, body, env):
        self.parameters = parameters
        self.body = body
        self.env = env

    def apply(self, args, caller_env):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} argument(s), "
                f"got {len(args)}")
        # Dynamic scoping: start from the caller's environment, then apply the
        # closure's captured bindings (lexical capture), then the parameters.
        new_env = dict(caller_env)
        new_env.update(self.env)
        new_env.update(zip(self.parameters, args))
        return _eval_checked(self.body, new_env)

    def __str__(self):
        return f"<lambda ({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r})"


class Expr:
    """Base class of all expression nodes."""

    def eval(self, env):
        raise NotImplementedError


def _eval_checked(expr, env):
    """Evaluate expr and raise NameError if it refers to an undefined name."""
    value = expr.eval(env)
    if value is None:
        name = expr.string if isinstance(expr, Name) else "?"
        raise NameError(f"Undefined name: {name}")
    return value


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
        self.operands = operands

    def eval(self, env):
        fn = _eval_checked(self.operator, env)
        args = [_eval_checked(o, env) for o in self.operands]
        if not hasattr(fn, "apply"):
            raise TypeError(f"Invalid arguments: {fn} is not a function")
        return fn.apply(args, env)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    def __init__(self, parameters, body):
        self.parameters = parameters
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _make_primitives():
    binary = {
        "add": operator.add,
        "sub": operator.sub,
        "mul": operator.mul,
        "truediv": operator.truediv,
        "floordiv": operator.floordiv,
        "mod": operator.mod,
        "pow": operator.pow,
    }
    prims = {name: PrimitiveFunction(name, fn, 2) for name, fn in binary.items()}
    prims["abs"] = PrimitiveFunction("abs", abs, 1)
    prims["int"] = PrimitiveFunction("int", int, 1)
    prims["float"] = PrimitiveFunction("float", float, 1)
    prims["max"] = PrimitiveFunction("max", max, None)
    prims["min"] = PrimitiveFunction("min", min, None)
    return prims


global_env = _make_primitives()
