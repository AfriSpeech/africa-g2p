import unicodedata
from pathlib import Path

import africa_g2p
from africa_g2p import UNIVERSAL_V2, convert_lang
from africa_g2p.loader import load_rules
from africa_g2p.universal_v2 import codebook, composite_glyphs, marker_glyphs, encode_universal_v2, decode_universal_v2, language_fallback_kind


def _norm(s):
    return unicodedata.normalize("NFC", s.lower())


def test_universal_v2_codebook_is_unique_and_visual_latin():
    cb = codebook()
    assert len(cb) == len(set(cb.values()))
    assert all(len(g) == 1 and ord(g) >= 128 for g in cb.values())
    assert len(marker_glyphs()) >= 16


def test_universal_v2_roundtrip_samples():
    samples = [
        ("twi", "Onyankopɔn"),
        ("twi", "dodoɔ"),
        ("twi", "hyɛɛ"),
        ("dyu", "kpako, sogo!"),
        ("seh", "Mulungu Mbuya alonga tenepa."),
        ("bui", "à â a a"),
    ]
    for lang, text in samples:
        v2 = convert_lang(text, lang, UNIVERSAL_V2)
        back = convert_lang(v2, UNIVERSAL_V2, lang)
        assert back == _norm(text), (lang, text, v2, back)


def test_universal_v2_all_language_grapheme_keys_roundtrip():
    total = 0
    lang_dir = Path(africa_g2p.__file__).resolve().parent / "languages"
    for path in sorted(lang_dir.glob("*.json")):
        code = path.stem
        rules = load_rules(code)
        for g, ipa in (rules.get("graphemes") or {}).items():
            if not isinstance(ipa, str) or not ipa:
                continue
            src = _norm(str(g))
            if not src:
                continue
            v2 = convert_lang(src, code, UNIVERSAL_V2)
            back = convert_lang(v2, UNIVERSAL_V2, code)
            assert back == src, (code, src, v2, back)
            total += 1
    assert total > 30000


def test_universal_v2_requires_explicit_language():
    import pytest
    for bad in ("", "universal", "worldbet", "universal-v2"):
        with pytest.raises(ValueError):
            encode_universal_v2("hello", bad)
        with pytest.raises(ValueError):
            decode_universal_v2("hello", bad)


def test_universal_v2_uses_tokenizer_friendly_pool():
    import json
    from pathlib import Path
    pool_file = Path(africa_g2p.__file__).resolve().parent / "data/universal_v2_gemma_pool.json"
    if pool_file.exists():
        allowed = set(json.loads(pool_file.read_text(encoding="utf-8"))["glyphs"])
        used = set(codebook().values()) | set(composite_glyphs().values()) | set(marker_glyphs())
        assert used <= allowed


def test_universal_v2_generic_fallback_for_missing_rule_languages():
    cases = [
        ("swc", "Habari yako, hujambo?"),
        ("wal", "Ta naa giyo?"),
        ("crs", "Bonzour, comment ou ye?"),
    ]
    assert language_fallback_kind("swc") == "alias:swh"
    assert language_fallback_kind("wal") == "generic_latin"
    assert language_fallback_kind("crs") == "generic_latin"
    for lang, text in cases:
        v2 = convert_lang(text, lang, UNIVERSAL_V2)
        assert convert_lang(v2, UNIVERSAL_V2, lang) == _norm(text)


def test_universal_v2_letter_glyphs_are_visually_related():
    from africa_g2p.universal_v2 import _base_hint, _VISUAL_OVERRIDE
    cb = codebook()
    allowed_special = set(_VISUAL_OVERRIDE.values()) | {"ƒ"}
    for ipa, glyph in cb.items():
        if glyph == ipa:
            continue
        if unicodedata.category(ipa)[0] != "L":
            continue
        if glyph in allowed_special:
            continue
        base = _base_hint(ipa)
        if base:
            glyph_base = unicodedata.normalize("NFD", glyph)[0].lower()
            assert glyph_base == base, (ipa, glyph, base, glyph_base)
