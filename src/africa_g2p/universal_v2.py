"""Test language-specific reversible UNIVERSAL_V2 encoding.

UNIVERSAL_V2 maps every standardised IPA character to a unique, visually related
Latin letter using accented variants.  Language-specific grapheme tables then add
marker glyphs only where two native graphemes in the same language are homophones,
so `lang -> UNIVERSAL_V2 -> lang` restores the original normalised lowercase spelling.
"""
from __future__ import annotations

import json
import unicodedata
from functools import lru_cache
from pathlib import Path
from typing import Dict, Tuple

from .loader import load_rules
from .fallback import FALLBACK_IPA
from .normalizer import normalize_text, tie_affricates
from .standard import standardize_ipa
from .worldbet import _BASE as _WB_BASE

_DATA = Path(__file__).resolve().parent / "data"
_LANG_DIR = Path(__file__).resolve().parent / "languages"

# non-ASCII Latin single-codepoint letters, grouped by their NFD base
_ALLOWED_POOL_FILE = _DATA / "universal_v2_gemma_pool.json"

# Extra single-token glyphs whose visual base is not their NFD base.
_SPECIAL_BASE = {
    "ƅ": "b", "ɓ": "b", "ʙ": "b", "ß": "b", "ḅ": "b", "ｂ": "b",
    "ｖ": "v", "ʋ": "v", "ʌ": "v", "ⱱ": "v", "ṽ": "v", "ᴠ": "v",
    "ｑ": "q",
}
_VISUAL_CANDIDATES = {
    "b": ["ƅ", "ɓ", "ʙ", "ß", "ḅ", "ｂ"],
    "v": ["ｖ", "ʋ", "ʌ", "ⱱ", "ṽ", "ᴠ"],
    "q": ["ｑ"],
}
_VISUAL_OVERRIDE = {
    "b": "ƅ", "v": "ｖ", "q": "ｑ", "ð": "ḏ",
    "ᵝ": "ß", "ḅ": "ｂ", "ṽ": "ᴠ",
    "̥": "°", "̊": "˚",
    "̀": "ˋ", "̂": "ˆ", "̃": "˜", "̆": "˘", "̈": "¨",
    "̤": "˝", "͈": "‖", "̠": "－", "̟": "＋",
    "̪": "⁀", "̯": "ˬ", "̵": "Ø",
}


def _candidate_chars():
    if _ALLOWED_POOL_FILE.exists():
        try:
            d = json.loads(_ALLOWED_POOL_FILE.read_text(encoding="utf-8"))
            chars = d.get("glyphs") if isinstance(d, dict) else d
            if chars:
                return [str(c) for c in chars if len(str(c)) == 1]
        except Exception:
            pass
    out = []
    for cp in list(range(0x00C0, 0x2C80)) + list(range(0xA720, 0xA800)) + list(range(0xAB30, 0xAB70)) + list(range(0x10780, 0x107C0)):
        ch = chr(cp)
        if unicodedata.category(ch) not in ("Ll", "Lu"):
            continue
        if "LATIN" not in unicodedata.name(ch, ""):
            continue
        dec = unicodedata.normalize("NFD", ch)
        if not dec:
            continue
        if dec[0].lower() not in "abcdefghijklmnopqrstuvwxyz":
            continue
        out.append(ch)
    return out


def _build_pool():
    pool = {}
    allowed = set(_candidate_chars())
    special = {"ƒ": "f"}
    for ch in allowed:
        dec = unicodedata.normalize("NFD", ch)
        if not dec:
            continue
        base = special.get(ch) or _SPECIAL_BASE.get(ch) or dec[0].lower()
        if base not in "abcdefghijklmnopqrstuvwxyz":
            continue
        pool.setdefault(base, []).append(ch)
    for k in pool:
        pool[k] = sorted(set(pool[k]), key=lambda c: (not c.islower(), c))
    return pool


def _all_ipa_chars() -> Dict[str, int]:
    counts: Dict[str, int] = {}
    for path in sorted(_LANG_DIR.glob("*.json")):
        try:
            d = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        for ipa in (d.get("graphemes") or {}).values():
            if not isinstance(ipa, str) or not ipa:
                continue
            s = standardize_ipa(tie_affricates(ipa))
            for c in s:
                counts[c] = counts.get(c, 0) + 1
    return counts


def _base_hint(ch: str) -> str | None:
    code = _WB_BASE.get(ch)
    if code:
        for c in code:
            if c.isalpha() and c.isascii():
                b = c.lower()
                if b == "q":
                    b = "k"
                if b in "abcdefghijklmnopqrstuvwxyz":
                    return b
    if ch.isalpha():
        dec = unicodedata.normalize("NFD", ch).lower()
        if dec and dec[0] in "abcdefghijklmnopqrstuvwxyz":
            return dec[0]
    return None


def _composite_counts():
    from collections import Counter
    import glob
    counts = Counter()
    for path in sorted(_LANG_DIR.glob("*.json")):
        try:
            d = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        for ipa in (d.get("graphemes") or {}).values():
            if not isinstance(ipa, str) or not ipa:
                continue
            t = standardize_ipa(tie_affricates(ipa))
            i = 0
            while i < len(t) - 1:
                if not unicodedata.combining(t[i]) and (unicodedata.combining(t[i + 1]) or t[i + 1] in "˥˦˧˨˩"):
                    j = i + 2
                    while j < len(t) and unicodedata.combining(t[j]):
                        j += 1
                    seq = t[i:j]
                    if 2 <= len(seq) <= 3:
                        counts[seq] += 1
                    i = j
                else:
                    i += 1
    return counts

@lru_cache(maxsize=1)
def _codebook():
    counts = _all_ipa_chars()
    allowed_list = _candidate_chars()
    allowed = set(allowed_list)
    pool = _build_pool()
    used = set()
    ipa_to_glyph: Dict[str, str] = {}
    glyph_to_ipa: Dict[str, str] = {}

    def assign(ipa: str, glyph: str):
        used.add(glyph)
        ipa_to_glyph[ipa] = glyph
        glyph_to_ipa[glyph] = ipa

    def base_candidates(base):
        out = []
        seen = set()
        for ch in _VISUAL_CANDIDATES.get(base, []) + pool.get(base, []):
            if ch in allowed and ch not in seen:
                seen.add(ch)
                out.append(ch)
        return out

    def take_any():
        # Consume from the largest remaining base pool first so scarce vowel
        # pools are preserved for vowel phonemes and vowel+diacritic composites.
        choices = []
        for b in sorted(pool):
            for ch in pool[b]:
                if ch in allowed and ch not in used:
                    choices.append((b, ch))
        if not choices:
            for ch in allowed_list:
                if ch not in used:
                    return None, ch
            raise RuntimeError("UNIVERSAL_V2 glyph pool exhausted")
        counts_by_base = {}
        for b, ch in choices:
            counts_by_base[b] = counts_by_base.get(b, 0) + 1
        best_b = max(counts_by_base, key=lambda b: (counts_by_base[b], -ord(b)))
        for b, ch in choices:
            if b == best_b:
                return b, ch
        return choices[0]

    # 1) exact IPA symbol itself whenever it is tokenizer-friendly and non-ASCII
    for ch in sorted(counts, key=lambda c: (-counts[c], ord(c))):
        if len(ch) == 1 and ord(ch) >= 128 and ch in allowed and ch not in used:
            assign(ch, ch)

    # 2) remaining IPA characters: prefer manual visual overrides, then same-base glyphs
    for ch in sorted(counts, key=lambda c: (-counts[c], ord(c))):
        if ch in ipa_to_glyph:
            continue
        glyph = None
        override = _VISUAL_OVERRIDE.get(ch)
        if override and override in allowed and override not in used:
            glyph = override
        if glyph is None:
            base = _base_hint(ch)
            if base:
                for cand in base_candidates(base):
                    if cand not in used:
                        glyph = cand
                        break
        if glyph is None:
            _, glyph = take_any()
        assign(ch, glyph)

    # 3) common base+combining-mark composites -> one glyph
    combo_counts = _composite_counts()
    selected = []
    for key in sorted(combo_counts, key=lambda x: (-combo_counts[x], x)):
        if key[1:] == "\u0303" or (len(key) == 2 and key[1] in "˥˦˧˨˩"):
            selected.append(key)
    selected_set = set(selected)
    for key in sorted(combo_counts, key=lambda x: (-combo_counts[x], x)):
        if key in selected_set or "\u0361" in key:
            continue
        selected.append(key); selected_set.add(key)
    selected = selected[:60]
    comp_to_glyph: Dict[str, str] = {}
    for seq in selected:
        base = _base_hint(seq[0])
        if not base:
            continue
        glyph = None
        for cand in base_candidates(base):
            if cand not in used:
                glyph = cand
                break
        if glyph is None:
            continue
        used.add(glyph)
        comp_to_glyph[seq] = glyph
        glyph_to_ipa[glyph] = seq

    # 4) reserve remaining glyphs for language-specific homophone markers
    remaining = []
    seen = set()
    for b in sorted(pool):
        for ch in pool[b]:
            if ch in allowed and ch not in used and ch not in seen:
                seen.add(ch); remaining.append(ch)
    for ch in allowed_list:
        if ch not in used and ch not in seen:
            seen.add(ch); remaining.append(ch)
    markers = remaining[:16]
    if len(markers) < 16:
        raise RuntimeError(f"UNIVERSAL_V2 marker pool too small: {len(markers)}")
    return ipa_to_glyph, comp_to_glyph, glyph_to_ipa, markers

def codebook():
    return _codebook()[0]


def composite_glyphs():
    return _codebook()[1]


def marker_glyphs():
    return _codebook()[3]


def _norm(text: str, lower: bool = True) -> str:
    if lower:
        text = text.lower()
    return unicodedata.normalize("NFC", text)


def _encode_ipa_chars(ipa: str) -> str:
    ipa_to_glyph, comp_to_glyph, _, _ = _codebook()
    s = unicodedata.normalize("NFC", ipa)
    comps = sorted(comp_to_glyph, key=len, reverse=True)
    out = []
    i = 0
    while i < len(s):
        for comp in comps:
            if s.startswith(comp, i):
                out.append(comp_to_glyph[comp]); i += len(comp); break
        else:
            out.append(ipa_to_glyph.get(s[i], s[i])); i += 1
    return "".join(out)



# Related-language fallbacks where the orthographies are close enough to reuse.
_FALLBACK_ALIASES = {
    "swc": "swh",   # Congo Swahili -> Swahili
}


def _generic_latin_graphemes():
    chars = set("abcdefghijklmnopqrstuvwxyz")
    chars.update(ch for ch in _candidate_chars() if ch.isalpha())
    out = {}
    for ch in sorted(chars):
        dec = unicodedata.normalize("NFD", ch)
        base = (dec[0].lower() if dec else ch)
        ipa = FALLBACK_IPA.get(ch) or FALLBACK_IPA.get(base) or base
        out[ch] = ipa
    return out


def _rules_for_language(lang: str):
    """Return (rules, fallback_kind). Uses aliases first, then a generic Latin table."""
    try:
        return load_rules(lang), "native"
    except Exception:
        pass
    alias = _FALLBACK_ALIASES.get(lang)
    alias_rules = None
    if alias:
        try:
            alias_rules = load_rules(alias)
        except Exception:
            alias_rules = None
    generic = _generic_latin_graphemes()
    if alias_rules is not None:
        g = dict(generic)
        g.update(alias_rules.get("graphemes") or {})
        rules = dict(alias_rules)
        rules["graphemes"] = g
        return rules, f"alias:{alias}"
    return {"code": lang, "graphemes": generic, "diacritics": {}}, "generic_latin"


def language_fallback_kind(lang: str):
    try:
        load_rules(lang)
        return "native"
    except Exception:
        return "alias:" + _FALLBACK_ALIASES[lang] if lang in _FALLBACK_ALIASES else "generic_latin"


def _language_table(lang: str):
    rules, _fallback_kind = _rules_for_language(lang)
    graphemes = rules.get("graphemes") or {}
    diacritics = rules.get("diacritics") or {}
    entries = {}
    def add(src, ipa):
        src = _norm(str(src), lower=True)
        if not src:
            return
        if not isinstance(ipa, str) or not ipa:
            return
        sipa = standardize_ipa(tie_affricates(ipa))
        if src not in entries:
            entries[src] = sipa
    for g, ipa in graphemes.items():
        add(g, ipa)
        for mark, suffix in diacritics.items():
            if isinstance(suffix, str):
                # only add if the source form is a plausible base+mark sequence
                add(str(g) + str(mark), str(ipa) + suffix)
    # deterministic order by source string
    src_keys = sorted(entries, key=lambda x: (-len(x), x))
    code_to_src = {}
    src_to_code = {}
    _, _, glyph_to_ipa, markers = _codebook()
    for src in sorted(entries):
        ipa = entries[src]
        base_code = _encode_ipa_chars(ipa)
        code = base_code
        if code in code_to_src and code_to_src[code] != src:
            for mi, m in enumerate(markers):
                cand = base_code + m
                if cand not in code_to_src:
                    code = cand
                    break
            else:
                # deterministic extension using pairs of markers if ever needed
                for mi in range(len(markers)):
                    for mj in range(len(markers)):
                        cand = base_code + markers[mi] + markers[mj]
                        if cand not in code_to_src:
                            code = cand
                            break
                    else:
                        continue
                    break
        if code in code_to_src and code_to_src[code] != src:
            raise RuntimeError(f"UNIVERSAL_V2 collision in {lang}: {src!r} vs {code_to_src[code]!r}")
        code_to_src[code] = src
        src_to_code[src] = code
    return src_keys, src_to_code, code_to_src


@lru_cache(maxsize=None)
def _get_lang(lang: str):
    return _language_table(lang)


_VIRTUAL = {"universal", "worldbet", "universal-v2"}


def encode_universal_v2(text: str, lang: str, *, lower: bool = True) -> str:
    if not lang or lang in _VIRTUAL:
        raise ValueError("UNIVERSAL_V2 encoding requires an explicit source language code")
    keys, src_to_code, code_to_src = _get_lang(lang)
    text = _norm(text, lower=lower)
    out = []
    i = 0
    n = len(text)
    while i < n:
        matched = None
        for k in keys:
            if text.startswith(k, i):
                matched = k
                break
        if matched is not None:
            out.append(src_to_code[matched])
            i += len(matched)
            continue
        ch = text[i]
        # punctuation, whitespace, digits and ASCII literals pass through untouched
        if unicodedata.category(ch)[0] in ("Z", "P", "S") or ch.isdigit() or ord(ch) < 128:
            out.append(ch)
        else:
            # unknown non-ASCII letter: keep literal; the decoder also preserves it
            out.append(ch)
        i += 1
    return "".join(out)


def decode_universal_v2(text: str, lang: str) -> str:
    if not lang or lang in _VIRTUAL:
        raise ValueError("UNIVERSAL_V2 decoding requires an explicit target language code")
    keys, src_to_code, code_to_src = _get_lang(lang)
    codes = sorted(code_to_src, key=lambda x: (-len(x), x))
    out = []
    i = 0
    n = len(text)
    while i < n:
        matched = None
        for code in codes:
            if text.startswith(code, i):
                matched = code
                break
        if matched is not None:
            out.append(code_to_src[matched])
            i += len(matched)
            continue
        ch = text[i]
        _, _, glyph_to_ipa, markers = _codebook()
        if ch in glyph_to_ipa or ch in markers:
            raise ValueError(
                f"UNIVERSAL_V2 code {ch!r} at position {i} is not valid for language {lang!r}; "
                "decode with the same language used to encode")
        out.append(ch)
        i += 1
    decoded = unicodedata.normalize("NFC", "".join(out))
    # Guard against decoding with the wrong language: the same language must
    # re-encode the decoded text to exactly the input UNIVERSAL_V2 stream.
    expected = unicodedata.normalize("NFC", text)
    if encode_universal_v2(decoded, lang) != expected:
        raise ValueError(
            f"UNIVERSAL_V2 stream does not round-trip for language {lang!r}; "
            "it was probably encoded with a different language")
    return decoded
