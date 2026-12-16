"""stubhttp: Stdlib Python 3 CLI for declarative offline HTTP mock servers."""

from stubhttp.cli import main
from stubhttp.server import RequestLogEntry, StubHTTPServer, create_server
from stubhttp.spec import Route, RouteSpec, SpecError, load_spec, validate_spec

__all__ = [
    "__version__",
    "Route",
    "RouteSpec",
    "SpecError",
    "load_spec",
    "validate_spec",
    "RequestLogEntry",
    "StubHTTPServer",
    "create_server",
    "main",
]

__version__ = "0.1.0"
