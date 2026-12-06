import sys
from typing import Dict, List, Optional

from . import rules
from .expiry import check_expiry
from .mapping import check_boundaries, check_mapping
from .model import Finding, InputError, render, show
from .readers import load_bars, load_contracts, load_holidays, load_mapping

FLAGS = ("--contracts", "--holidays", "--mapping", "--bars")


def parse_args(argv: List[str]) -> Optional[Dict[str, str]]:
    paths: Dict[str, str] = {}
    i = 0
    while i < len(argv):
        if argv[i] not in FLAGS or argv[i] in paths or i + 1 >= len(argv) or argv[i + 1] == "":
            return None
        paths[argv[i]] = argv[i + 1]
        i += 2
    if "--contracts" not in paths or "--holidays" not in paths or ("--bars" in paths and "--mapping" not in paths):
        return None
    return paths


def read_text(path: str) -> str:
    try:
        with open(path, "rb") as fh:
            blob = fh.read(rules.MAX_BYTES + 1)
    except OSError:
        raise InputError("%s: cannot read the file" % show(path))
    if len(blob) > rules.MAX_BYTES:
        raise InputError("%s: the file is too large (limit is %d bytes)" % (show(path), rules.MAX_BYTES))
    try:
        return blob.decode("utf-8")
    except UnicodeDecodeError:
        raise InputError("%s: the file is not UTF-8 text" % show(path))


def check_texts(texts: Dict[str, str], names: Dict[str, str]) -> List[Finding]:
    holidays = load_holidays(texts["--holidays"], names["--holidays"])
    contracts = load_contracts(texts["--contracts"], names["--contracts"])
    found = check_expiry(contracts, holidays, names["--contracts"])
    if "--mapping" in texts:
        doc = load_mapping(texts["--mapping"], names["--mapping"])
        found.extend(check_mapping(doc, names["--mapping"]))
        if "--bars" in texts:
            bars = load_bars(texts["--bars"], names["--bars"])
            found.extend(check_boundaries(doc, contracts, bars, holidays, names["--mapping"], names["--bars"]))
    found.sort(key=lambda f: rules.ID_ORDER.index(f.check))
    return found


def main(argv: List[str]) -> int:
    paths = parse_args(argv)
    if paths is None:
        sys.stderr.write(rules.USAGE + chr(10))
        return 2
    try:
        texts = {flag: read_text(path) for flag, path in paths.items()}
        names = {flag: path.replace(chr(92), "/").split("/")[-1] for flag, path in paths.items()}
        found = check_texts(texts, names)
    except InputError as exc:
        sys.stderr.write("error: %s%s" % (exc, chr(10)))
        return 2
    sys.stdout.write(render(found, rules.ID_ORDER))
    return 1 if any(f.severity == "error" for f in found) else 0


def main_cli() -> int:
    """Console-script entry point: run main() on the process arguments."""
    return main(sys.argv[1:])
