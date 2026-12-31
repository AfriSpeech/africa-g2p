"""africa-g2p: rule-based grapheme-to-phoneme conversion for African languages."""
from .codeswitch import (convert_codeswitch, load_codeswitch_dict,
                         load_merged_lexicons, load_host_vocab,
                         spell_initialism, ALPHABET_IPA, FRANCOPHONE_LANGS)
from .convert import (GraphemeConverter, UNIVERSAL, UNIVERSAL_V2, WORLDBET, convert_lang,
                      convert_to_ipa, from_ipa, roundtrip,
                      universal_fallback)
from .fallback import fold_unaccented
from .english import ENGLISH_CODES, EnglishG2P, EspeakUnavailable
from .g2p import G2P, g2p
from .pipeline import AfricaPipeline
from .standard import STANDARD_IPA
from .loader import available_languages, registry, LanguageNotFoundError

# Single-sourced from the installed package metadata so it cannot drift from
# pyproject.toml again: this constant sat at 0.1.0 through the 0.1.1 and 0.2.0
# releases, and anything recording it — a dataset card, a provenance log — wrote
# down the wrong version.
try:  # pragma: no cover - trivial
    from importlib.metadata import PackageNotFoundError, version as _pkg_version

    __version__ = _pkg_version("africa-g2p")
except Exception:  # not installed (running from a source checkout)
    __version__ = "0.6.1"

__all__ = [
    "AfricaPipeline",
    "G2P",
    "g2p",
    "GraphemeConverter",
    "from_ipa",
    "roundtrip",
    "convert_lang",
    "convert_to_ipa",
    "UNIVERSAL",
    "UNIVERSAL_V2",
    "WORLDBET",
    "STANDARD_IPA",
    "universal_fallback",
    "fold_unaccented",
    "EnglishG2P",
    "EspeakUnavailable",
    "ENGLISH_CODES",
    "available_languages",
    "registry",
    "LanguageNotFoundError",
]
