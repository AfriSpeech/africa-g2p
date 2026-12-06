"""Dictionary-based code-switching phonemization for African languages.

Converts English and French loanwords, nouns, and named entities embedded in
African-language text into English/French IPA (espeak-ng) while preserving the
surrounding words in native African G2P.

Priority order per word, highest first:

1. **Initialisms** — all-caps letter sequences (``USA``, ``FAQ``) and dotted
   forms (``U.S.A``, ``U.K``, with or without the trailing stop) are spelled
   letter-by-letter with English letter names (:data:`ALPHABET_IPA`), as one
   continuous IPA chunk. Digit-prefixed time abbreviations (``6am``, ``9 p.m.``,
   ``2 AM``) spell their letters the same way (the digits pass through for the
   caller's number handling).
2. **Host vocabulary** — a word the host language itself uses (seen in that
   language's own transcripts, shipped in ``host_vocab.tsv.gz``) is read with
   the host G2P, matching how the model was trained. This stops look-alike
   lexicon entries from capturing host words (Twi ``bu`` vs French *bu*,
   Twi ``ase`` vs French *-ase*).
3. **Code-switch lexicons** — longest-match phrase lookup (up to 5 words) over
   the enabled lexicons. Phrases present in both lexicons resolve in favour of
   the language tied to the host's region (:data:`FRANCOPHONE_LANGS`).
4. **Host G2P** — everything else.
"""
from __future__ import annotations

import gzip
import re
from functools import lru_cache
from pathlib import Path

_DATA_DIR = Path(__file__).resolve().parent / "data"
_LEXICON_DIR = _DATA_DIR
_LEXICON_FILES = {"en": ("codeswitch_en.tsv", "codeswitch_en.tsv.gz"),
                  "fr": ("codeswitch_fr.tsv", "codeswitch_fr.tsv.gz")}
_HOST_VOCAB_GZ = _DATA_DIR / "host_vocab.tsv.gz"

_PUNCT_RE = re.compile(r"^(\W*)(.*?)(\W*)$", re.DOTALL)
_INITIALISM = re.compile(r"^[A-Z]{2,}$")
_INITIALISM_DOTS = re.compile(r"^([A-Z]\.)+[A-Z]?\.?$")
_TIME_ABBREV = re.compile(r"^(\d+)\s*(am|pm|a\.m\.|p\.m\.)$", re.IGNORECASE)
_STRIP = ".,!?;:()[]{}\"'“”‘’«»"

# English letter names, one continuous IPA chunk per abbreviation. Chosen for
# the IPA inventory the African tables and the released models share: j, ɛ,
# tʃ, dʒ and ʌ are all present.
ALPHABET_IPA = {
    "a": "ej", "b": "bi", "c": "si", "d": "di", "e": "i", "f": "ɛf",
    "g": "dʒi", "h": "etʃ", "i": "aj", "j": "dʒej", "k": "kej", "l": "ɛl",
    "m": "ɛm", "n": "ɛn", "o": "ow", "p": "pi", "q": "kju", "r": "ar",
    "s": "ɛs", "t": "ti", "u": "ju", "v": "vi", "w": "dʌbəlju", "x": "ɛks",
    "y": "waj", "z": "zi",
}

# Host languages whose country's language is French: code-switch phrases present
# in both lexicons resolve in favour of French for these hosts, English otherwise.
FRANCOPHONE_LANGS = frozenset({
    "ajg", "bas", "bci", "bum", "daf", "dua", "dyu", "ewo", "fon", "guw", "gxx",
    "kbp", "kin", "lin", "lub", "mlg", "mos", "ngb", "nnb", "run", "sag", "shr",
    "sop", "tll", "tui", "wol",
})

# Exact IPA for the digit-prefixed time-abbreviation letter runs: single
# continuous chunks (never "aɪ" + "ɛm" as separate words).
AMPM_IPA = {"am": "ejɛm", "pm": "piɛm"}


def _strip_punct(w: str) -> tuple[str, str, str]:
    m = _PUNCT_RE.match(w)
    return m.group(1), m.group(2), m.group(3)


def spell_initialism(word: str) -> str | None:
    """IPA for an all-caps initialism (``USA``, ``FAQ``, ``U.S.A``, ``U.K``),
    or ``None`` when `word` is not one. Letters join into one continuous chunk."""
    core = word
    if not (_INITIALISM.match(core) or _INITIALISM_DOTS.match(core)):
        return None
    bare = core.replace(".", "").lower()
    if len(bare) < 2 or not all(ch in ALPHABET_IPA for ch in bare):
        return None
    return "".join(ALPHABET_IPA[ch] for ch in bare)


def _time_abbrev_ipa(word: str) -> str | None:
    """``6am`` / ``9 p.m.`` -> digits passthrough + English letter names
    (``6`` + ``ejɛm``), or ``None`` when `word` is not a time abbreviation."""
    m = _TIME_ABBREV.match(word)
    if not m:
        return None
    letters = m.group(2).replace(".", "").lower()
    if letters not in ("am", "pm") or not all(ch in ALPHABET_IPA for ch in letters):
        return None
    return m.group(1) + "".join(ALPHABET_IPA[ch] for ch in letters)


@lru_cache(maxsize=4)
def load_codeswitch_dict(path: str | Path | None = None,
                         lang: str = "en") -> dict[str, str]:
    """Load a code-switching lexicon (word/phrase -> espeak IPA).

    `lang` selects the bundled lexicon ("en" or "fr"); `path` overrides it.
    """
    if path:
        p = Path(path)
    else:
        names = _LEXICON_FILES.get(lang, _LEXICON_FILES["en"])
        p = _LEXICON_DIR / names[0]
        if not p.exists():
            p = _LEXICON_DIR / names[1]
    if not p.exists():
        return {}
    lexicon: dict[str, str] = {}
    opener = gzip.open if p.suffix == ".gz" else open
    with opener(p, "rt", encoding="utf-8") as f:
        for line in f:
            parts = line.strip().split("\t")
            if len(parts) >= 2 and parts[0]:
                lexicon[parts[0].lower()] = parts[1]
    return lexicon


@lru_cache(maxsize=1)
def load_host_vocab(path: str | Path | None = None) -> dict[str, frozenset[str]]:
    """Per-language sets of host words that collide with code-switch lexicon keys.

    Built from AfriSpeech TTS transcripts: a word seen at least twice in a
    language's own text is read with that language's G2P, never with a lexicon
    entry. Loaded from ``host_vocab.tsv.gz`` (``lang<TAB>word`` per line)."""
    p = Path(path) if path else _HOST_VOCAB_GZ
    vocab: dict[str, set] = {}
    if not p.exists():
        return vocab
    with gzip.open(p, "rt", encoding="utf-8") as f:
        for line in f:
            parts = line.rstrip("\n").split("\t")
            if len(parts) == 2 and parts[0] and parts[1]:
                vocab.setdefault(parts[0], set()).add(parts[1])
    return {k: frozenset(v) for k, v in vocab.items()}


def load_merged_lexicons(host_lang: str, langs: tuple[str, ...] = ("en", "fr")
                         ) -> dict[str, str]:
    """English + French lexicons merged for host `host_lang`.

    Phrases present in both lexicons resolve in favour of the language tied to
    the host's region: French for :data:`FRANCOPHONE_LANGS` hosts (and the
    French host itself), English otherwise.
    """
    lexicons = {code: load_codeswitch_dict(lang=code) for code in langs}
    merged: dict[str, str] = {}
    if "en" in lexicons:
        merged.update(lexicons["en"])
    if "fr" in lexicons:
        if host_lang in FRANCOPHONE_LANGS or host_lang in ("fr", "fra", "fre", "f"):
            merged.update(lexicons["fr"])
        else:
            for k, v in lexicons["fr"].items():
                merged.setdefault(k, v)
    return merged


def convert_codeswitch(text: str, lang: str, lexicon: dict[str, str], g2p_func,
                       host_vocab: frozenset[str] | None = None,
                       protected: frozenset[int] | None = None,
                       ipa_overrides: dict[str, str] | None = None,
                       max_phrase: int = 5) -> str:
    """Phonemize `text` in `lang`, substituting words/phrases present in `lexicon`
    with their precomputed IPA, and routing other words to `g2p_func(word, lang)`.

    Per-token priority: exact-IPA `ipa_overrides` (caller expansions) >
    initialisms and digit-prefixed time abbreviations (letter names) >
    `host_vocab` (host G2P) > `lexicon` longest match > host G2P.

    `protected` token indices (from a caller's own expansion pass) skip the
    lexicon and take their IPA from `ipa_overrides`.
    """
    if not text.strip():
        return text
    hv = host_vocab if host_vocab is not None else frozenset()
    prot = protected if protected is not None else frozenset()
    ov = ipa_overrides or {}
    words = text.split()
    out: list[str] = []
    i = 0
    n = len(words)
    while i < n:
        lead, core, trail = _PUNCT_RE.match(words[i]).groups()
        low = core.lower()

        if i in prot:
            ipa = ov.get(low) or ""
            out.append(lead + (ipa or core) + trail)
            i += 1
            continue

        init = spell_initialism(core)
        if init:
            out.append(lead + init + trail)
            i += 1
            continue
        time_ipa = _time_abbrev_ipa(core)
        if not time_ipa and i > 0:
            # spaced form: "9 p.m." — the letters attach to a preceding number.
            # The trailing stop of "p.m." lives in `trail`, hence core + trail.
            prev_lead, prev_core, _ = _PUNCT_RE.match(words[i - 1]).groups()
            if re.fullmatch(r"\d+([.,]\d+)*", prev_core):
                # the digit is already emitted by its own token: keep letters only
                time_ipa = _time_abbrev_ipa(prev_core + core + trail)
                time_ipa = re.sub(r"^\d+", "", time_ipa or "")
        if time_ipa:
            out.append(lead + time_ipa + trail)
            i += 1
            continue

        if hv and low in hv:
            out.append(lead + g2p_func(core, lang) + trail)
            i += 1
            continue

        matched = False
        for k in range(max_phrase, 0, -1):
            if i + k <= n:
                window = words[i:i + k]
                lead, first_core, _ = _PUNCT_RE.match(window[0]).groups()
                _, last_core, trail = _PUNCT_RE.match(window[-1]).groups()
                if k == 1:
                    phrase_core = first_core.lower()
                else:
                    middle = [_PUNCT_RE.match(w).groups()[1].lower() for w in window[1:-1]]
                    phrase_core = " ".join([first_core.lower()] + middle + [last_core.lower()])

                if phrase_core in lexicon:
                    out.append(lead + lexicon[phrase_core] + trail)
                    i += k
                    matched = True
                    break
        if not matched:
            lead, core, trail = _PUNCT_RE.match(words[i]).groups()
            if core:
                out.append(lead + g2p_func(core, lang) + trail)
            else:
                out.append(words[i])
            i += 1
    return " ".join(out)
