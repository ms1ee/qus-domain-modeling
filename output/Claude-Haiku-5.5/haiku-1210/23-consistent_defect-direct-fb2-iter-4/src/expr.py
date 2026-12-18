"""Expression AST nodes, runtime values, and built-in functions for PyCombinator."""

import operator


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


def _arity_text(min_args, max_args):
    if max_args is None:
        return f"at least {min_args}"
    if min_args == max_args:
        return str(min_args)
    return f"{min_args} to {max_args}"


class PrimitiveProcedure(Value):
    """A built-in function operating on numbers."""

    def __init__(self, name, fn, min_args, max_args=None):
        self.name = name
        self.fn = fn
        self.min_args = min_args
        self.max_args = max_args

    def apply(self, args):
        count = len(args)
        if count < self.min_args or (self.max_args is not None and count > self.max_args):
            raise TypeError(
                f"Invalid arguments: {self.name} expects "
                f"{_arity_text(self.min_args, self.max_args)} argument(s), got {count}"
            )
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: {self.name} expects numbers, got {arg}"
                )
        return Number(self.fn(*[arg.value for arg in args]))

    def __str__(self):
        return f"<built-in function {self.name}>"

    def __repr__(self):
        return f"PrimitiveProcedure({self.name!r})"


class LambdaFunction(Value):
    """A user-defined anonymous function (closure)."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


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
    """A variable or built-in function name. Evaluates to None if not bound."""

    def __init__(self, string):
        self.string = string

    def eval(self, env):
        return env.get(self.string)

    def __repr__(self):
        return f"Name({self.string!r})"


def _undefined(expr):
    name = expr.string if isinstance(expr, Name) else repr(expr)
    raise NameError(f"name '{name}' is not defined")


def _evaluate(expr, env):
    value = expr.eval(env)
    if value is None:
        _undefined(expr)
    return value


def apply_value(func, args, env=None):
    """Apply a function value to a list of argument values.

    Lambda bodies are evaluated in the caller's environment (dynamic scoping).
    Names not bound in the caller's environment fall back to the environment
    captured when the lambda was created (closures).
    """
    if isinstance(func, PrimitiveProcedure):
        return func.apply(args)
    if isinstance(func, LambdaFunction):
        if len(args) != len(func.parameters):
            raise TypeError(
                f"Invalid arguments: {func} expects {len(func.parameters)} "
                f"argument(s), got {len(args)}"
            )
        frame = dict(env) if env is not None else {}
        for name, value in func.env.items():
            frame.setdefault(name, value)
        frame.update(zip(func.parameters, args))
        result = func.body.eval(frame)
        if result is None:
            _undefined(func.body)
        return result
    raise TypeError(f"Invalid arguments: {func} is not a function")


class CallExpr(Expr):
    """A function call expression."""

    def __init__(self, operator, operands):
        self.operator = operator
        self.operands = list(operands)

    def eval(self, env):
        func = _evaluate(self.operator, env)
        args = [_evaluate(operand, env) for operand in self.operands]
        return apply_value(func, args, env)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """An anonymous function definition: lambda p1, p2: body."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _max(*args):
    return max(args)


def _min(*args):
    return min(args)


global_env = {
    'add': PrimitiveProcedure('add', operator.add, 2, 2),
    'sub': PrimitiveProcedure('sub', operator.sub, 2, 2),
    'mul': PrimitiveProcedure('mul', operator.mul, 2, 2),
    'truediv': PrimitiveProcedure('truediv', operator.truediv, 2, 2),
    'floordiv': PrimitiveProcedure('floordiv', operator.floordiv, 2, 2),
    'mod': PrimitiveProcedure('mod', operator.mod, 2, 2),
    'pow': PrimitiveProcedure('pow', pow, 2, 2),
    'abs': PrimitiveProcedure('abs', abs, 1, 1),
    'max': PrimitiveProcedure('max', _max, 1, None),
    'min': PrimitiveProcedure('min', _min, 1, None),
    'int': PrimitiveProcedure('int', int, 1, 1),
    'float': PrimitiveProcedure('float', float, 1, 1),
}
