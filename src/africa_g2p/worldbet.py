"""Reversible WorldBet universal representation for standardised IPA.

The existing :data:`africa_g2p.convert.UNIVERSAL` majority-grapheme spelling is
left untouched.  This module provides a separate ``worldbet`` target:

    language -> g2p-standard IPA -> WorldBet token stream
    WorldBet token stream -> g2p-standard IPA -> language orthography

Design
------
* WorldBet base symbols from the WorldBet system are used wherever their codes
  are safe in plain ASCII text; common IPA modifiers use WorldBet-style
  modifier codes prefixed with ``~`` and joined with ``_`` (e.g. ``k_~w``,
  ``a_~9``).
* IPA symbols outside the small published English table use a deterministic
  codepoint token ``q`` + uppercase hex, so every IPA codepoint has a unique
  reversible code.
* Phoneme tokens are separated by ``|`` inside a word; spaces and punctuation
  remain word boundaries/punctuation.  This makes the stream unambiguous and
  therefore exactly reversible, including affricates versus consonant
  sequences.
"""
from __future__ import annotations

import re
import unicodedata
from typing import Dict, List

# Token separator inside words.  Kept out of every token code.
TOKEN_SEP = "|"

# Base IPA characters -> WorldBet-style ASCII codes.  Codes contain only
# characters that cannot be confused with sentence punctuation.  Where the
# published WorldBet table uses a punctuation code (?, ), @, &, ^, >, ...) it
# is kept only if the character is safe outside sentence punctuation; otherwise
# a short unambiguous alias is used.
_BASE: Dict[str, str] = {
    # stops / nasals / liquids / glides (published WorldBet where safe)
    "p": "p", "b": "b", "m": "m", "t": "t", "d": "d", "n": "n",
    "k": "k", "ɡ": "g", "g": "g", "ŋ": "N", "ʔ": "Q", "ɦ": "hv",
    "ɲ": "ny", "ɳ": "nr", "ɴ": "Nq", "ɱ": "M", "ɟ": "J", "c": "c",
    "ʈ": "tr", "ɖ": "dr", "q": "q", "ɢ": "Qq", "ʡ": "HQ", "ʕ": "Hv",
    "ħ": "hh", "ʜ": "Hh", "ʢ": "Hq", "ɓ": "bq", "ɗ": "dq", "ʄ": "Jq",
    "ɠ": "gq", "ƙ": "kq", "ʋ": "vh", "ɥ": "yh", "ɰ": "Mh", "ɹ": "9",
    "ɺ": "l9", "ɻ": "rq", "ɽ": "rl", "ɾ": "rx", "r": "r", "ʀ": "Rr",
    "ʁ": "R", "ʂ": "sr", "ʐ": "zr", "ɕ": "Cc", "ʑ": "Zz", "ç": "cH",
    "ʝ": "JH", "ʎ": "ly", "ʟ": "Lg", "ɬ": "hl", "ɮ": "zl", "ɫ": "ll",
    "ɭ": "lr", "β": "B", "ɸ": "P", "ɣ": "G", "χ": "X", "θ": "T",
    "ð": "D", "ʃ": "S", "ʒ": "Z", "f": "f", "v": "v", "s": "s", "z": "z",
    "x": "x", "h": "h", "l": "l", "j": "j", "w": "w", "ʍ": "W",
    # vowels
    "i": "i", "ɪ": "I", "e": "e", "ɛ": "E", "æ": "@", "a": "a",
    "ə": "&", "ɜ": "3", "ɐ": "6", "ɘ": "7", "ɵ": "Oc", "ø": "Ox",
    "œ": "OE", "ɶ": "AX", "ɑ": "A", "ɒ": "AV", "ʌ": "^", "ɔ": "O",
    "o": "o", "ʊ": "U", "u": "u", "ʉ": "Ux", "ɨ": "Ix", "ɯ": "Mx",
    "ɤ": "Rx", "y": "y", "ʏ": "Y",
    # clicks and other common symbols
    "ʘ": "pj", "ǀ": "j", "ǁ": "lj", "ǃ": "tj", "ǂ": "cj",
    "ʙ": "Bb", "ⱱ": "vb", "ʔ": "Q", "∅": "q0", "↓": "dn",
    "ˈ": "st", "ˌ": "st2", "̩": "sy", "̯": "ns",
    # prenasal and common superscript / modifier letters
    "ⁿ": "~n", "ᵐ": "~m", "ᵑ": "~N", "ᶮ": "~ny", "ᶯ": "~nr",
    "ᶢ": "~g", "ᵏ": "~k", "ᵡ": "~X", "ᵝ": "~B", "ᵇ": "~b",
    "ᵈ": "~d", "ᵍ": "~G", "ᵘ": "~u", "ᶬ": "~M", "ˀ": "~Q",
    # modifiers and diacritics (WorldBet style, ~ prefix keeps them unambiguous)
    "ʰ": "~h", "ʱ": "~Hv", "ʷ": "~w", "ʲ": "~j", "ˠ": "~2",
    "ˤ": "~ph", "ː": "~len", "ˑ": "~hlf", "̃": "~nas",
    "͡": "~tie", "͜": "~tie2", "̪": "~dent", "̺": "~apic",
    "̤": "~br", "̥": "~vo", "̊": "~vo2", "̟": "~adv", "̠": "~ret",
    "̞": "~low", "̝": "~rai", "̘": "~atr", "̙": "~rtr",
    "̩": "~syl", "̯": "~nsl", "̰": "~creak", "̆": "~short",
    "̈": "~cen", "͈": "~fort", "̭": "~lax", "̽": "~mid",
    "̵": "~bar", "̻": "~lam", "̼": "~lin", "͠": "~dblnas",
    "‿": "~link", "~": "~tilde", "_": "~under",
    # tone letters -> WorldBet tone levels (extra-high .. extra-low)
    "˥": "~9", "˦": "~7", "˧": "~5", "˨": "~3", "˩": "~1",
}

# Safe token characters.  Codes must not contain the separator or whitespace.
_SAFE_CODE = re.compile(r"^[A-Za-z0-9_<>@&^~#*+=%]+$")
_FALLBACK_CODE = re.compile(r"^q([0-9A-F]{4,6})$")
_TOKEN_CLUSTER = re.compile(r"[A-Za-z0-9_<>@&^~#*+=%|]+")
_FALLBACK_PREFIX = "q"

# Avoid duplicate aliases silently: first mapping wins for a code.
_CODE_TO_IPA: Dict[str, str] = {}
for _ipa, _code in _BASE.items():
    if not _SAFE_CODE.match(_code) or TOKEN_SEP in _code or "_" in _code:
        # A code containing "_" would be ambiguous with component joining;
        # replace it with a stable fallback code.
        _code = f"q{ord(_ipa):04X}"
    if _code in _CODE_TO_IPA and _CODE_TO_IPA[_code] != _ipa:
        _code = f"q{ord(_ipa):04X}"
    _BASE[_ipa] = _code
    _CODE_TO_IPA[_code] = _ipa


def _code_for(ch: str) -> str:
    code = _BASE.get(ch)
    if code:
        return code
    return f"q{ord(ch):04X}"


def encode_unit(ipa_unit: str) -> str:
    """Encode one standardised IPA unit as a single WorldBet token."""
    # NFD keeps composed vowels as base + combining mark, so every component
    # has its own WorldBet-style token.  Join components with "_".
    return "_".join(_code_for(ch) for ch in unicodedata.normalize("NFD", ipa_unit))


def decode_unit(token: str) -> str:
    """Decode one WorldBet token back to standardised IPA."""
    parts = token.split("_")
    chars: List[str] = []
    for code in parts:
        if not code:
            continue
        ipa = _CODE_TO_IPA.get(code)
        if ipa is None:
            m = _FALLBACK_CODE.match(code)
            if m:
                ipa = chr(int(m.group(1), 16))
            else:
                ipa = code
        chars.append(ipa)
    return unicodedata.normalize("NFC", "".join(chars))


def encode_units(units: List[str], sep: str = TOKEN_SEP) -> str:
    """Encode a list of IPA units and join with ``sep`` (default canonical ``|``)."""
    return sep.join(encode_unit(u) for u in units if u)


def decode_text(text: str) -> List[tuple]:
    """Decode a WorldBet stream into alternating (kind, text) pieces.

    ``kind`` is ``"ipa"`` for decoded phoneme text and ``"raw"`` for preserved
    punctuation/spaces.  The canonical stream uses ``|`` between phoneme
    tokens inside words; whitespace and non-token punctuation are preserved.
    """
    out: List[tuple] = []
    pos = 0
    for m in _TOKEN_CLUSTER.finditer(text):
        if m.start() > pos:
            out.append(("raw", text[pos:m.start()]))
        cluster = m.group(0)
        for token in cluster.split(TOKEN_SEP):
            if not token:
                continue
            out.append(("ipa", decode_unit(token)))
        pos = m.end()
    if pos < len(text):
        out.append(("raw", text[pos:]))
    return out


def decode_cluster(cluster: str) -> str:
    """Decode one word-like cluster (``token|token|...``) to IPA."""
    return "".join(decode_unit(t) for t in cluster.split(TOKEN_SEP) if t)


def tokenize_cluster(cluster: str) -> List[str]:
    """Split a WorldBet word cluster into tokens (for per-unit language mapping)."""
    return [t for t in cluster.split(TOKEN_SEP) if t]


def token_cluster_pattern() -> re.Pattern:
    return _TOKEN_CLUSTER
