import json
import sys
from typing import Callable, Dict, List, NamedTuple, Optional, TextIO, Tuple

from .checks import check_exchange
from .load import parse_document
from .model import MAX_FILE_BYTES, Finding, InputError

USAGE = "expected [--json] FILE..."
Reader = Callable[[str], bytes]
NL = chr(10)


class Options(NamedTuple):
    as_json: bool
    files: List[str]


def read_file(path: str) -> bytes:
    try:
        with open(path, "rb") as handle:
            data = handle.read(MAX_FILE_BYTES + 1)
    except OSError:
        raise InputError("cannot read the file")
    if len(data) > MAX_FILE_BYTES:
        raise InputError("the file is larger than %d bytes" % MAX_FILE_BYTES)
    return data


def parse_args(argv: List[str]) -> Options:
    as_json = False
    files: List[str] = []
    for arg in argv:
        if arg == "--json" and not as_json:
            as_json = True
        elif arg.startswith("--"):
            raise InputError(USAGE)
        else:
            files.append(arg)
    if not files:
        raise InputError(USAGE)
    return Options(as_json, files)


def main(argv: List[str], out: Optional[TextIO] = None, err: Optional[TextIO] = None, reader: Reader = read_file) -> int:
    out = out if out is not None else sys.stdout
    err = err if err is not None else sys.stderr
    current = ""
    found: List[Finding] = []
    summaries: List[Tuple[str, str, List[Tuple[str, str]]]] = []
    try:
        options = parse_args(argv)
        for path in options.files:
            current = path
            document = parse_document(reader(path))
            for exchange in document.exchanges:
                result = check_exchange(path, document, exchange)
                found.extend(result.findings)
                summaries.append((path, exchange.id, result.summary))
    except InputError as problem:
        err.write("error: %s%s%s" % (current + ": " if current else "", problem, NL))
        return 2
    errors = sum(1 for f in found if f.severity == "error")
    warnings = sum(1 for f in found if f.severity == "warning")
    line = "files: %d, exchanges: %d, errors: %d, warnings: %d" % (len(options.files), len(summaries), errors, warnings)
    if options.as_json:
        rows = [{"file": f.file, "exchange": f.exchange, "check": f.check, "severity": f.severity, "message": f.message} for f in found]
        exchanges = [{"file": path, "id": name, "summary": dict(figures)} for path, name, figures in summaries]
        out.write(json.dumps({"summary": line, "findings": rows, "exchanges": exchanges}, indent=2) + NL)
    else:
        text = "".join("%s:%s %s %s: %s" % (f.file, f.exchange, f.check, f.severity, f.message) + NL for f in found)
        for path, name, figures in summaries:
            text += "%s:%s summary: %s" % (path, name, " ".join("%s=%s" % (k, v.replace(" ", "")) for k, v in figures)) + NL
        out.write(text + line + NL)
    return 1 if errors else 0


def main_cli() -> int:
    return main(sys.argv[1:])
