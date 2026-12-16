"""Manifest parser for requirements.txt and pyproject.toml (PEP 621)."""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

_PEP503_RE = re.compile(r"[-_.]+")
_REQ_NAME_RE = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)")

# Common PyPI distribution names (PEP 503 normalized) -> normalized top-level import names.
DIST_TO_IMPORTS: dict[str, tuple[str, ...]] = {
    "attrs": ("attr", "attrs"),
    "beautifulsoup4": ("bs4",),
    "gitpython": ("git",),
    "google-api-python-client": ("googleapiclient",),
    "grpcio": ("grpc",),
    "msgpack-python": ("msgpack",),
    "mysqlclient": ("mysqldb",),
    "opencv-contrib-python": ("cv2",),
    "opencv-python": ("cv2",),
    "opencv-python-headless": ("cv2",),
    "pillow": ("pil",),
    "protobuf": ("google",),
    "psycopg2-binary": ("psycopg2",),
    "pycryptodome": ("crypto",),
    "pycryptodomex": ("cryptodome",),
    "pygithub": ("github",),
    "pyjwt": ("jwt",),
    "pynacl": ("nacl",),
    "pyopenssl": ("openssl",),
    "python-dateutil": ("dateutil",),
    "python-dotenv": ("dotenv",),
    "python-jose": ("jose",),
    "python-magic": ("magic",),
    "pyyaml": ("yaml",),
    "ruamel-yaml": ("ruamel",),
    "scikit-image": ("skimage",),
    "scikit-learn": ("sklearn",),
    "websocket-client": ("websocket",),
}


def normalize_package_name(name: str) -> str:
    """Normalize a distribution or import name per PEP 503."""
    return _PEP503_RE.sub("-", name.strip()).lower()


def candidate_import_names(dist_name: str) -> set[str]:
    """Return normalized top-level import names that a distribution may provide."""
    norm = normalize_package_name(dist_name)
    candidates = {norm}
    if norm in DIST_TO_IMPORTS:
        candidates.update(normalize_package_name(m) for m in DIST_TO_IMPORTS[norm])
    return candidates


@dataclass(frozen=True)
class DeclaredDependency:
    """A dependency declared in requirements.txt or pyproject.toml."""

    name: str
    normalized_name: str
    raw_spec: str
    source: str
    line: int | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "name": self.name,
            "normalized_name": self.normalized_name,
            "raw_spec": self.raw_spec,
            "source": self.source,
            "line": self.line,
        }


@dataclass(frozen=True)
class ManifestError:
    """Error encountered while reading or parsing a manifest file."""

    file: str
    message: str
    line: int | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "file": self.file,
            "message": self.message,
            "line": self.line,
        }


@dataclass
class ManifestResult:
    """Parsed dependencies and any manifest errors."""

    manifest_files: list[str] = field(default_factory=list)
    dependencies: list[DeclaredDependency] = field(default_factory=list)
    errors: list[ManifestError] = field(default_factory=list)


def extract_package_name(spec: str) -> str | None:
    """Extract the distribution name from a PEP 508 / requirements.txt specifier."""
    cleaned = spec.split(";", 1)[0].strip()
    if not cleaned:
        return None
    if "@" in cleaned:
        cleaned = cleaned.split("@", 1)[0].strip()
    if "[" in cleaned:
        cleaned = cleaned.split("[", 1)[0].strip()
    match = _REQ_NAME_RE.match(cleaned)
    if not match:
        return None
    return match.group(1)


def _strip_inline_comment(line: str) -> str:
    # Strip '#' comments when preceded by whitespace or at start of line
    if line.lstrip().startswith("#"):
        return ""
    match = re.search(r"\s+#", line)
    if match:
        return line[: match.start()].rstrip()
    return line.rstrip()


def parse_requirements_txt(
    path: Path,
    _visited: set[Path] | None = None,
) -> ManifestResult:
    """Parse a requirements.txt file into DeclaredDependency records."""
    resolved = path.resolve()
    visited = _visited if _visited is not None else set()
    result = ManifestResult()

    if resolved in visited:
        return result
    visited.add(resolved)

    if not resolved.is_file():
        result.errors.append(
            ManifestError(file=str(path), message="requirements.txt file not found")
        )
        return result

    result.manifest_files.append(str(resolved))
    try:
        raw_text = resolved.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        result.errors.append(ManifestError(file=str(resolved), message=str(exc)))
        return result

    # Join line continuations
    raw_lines = raw_text.splitlines()
    logical_lines: list[tuple[int, str]] = []
    buf = ""
    start_lineno = 1
    for idx, raw_line in enumerate(raw_lines, start=1):
        stripped = raw_line.rstrip()
        if not buf:
            start_lineno = idx
        if stripped.endswith("\\"):
            buf += stripped[:-1] + " "
        else:
            buf += stripped
            logical_lines.append((start_lineno, buf))
            buf = ""
    if buf:
        logical_lines.append((start_lineno, buf))

    for lineno, line in logical_lines:
        clean = _strip_inline_comment(line).strip()
        if not clean:
            continue

        if clean.startswith(("-r ", "--requirement ")):
            inc = clean.split(None, 1)[1].strip()
            inc_path = (resolved.parent / inc).resolve()
            nested = parse_requirements_txt(inc_path, _visited=visited)
            result.manifest_files.extend(nested.manifest_files)
            result.dependencies.extend(nested.dependencies)
            result.errors.extend(nested.errors)
            continue

        if clean.startswith("-"):
            # Skip pip options such as -e, --index-url, --extra-index-url, --hash, etc.
            continue

        pkg_name = extract_package_name(clean)
        if pkg_name is None:
            result.errors.append(
                ManifestError(
                    file=str(resolved),
                    message=f"Could not parse requirement: {clean!r}",
                    line=lineno,
                )
            )
            continue

        result.dependencies.append(
            DeclaredDependency(
                name=pkg_name,
                normalized_name=normalize_package_name(pkg_name),
                raw_spec=clean,
                source=str(resolved),
                line=lineno,
            )
        )

    return result


def parse_pyproject_toml(path: Path) -> ManifestResult:
    """Parse PEP 621 [project].dependencies from pyproject.toml."""
    resolved = path.resolve()
    result = ManifestResult()

    if not resolved.is_file():
        result.errors.append(
            ManifestError(file=str(path), message="pyproject.toml file not found")
        )
        return result

    result.manifest_files.append(str(resolved))
    try:
        raw_text = resolved.read_text(encoding="utf-8")
        data = tomllib.loads(raw_text)
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as exc:
        result.errors.append(ManifestError(file=str(resolved), message=str(exc)))
        return result

    project = data.get("project")
    if project is None:
        return result
    if not isinstance(project, dict):
        result.errors.append(
            ManifestError(file=str(resolved), message="[project] must be a table")
        )
        return result

    deps = project.get("dependencies", [])
    if not isinstance(deps, list) or not all(isinstance(d, str) for d in deps):
        result.errors.append(
            ManifestError(
                file=str(resolved),
                message="[project].dependencies must be a list of strings",
            )
        )
        return result

    for spec in deps:
        pkg_name = extract_package_name(spec)
        if pkg_name is None:
            result.errors.append(
                ManifestError(
                    file=str(resolved),
                    message=f"Could not parse PEP 621 dependency: {spec!r}",
                )
            )
            continue
        result.dependencies.append(
            DeclaredDependency(
                name=pkg_name,
                normalized_name=normalize_package_name(pkg_name),
                raw_spec=spec,
                source=str(resolved),
                line=None,
            )
        )

    return result


def discover_and_parse_manifests(
    target_paths: list[Path],
    requirements_paths: list[Path] | None = None,
    pyproject_paths: list[Path] | None = None,
) -> ManifestResult:
    """Discover or use explicit requirements.txt and pyproject.toml files."""
    combined = ManifestResult()

    req_files: list[Path] = []
    pyp_files: list[Path] = []

    if requirements_paths is not None or pyproject_paths is not None:
        req_files.extend(requirements_paths or [])
        pyp_files.extend(pyproject_paths or [])
    else:
        seen_dirs: set[Path] = set()
        for raw_target in target_paths:
            resolved = raw_target.resolve()
            base_dir = resolved.parent if resolved.is_file() else resolved
            if not base_dir.is_dir() or base_dir in seen_dirs:
                continue
            seen_dirs.add(base_dir)
            req = base_dir / "requirements.txt"
            pyp = base_dir / "pyproject.toml"
            if req.is_file():
                req_files.append(req)
            if pyp.is_file():
                pyp_files.append(pyp)

    for req in req_files:
        res = parse_requirements_txt(req)
        combined.manifest_files.extend(res.manifest_files)
        combined.dependencies.extend(res.dependencies)
        combined.errors.extend(res.errors)

    for pyp in pyp_files:
        res = parse_pyproject_toml(pyp)
        combined.manifest_files.extend(res.manifest_files)
        combined.dependencies.extend(res.dependencies)
        combined.errors.extend(res.errors)

    return combined
