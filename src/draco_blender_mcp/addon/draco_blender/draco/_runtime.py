"""Per-call runtime state shared between execute_code and the helpers."""

import contextlib
import io

STATE = {}  # survives between execute calls; scripts see it as `state`

_server = None
_images = []


def begin(server):
    global _server
    _server = server
    _images.clear()


def end():
    images = list(_images)
    _images.clear()
    return images


def server():
    if _server is None:
        raise RuntimeError("draco helpers only work inside an execute call")
    return _server


def add_image(path):
    _images.append(path)


@contextlib.contextmanager
def quiet():
    """Swallow operator/exporter log spam so it never reaches the model."""
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        yield
