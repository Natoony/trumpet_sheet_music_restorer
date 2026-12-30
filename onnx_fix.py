"""
Lets oemer's ONNX model load on current onnxruntime releases.

Four ConvTranspose layers in oemer's staff model use a padding of -1, which
newer onnxruntime rejects ("pads must not contain negative values"). With a
1x1 kernel and stride 2, the same output is pads=0 plus output_padding=1.
The model is rewritten in memory; no installed file is changed.
"""

NEGATIVE_ONE = 2**64 - 1  # -1 as an unsigned protobuf varint
_MODEL_GRAPH, _GRAPH_NODE, _NODE_OP, _NODE_ATTRIBUTE = 7, 1, 4, 5


def _read_varint(data, i):
    shift = value = 0
    while True:
        byte = data[i]
        i += 1
        value |= (byte & 127) << shift
        shift += 7
        if byte < 128:
            return value, i


def _varint(value):
    out = bytearray()
    while value > 127:
        out.append(value & 127 | 128)
        value >>= 7
    out.append(value)
    return bytes(out)


def _fields(data):
    """Yields (field number, payload or None, raw bytes) for each protobuf field."""
    i = 0
    while i < len(data):
        start = i
        tag, i = _read_varint(data, i)
        wire, payload = tag & 7, None
        if wire == 0:
            _, i = _read_varint(data, i)
        elif wire == 2:
            size, i = _read_varint(data, i)
            payload = data[i:i + size]
            i += size
        elif wire in (1, 5):
            i += 8 if wire == 1 else 4
        else:
            raise ValueError("Not an ONNX model")
        yield tag >> 3, payload, data[start:i]


def _message(number, payload):
    return _varint(number << 3 | 2) + _varint(len(payload)) + payload


def _ints_attribute(name, values):
    body = _message(1, name)
    body += b"".join(_varint(8 << 3) + _varint(v) for v in values)
    return body + _varint(20 << 3) + _varint(7)  # type = INTS


def _attribute_ints(attribute):
    values = []
    for number, payload, raw in _fields(attribute):
        if number != 8:
            continue
        if payload is None:
            _, i = _read_varint(raw, 0)
            values.append(_read_varint(raw, i)[0])
        else:
            i = 0
            while i < len(payload):
                value, i = _read_varint(payload, i)
                values.append(value)
    return values


def _fix_node(node):
    fields = list(_fields(node))
    if not any(n == _NODE_OP and p == b"ConvTranspose" for n, p, _ in fields):
        return node
    attributes = {}
    for number, payload, _ in fields:
        if number == _NODE_ATTRIBUTE:
            name = next(p for n, p, _ in _fields(payload) if n == 1)
            attributes[name] = payload
    pads = attributes.get(b"pads")
    if (pads is None or _attribute_ints(pads) != [0, 0, NEGATIVE_ONE, NEGATIVE_ONE]
            or _attribute_ints(attributes[b"kernel_shape"]) != [1, 1]
            or _attribute_ints(attributes[b"strides"]) != [2, 2]):
        return node
    out = b"".join(
        raw for number, payload, raw in fields
        if not (number == _NODE_ATTRIBUTE and payload == pads)
    )
    out += _message(_NODE_ATTRIBUTE, _ints_attribute(b"pads", [0, 0, 0, 0]))
    out += _message(_NODE_ATTRIBUTE, _ints_attribute(b"output_padding", [1, 1]))
    return out


def fix_onnx_model(model: bytes) -> bytes:
    """Returns the model with the unsupported padding rewritten."""
    out = []
    for number, payload, raw in _fields(model):
        if number == _MODEL_GRAPH:
            graph = b"".join(
                _message(n, _fix_node(p)) if n == _GRAPH_NODE else r
                for n, p, r in _fields(payload)
            )
            raw = _message(number, graph)
        out.append(raw)
    return b"".join(out)


def patch_onnxruntime() -> None:
    """Retries a failed model load with the repaired model."""
    import onnxruntime as rt

    original = rt.InferenceSession

    def session(path_or_bytes, *args, **kwargs):
        try:
            return original(path_or_bytes, *args, **kwargs)
        except Exception as exc:
            if "negative values" not in str(exc):
                raise
            with open(path_or_bytes, "rb") as handle:
                return original(fix_onnx_model(handle.read()), *args, **kwargs)

    rt.InferenceSession = session