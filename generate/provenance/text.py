"""Tokenisation shared by PRD items and code symbols.

Identifiers are split on snake_case and camelCase, lower-cased and lightly
stemmed so that ``avoid_groups``, ``AvoidanceGroup`` and "avoidance groups"
share terms. Numbers with two or more digits are kept as terms because PRD
values (435, 6000) often reappear as code constants.
"""
import re

_CAMEL = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")
_WORD = re.compile(r"[A-Za-z]+|\d+(?:\.\d+)?")

STOPWORDS = set("""
a an the and or of to in on for with by from as at is are be been being was were it its this that these those
which who whom whose when where while if then else than such so not no nor only also any all each every both
either neither can could may might must shall should will would do does did done has have had having
into onto over under via per about after before during between through within without upon
support supports supported supporting provide provides provided providing implement implements implemented
implementing include includes included including based use uses used using allow allows allowed
function functions module modules system systems feature features requirement requirements
e g eg ie etc via following following
self cls none true false return def class import from init str int float bool list dict set tuple
get set value values data info information result results item items type types new old
""".split())


# Canonical forms for common code / documentation abbreviations.
_ALIASES = {'qty': 'quantity', 'qtys': 'quantity', 'dist': 'distance', 'dept': 'department',
            'src': 'source', 'dest': 'destination', 'pos': 'position', 'coord': 'coordinate',
            'coords': 'coordinate', 'loc': 'location', 'min': 'minimum', 'max': 'maximum',
            'num': 'number', 'idx': 'index', 'cfg': 'configuration', 'calc': 'calculate',
            'km': 'kilometer', 'kms': 'kilometer', 'kilometre': 'kilometer', 'metre': 'meter'}


def stem(w):
    for suf in ("ations", "ation", "ings", "ing", "ies", "es", "s", "ed"):
        if len(w) > len(suf) + 3 and w.endswith(suf):
            if suf == "ies":
                return w[: -3] + "y"
            return w[: -len(suf)]
    return w


def split_identifier(name):
    parts = []
    for chunk in re.split(r"[_\W]+", name):
        if chunk:
            parts.extend(p for p in _CAMEL.split(chunk) if p)
    return parts


def terms(text):
    """Return the list of normalised terms in ``text`` (order kept, duplicates kept)."""
    out = []
    for tok in _WORD.findall(text or ""):
        if tok[0].isdigit():
            if len(tok.replace(".", "")) >= 2:
                out.append(tok)
            continue
        for part in split_identifier(tok):
            w = _ALIASES.get(part.lower(), part.lower())
            if len(w) < 3 or w in STOPWORDS:
                continue
            w = stem(w)
            if w in STOPWORDS:
                continue
            out.append(w)
    return out
