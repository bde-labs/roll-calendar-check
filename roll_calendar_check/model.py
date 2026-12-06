from typing import Dict, List, NamedTuple


class Finding(NamedTuple):
    check: str
    where: str
    severity: str
    message: str


class InputError(Exception):
    pass


def show(text: str, limit: int = 40) -> str:
    out = "".join(c if " " <= c <= "~" else "?" for c in text)
    return out if len(out) <= limit else out[:limit] + "..."


def render(found: List[Finding], order: tuple) -> str:
    lines = ["%s %s: %s: %s" % (f.check, f.where, f.severity, f.message) for f in found]
    counts: Dict[str, int] = {}
    kinds = {"error": 0, "warning": 0, "note": 0}
    for f in found:
        counts[f.check] = counts.get(f.check, 0) + 1
        kinds[f.severity] += 1
    detail = ", ".join("%s %d" % (c, counts[c]) for c in order if c in counts)
    lines.append("findings: %d errors, %d warnings, %d notes%s" % (kinds["error"], kinds["warning"], kinds["note"], " (" + detail + ")" if detail else ""))
    return chr(10).join(lines) + chr(10)
