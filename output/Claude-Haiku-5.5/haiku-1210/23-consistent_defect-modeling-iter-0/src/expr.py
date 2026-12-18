"""Expression AST, runtime values, evaluation and built-in functions."""

import operator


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


class PrimitiveFunction(Value):
    """A built-in function implemented in Python."""

    def __init__(self, name, fn, arity=None):
        self.name = name
        self.fn = fn
        self.arity = arity

    def apply(self, args):
        if self.arity is None:
            if len(args) < 1:
                raise TypeError(
                    f"Invalid arguments: {self.name} requires at least 1 argument"
                )
        elif len(args) != self.arity:
            raise TypeError(
                f"Invalid arguments: {self.name} expects {self.arity} "
                f"argument(s), got {len(args)}"
            )
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: {self.name} expects numeric arguments, "
                    f"got {_type_name(arg)}"
                )
        result = self.fn(*[arg.value for arg in args])
        return Number(result)

    def __str__(self):
        return f"<built-in function {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r}, {self.arity!r})"


class LambdaFunction(Value):
    """A user-defined function with a body and a captured environment."""

    def __init__(self, parameters, body, env):
        self.parameters = parameters
        self.body = body
        self.env = env

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


def _type_name(value):
    if isinstance(value, Number):
        return "number"
    if isinstance(value, (PrimitiveFunction, LambdaFunction)):
        return "function"
    return type(value).__name__


def _undefined_error(expr):
    if isinstance(expr, Name):
        return NameError(f"name '{expr.string}' is not defined")
    return NameError("expression has no value (undefined name)")


def _eval_operand(expr, env):
    value = expr.eval(env)
    if value is None:
        raise _undefined_error(expr)
    return value


def apply_value(fn, args, env):
    """Apply a function value to already-evaluated arguments.

    User-defined functions are evaluated in the caller's environment
    (dynamic scoping), extended with the captured closure bindings and
    the parameter bindings.
    """
    if isinstance(fn, PrimitiveFunction):
        return fn.apply(args)
    if isinstance(fn, LambdaFunction):
        if len(args) != len(fn.parameters):
            raise TypeError(
                f"Invalid arguments: {fn} expects {len(fn.parameters)} "
                f"argument(s), got {len(args)}"
            )
        new_env = dict(env)
        new_env.update(fn.env)
        new_env.update(zip(fn.parameters, args))
        result = fn.body.eval(new_env)
        if result is None:
            raise _undefined_error(fn.body)
        return result
    raise TypeError(f"Invalid arguments: {_type_name(fn)} is not callable")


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
    """A name reference. Evaluates to None if the name is not bound."""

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
        fn = _eval_operand(self.operator, env)
        args = [_eval_operand(op, env) for op in self.operands]
        return apply_value(fn, args, env)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression that creates a LambdaFunction."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


class Number_Expr_Placeholder:
    pass


def _make_builtins():
    return {
        'add': PrimitiveFunction('add', operator.add, 2),
        'sub': PrimitiveFunction('sub', operator.sub, 2),
        'mul': PrimitiveFunction('mul', operator.mul, 2),
        'truediv': PrimitiveFunction('truediv', operator.truediv, 2),
        'floordiv': PrimitiveFunction('floordiv', operator.floordiv, 2),
        'mod': PrimitiveFunction('mod', operator.mod, 2),
        'pow': PrimitiveFunction('pow', operator.pow, 2),
        'abs': PrimitiveFunction('abs', abs, 1),
        'max': PrimitiveFunction('max', max, None),
        'min': PrimitiveFunction('min', min, None),
        'int': PrimitiveFunction('int', int, 1),
        'float': PrimitiveFunction('float', float, 1),
    }


global_env = _make_builtins()
