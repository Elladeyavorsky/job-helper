"""Claves repetidas de un YAML y rutas de campo dentro de él."""

import yaml

_MERGE_TAG = "tag:yaml.org,2002:merge"

# Nodo por recorrer: el nodo, su posición y si su clave repite otra del mismo mapa.
type _Entry = tuple[yaml.Node, tuple[int | str, ...], bool]


def repeated_key(root: yaml.Node) -> tuple[int | str, ...] | None:
    """Posición de la primera clave, en el orden del fichero, que repite otra."""
    pending: list[_Entry] = [(root, (), False)]
    visited: set[int] = set()
    while pending:
        node, location, repeated = pending.pop()
        if repeated:
            return location
        # Un alias es el mismo nodo que su ancla: se recorre una sola vez.
        if id(node) not in visited:
            visited.add(id(node))
            pending.extend(reversed(_children(node, location)))
    return None


def _children(node: yaml.Node, location: tuple[int | str, ...]) -> list[_Entry]:
    """Hijos de un nodo, en el orden del fichero."""
    if isinstance(node, yaml.SequenceNode):
        return [
            (item, (*location, index), False) for index, item in enumerate(node.value)
        ]
    if not isinstance(node, yaml.MappingNode):
        return []
    children: list[_Entry] = []
    keys: set[tuple[str, str]] = set()
    for key, value in node.value:
        if key.tag == _MERGE_TAG:
            # Lo fusionado pasa a este mapa: sus mapas se sitúan en la misma posición.
            merged = value.value if isinstance(value, yaml.SequenceNode) else [value]
            children.extend((item, location, False) for item in merged)
        elif isinstance(key, yaml.ScalarNode):
            identity = (key.tag, key.value)
            children.append((value, (*location, key.value), identity in keys))
            keys.add(identity)
    return children


def field_path(location: tuple[int | str, ...]) -> str:
    """Convierte la posición de Pydantic en una ruta como `searches[0].modality`."""
    path = ""
    for part in location:
        if isinstance(part, int):
            path += f"[{part}]"
        else:
            path += f".{part}" if path else part
    return path
