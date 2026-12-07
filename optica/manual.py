"""Definición declarativa de un laminado por frente y espesores axiales."""

import ast
import operator

import numpy as np
from numpy.polynomial.polynomial import polyval2d

from .data import Calibration


_BINARY = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
           ast.Div: operator.truediv, ast.Pow: operator.pow}
_UNARY = {ast.UAdd: operator.pos, ast.USub: operator.neg}
_FUNCTIONS = {"sin": np.sin, "cos": np.cos, "tan": np.tan, "sqrt": np.sqrt,
              "abs": np.abs, "exp": np.exp, "log": np.log}


def _expression(text):
    """Compila solo aritmética numérica y funciones vectoriales declaradas."""
    if not isinstance(text, str) or len(text) > 1000:
        raise ValueError("expression_mm debe ser una fórmula de hasta 1000 caracteres")

    def compile_node(node):
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            value = float(node.value)
            if np.isfinite(value):
                return lambda variables: value
        if isinstance(node, ast.Name) and node.id in {"x", "y", "u", "v", "pi"}:
            return lambda variables: variables[node.id]
        if isinstance(node, ast.BinOp) and type(node.op) in _BINARY:
            operation = _BINARY[type(node.op)]
            left, right = compile_node(node.left), compile_node(node.right)
            return lambda variables: operation(left(variables), right(variables))
        if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY:
            operation, operand = _UNARY[type(node.op)], compile_node(node.operand)
            return lambda variables: operation(operand(variables))
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _FUNCTIONS
                and len(node.args) == 1 and not node.keywords):
            function, argument = _FUNCTIONS[node.func.id], compile_node(node.args[0])
            return lambda variables: function(argument(variables))
        raise ValueError("expression_mm admite x, y, u, v, pi, aritmética y funciones matemáticas declaradas")

    try:
        tree = ast.parse(text, mode="eval")
    except SyntaxError as error:
        raise ValueError("Sintaxis inválida en expression_mm") from error
    return compile_node(tree.body)


def _field(config, center, scale):
    if "expression_mm" in config:
        if "polynomial_mm" in config or "harmonics" in config:
            raise ValueError("Use expression_mm o polynomial_mm con armónicos por cada campo")
        formula = _expression(config["expression_mm"])

        def height(x, y):
            u, v = (x-center[0])/scale[0], (y-center[1])/scale[1]
            return formula({"x": x, "y": y, "u": u, "v": v, "pi": np.pi})

        return height
    coefficients = np.asarray(config["polynomial_mm"], float)
    if coefficients.ndim != 2 or not coefficients.size or not np.isfinite(coefficients).all():
        raise ValueError("polynomial_mm debe ser una matriz rectangular finita; [i][j] multiplica u^i v^j")
    harmonics = []
    for item in config.get("harmonics", []):
        term = np.asarray([item["amplitude_mm"], item["u_rad"], item["v_rad"], item.get("phase_rad", 0)], float)
        if not np.isfinite(term).all():
            raise ValueError("Los parámetros armónicos deben ser finitos")
        harmonics.append(term)

    def height(x, y):
        u, v = (x-center[0])/scale[0], (y-center[1])/scale[1]
        result = polyval2d(u, v, coefficients)
        for amplitude, ku, kv, phase in harmonics:
            result += amplitude * np.sin(ku*u+kv*v+phase)
        return result

    return height


def _grid(config, name):
    start, stop, points = config["min_mm"], config["max_mm"], config["points"]
    if (type(points) is not int or points < 1 or not np.isfinite([start, stop]).all()
            or (points == 1 and start != stop) or (points > 1 and start >= stop)):
        raise ValueError(f"Cuadrícula {name} inválida")
    return np.linspace(start, stop, points)


def manual_scene(config):
    """Construye el proveedor directo sin ejecutar expresiones como código."""
    x, y = _grid(config["x"], "x"), _grid(config["y"], "y")
    center = [(a[0]+a[-1])/2 for a in (x, y)]
    scale = [np.ptp(a)/2 if len(a) > 1 else 1. for a in (x, y)]
    layers = config["layers"]
    indices = [1., *(float(layer["index"]) for layer in layers), 1.]
    explicit = config.get("surfaces")
    if explicit is not None:
        if len(explicit) != len(layers)+1:
            raise ValueError("El número de superficies debe ser el número de capas más uno.")
        surfaces = [_field(surface, center, scale) for surface in explicit]
    else:
        front = _field(config["front"], center, scale)
        thickness = [_field(layer["thickness"], center, scale) for layer in layers]
        surfaces = [front]
        for count in range(1, len(layers)+1):
            def interface(x, y, count=count):
                return front(x, y) + sum(field(x, y) for field in thickness[:count])

            surfaces.append(interface)
    domain = config.get("domain", "rectangle")
    if domain not in {"rectangle", "ellipse"}:
        raise ValueError("domain admite rectangle o ellipse")

    def mask(x, y):
        if domain == "ellipse":
            return ((x-center[0])/scale[0])**2 + ((y-center[1])/scale[1])**2 <= 1
        return np.ones_like(x, dtype=bool)

    if explicit is not None:
        X, Y = np.meshgrid(x, y)
        inside = mask(X, Y)
        for j, layer in enumerate(layers):
            if "thickness" in layer:
                dx, dy = X[inside], Y[inside]
                declared = _field(layer["thickness"], center, scale)(dx, dy)
                actual = surfaces[j+1](dx, dy)-surfaces[j](dx, dy)
                if not np.allclose(declared, actual, atol=1e-5, rtol=1e-8):
                    raise ValueError(f"El espesor declarado de la capa {j+1} no coincide con la diferencia entre sus superficies.")
    return x, y, surfaces, mask, indices, Calibration(**config["calibration"])
