"""Standardised IPA layer used by the new ``g2p-standard`` output mode.

The existing rule-table IPA output is intentionally kept byte-for-byte as it was:
models, tests and corpora depend on its conventions.  This module is a separate,
opt-in normalisation pass that turns that IPA into a single regular IPA spelling
before the reversible WorldBet universal representation is built from it.

Regularisation is deliberately conservative: it canonicalises equivalent
spellings and Unicode forms (ASCII g -> script g, tie-bar affricates, ligatures,
colon length, NFC composition) without dropping distinctions or rewriting the
language rule tables.
"""
from __future__ import annotations

import unicodedata

from .normalizer import tie_affricates

STANDARD_IPA = "g2p-standard"

# ASCII symbols that are commonly used as shorthand in IPA tables.
_ASCII_TO_IPA = str.maketrans({
    "g": "\u0261",   # LATIN SMALL LETTER SCRIPT G
    ":": "\u02d0",   # MODIFIER LETTER TRIANGULAR COLON (length)
    "'": "\u02bc",   # MODIFIER LETTER APOSTROPHE (ejective / glottalisation)
})


def standardize_ipa(text: str) -> str:
    """Return regularised IPA for ``text``.

    Idempotent: applying it twice gives the same result.  It deliberately keeps
    tone bars, prenasal superscripts and common diacritics; only equivalent
    spellings are merged.
    """
    if not text:
        return text
    # Work in NFD so equivalent combining-mark orderings compare equal, then
    # normalise tie bars and ASCII shorthand before composing back to NFC.
    s = unicodedata.normalize("NFD", text)
    s = s.replace("\u035c", "\u0361")       # combining double breve below -> tie bar
    s = s.translate(_ASCII_TO_IPA)
    # tie_affricates expects composed input and adds the canonical tie bar.
    s = unicodedata.normalize("NFC", s)
    s = tie_affricates(s)
    return unicodedata.normalize("NFC", s)


def standardize_unit(unit: str) -> str:
    """Standardise one G2P phoneme unit, preserving its sequence structure."""
    return standardize_ipa(unit)
