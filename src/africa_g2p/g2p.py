"""Core grapheme-to-phoneme engine.

The algorithm is greedy longest-match multigraph segmentation over a per-language
grapheme table, with trailing combining marks (tone, nasalization, length) mapped
separately as suprasegmentals. This suits the shallow, largely phonemic orthographies
documented in Hartell's *Alphabets of Africa* (UNESCO, 1993).
"""
from __future__ import annotations

import unicodedata
from typing import Dict, List, Optional

from .fallback import SPACING_TONE, fallback_ipa
from .loader import load_rules
from .standard import STANDARD_IPA, standardize_ipa
from .normalizer import (clean_ipa, fold_confusables, normalize_text, tie_affricates,
                         tokenize)


class G2P:
    """Grapheme-to-phoneme converter for a single language."""

    def __init__(self, code: str, *, output: str = "grapheme",
                 unknown: str = "passthrough", clean: bool = True,
                 strip_diacritics: bool = False, fallback: bool = True,
                 codeswitch: bool | dict[str, str] = False):
        """
        Args:
            code: ISO 639-3 language code with a rule file.
            output: what each phoneme unit is rendered as —
                    "grapheme" (default): the language's own writing units, e.g. ``ny``,
                    ``kp``, ``ɔ`` — a phonemic segmentation in native orthography, which
                    trains TTS/ASR models better than IPA. For non-Latin scripts this
                    yields the Latin romanisation when one is available (falling back to
                    the native script otherwise). Or
                    "ipa": International Phonetic Alphabet transcription; or
                    "g2p-standard": regularised IPA (canonical symbols, tie bars and
                    Unicode composition), used as the basis for WorldBet universal; or
                    "latin": romanise a non-Latin script to its Latin form (uses the
                    language's script→Latin map; Latin input passes through unchanged).
            unknown: how to treat a grapheme with no mapping —
                     "passthrough" (keep the character), "drop", or "mark" ().
            clean: IPA mode only — if True (default), guarantee the output holds only
                   phoneme symbols and IPA diacritics (strips any leaked orthographic
                   tone/accent marks).
            strip_diacritics: grapheme mode only — if True, remove orthographic
                   tone/accent marks (acute, grave, circumflex, …) from the native
                   output while keeping segmental letters (ɔ, ɛ, ŋ, dot-below) and
                   nasalization. Default False (preserve the written form exactly).
            fallback: IPA mode only — if True (default), a letter the language's chart
                   omits falls back to its conventional reading across African Latin
                   orthographies rather than being dropped. Alphabet charts are not
                   always complete (naw has no p, bud no e or o), and losing a phoneme
                   silently is worse than an error because the output still looks
                   plausible. The language's own rules always take precedence.
            codeswitch: when True (or a dict), convert embedded English loanwords,
                   nouns and named entities via the code-switching lexicon (espeak-ng IPA)
                   while preserving surrounding words in native African G2P.
        """
        if output not in ("ipa", "grapheme", "latin", STANDARD_IPA):
            raise ValueError("output must be 'ipa', 'grapheme', 'g2p-standard', or 'latin'")
        self.code = code
        self.output = output
        self.unknown = unknown
        self.clean = clean
        self.strip_diacritics = strip_diacritics
        self.fallback = fallback
        self.codeswitch = codeswitch
        self._build_tables(load_rules(code))

    @classmethod
    def from_rules(cls, rules: Dict, *, output: str = "ipa",
                   unknown: str = "passthrough", clean: bool = True,
                   strip_diacritics: bool = False, fallback: bool = True,
                   codeswitch: bool | dict[str, str] = False) -> "G2P":
        """Build a G2P from an in-memory rules dict rather than a language file.

        Used by the cross-language converter for its virtual ``"universal"`` language
        (the per-IPA majority grapheme set), which is not a file on disk.
        """
        if output not in ("ipa", "grapheme", "latin", STANDARD_IPA):
            raise ValueError("output must be 'ipa', 'grapheme', 'g2p-standard', or 'latin'")
        self = cls.__new__(cls)
        self.code = rules.get("code", "?")
        self.output = output
        self.unknown = unknown
        self.clean = clean
        self.strip_diacritics = strip_diacritics
        self.fallback = fallback
        self.codeswitch = codeswitch
        self._build_tables(rules)
        return self

    def _build_tables(self, rules: Dict) -> None:
        def _norm(k):
            return unicodedata.normalize("NFD", fold_confusables(str(k).lower()))

        # Grapheme table: base letters (no combining marks) -> IPA string.
        # Grapheme keys are lowercased + confusable-folded to match normalized input.
        # Values are normalised to one affricate spelling. The tables disagree — 126 of
        # 400 write `tʃ` where the rest write `t͡ʃ`, and a few carry the ligature `ʧ` —
        # and a model trained on the raw values would learn the same sound as two or
        # three separate symbols. Safe here because a value is one grapheme's realisation;
        # the same normalisation over converted text could tie two adjacent phonemes.
        self.graphemes: Dict[str, str] = {
            _norm(g): (tie_affricates(ipa) if self.output in ("ipa", STANDARD_IPA) else ipa)
            for g, ipa in rules["graphemes"].items()
        }
        # Romanization table: native-script unit -> Latin form (for output="latin").
        # Latin units map to themselves, so Latin input passes through unchanged.
        self.romanization: Dict[str, str] = {
            _norm(k): v for k, v in rules.get("romanization", {}).items()
        }
        # Segmentation inventory. For grapheme/latin output we also admit letters from
        # the ALPHABET row (and any romanization keys), so words segment fully even where
        # the phoneme table omitted a row. IPA output uses only mapped graphemes.
        self._keys = set(self.graphemes)
        if self.output in ("grapheme", "latin"):
            self._keys.update(self.romanization)
            for a in rules.get("alphabet", []):
                k = _norm(a)
                if k and not any(unicodedata.combining(c) for c in k):
                    self._keys.add(k)
        self._max_len = max((len(k) for k in self._keys), default=1)

        # Diacritic table: combining codepoint -> IPA suprasegmental suffix.
        self.diacritics: Dict[str, str] = dict(rules.get("diacritics", {}))

    # ------------------------------------------------------------------ public
    def convert(self, text: str, *, sep: str = "", lower: bool = True,
                codeswitch: bool | dict[str, str] | None = None,
                host_vocab: bool = True) -> str:
        """Convert a full text string to an IPA string.

        `codeswitch` (default: the constructor's value) routes embedded English
        and French loanwords through the bundled lexicons; `host_vocab` (default
        on) protects words the host language itself uses, so host G2P always
        wins over a lexicon entry."""
        cs = getattr(self, "codeswitch", False) if codeswitch is None else codeswitch
        if cs and self.output in ("ipa", STANDARD_IPA):
            from .codeswitch import (convert_codeswitch, load_codeswitch_dict,
                                     load_merged_lexicons, load_host_vocab)
            if isinstance(cs, dict):
                lexicon = cs
                hv = frozenset()
            else:
                lexicon = load_merged_lexicons(self.code)
                hv = load_host_vocab().get(self.code, frozenset()) if host_vocab else frozenset()
            if lexicon:
                return convert_codeswitch(
                    text, self.code, lexicon,
                    lambda w, l: self._convert_word(normalize_text(w, lower=lower), sep=sep),
                    host_vocab=hv
                )

        text = normalize_text(text, lower=lower)
        out: List[str] = []
        for tok in tokenize(text):
            if tok.is_word:
                out.append(self._convert_word(tok.text, sep=sep))
            else:
                out.append(tok.text)
        return "".join(out)

    def convert_word(self, word: str, *, sep: str = "", lower: bool = True) -> str:
        """Convert a single word (no tokenization) to IPA."""
        word = normalize_text(word, lower=lower)
        return self._convert_word(word, sep=sep)

    def phonemes(self, text: str, *, lower: bool = True,
                 punctuation: bool = True) -> List[str]:
        """Return a flat list of units for the text.

        Punctuation is kept by default, each mark as its own unit:

            >>> G2P("yor", output="ipa").phonemes("ṣé o wà?")
            ['ʃ', 'e˥', 'o', 'w', 'ä˩', '?']

        It used to be dropped silently, which is wrong for most of what this output feeds.
        Forced alignment needs the marks to place pauses; TTS needs them for phrasing; and
        an ASR model trained on stripped targets can never learn to emit them. Callers
        that genuinely want bare phonemes can pass ``punctuation=False`` — but they should
        be choosing that, rather than discovering it after training a model.

        Whitespace is never emitted: word boundaries are carried by the list itself.
        """
        text = normalize_text(text, lower=lower)
        units: List[str] = []
        for tok in tokenize(text):
            if tok.is_word:
                units.extend(self._segment(tok.text))
            elif punctuation:
                # Unicode punctuation only. A non-word run can also hold whitespace, a
                # stray combining mark with no base, or a digit; none of those are
                # punctuation and emitting them would put junk in the inventory.
                units.extend(c for c in tok.text
                             if unicodedata.category(c).startswith("P"))
        return units

    # ----------------------------------------------------------------- private
    def _convert_word(self, word: str, *, sep: str) -> str:
        return sep.join(self._segment(word))

    def _segment(self, word: str) -> List[str]:
        """Segment one word into a list of IPA units."""
        text = unicodedata.normalize("NFD", word)
        n = len(text)
        i = 0
        units: List[str] = []
        while i < n:
            match = self._longest_base_match(text, i, n)
            if match is None:
                ch = text[i]
                # Spacing tone bars carry tone, not a segment. They never attach to a base
                # letter, so without this each one counted as an unknown grapheme and the
                # Kru orthographies looked unphonemisable on tone notation alone.
                if (self.output in ("ipa", STANDARD_IPA) and self.fallback and ch in SPACING_TONE
                        and ch not in self.graphemes):
                    i += 1
                    continue
                if unicodedata.combining(ch):
                    # stray combining mark with no base — attach or drop silently
                    i += 1
                    continue
                sub = fallback_ipa(ch) if (self.fallback and self.output in ("ipa", STANDARD_IPA)) else None
                out_unit = sub if sub is not None else self._handle_unknown(ch)
                if self.output == STANDARD_IPA and out_unit:
                    out_unit = standardize_ipa(out_unit)
                units.append(out_unit)
                i += 1
                continue
            base_ipa, length = match
            chunk = text[i:i + length]
            i += length
            # collect trailing combining marks (tone / nasal / length)
            raw = ""
            while i < n and unicodedata.combining(text[i]):
                raw += text[i]
                i += 1
            if self.output in ("ipa", STANDARD_IPA):
                # A mark the language does not define is currently dropped. That is right
                # for decoration, but dot-below is segmental: Yoruba, Igbo and Edoid write
                # /ɛ ɔ ʃ/ as ẹ ọ ṣ, and no chart lists them, so `ẹgbẹ` came out as the wrong
                # vowel entirely rather than as an error. Re-compose the base with its
                # undefined marks and see whether the whole letter has a known reading.
                stray = [m for m in raw if m not in self.diacritics]
                if stray and self.fallback:
                    sub = fallback_ipa(unicodedata.normalize("NFC", chunk + "".join(stray)))
                    if sub is not None:
                        base_ipa = sub
                        raw = "".join(m for m in raw if m in self.diacritics)
                suffix = "".join(self.diacritics.get(m, "") for m in raw)
                unit = base_ipa + suffix
                clean_unit = clean_ipa(unit) if self.clean else unit
                units.append(standardize_ipa(clean_unit) if self.output == STANDARD_IPA else clean_unit)
            elif self.output == "latin":
                # native-script unit -> Latin form (Latin input maps to itself)
                base = self.romanization.get(chunk, chunk)
                units.append(unicodedata.normalize("NFC", base + raw))
            else:  # grapheme: native writing units, but romanise non-Latin scripts
                # when a Latin mapping exists (Latin-script languages are unaffected).
                base = self.romanization.get(chunk, chunk)
                unit = unicodedata.normalize("NFC", base + raw)
                units.append(clean_ipa(unit) if self.strip_diacritics else unit)
        return units

    def _longest_base_match(self, text: str, i: int, n: int):
        """Longest matching grapheme key at position i.

        Keys may themselves contain combining marks (``ẽ``, ``ɛ̃``, ``e̱``). Those encode a
        *segmental* change that the base-letter + diacritic-suffix model cannot express —
        e.g. gur writes ``ẽ`` -> ``ɛ̃``, a different vowel quality under nasalization, and
        acz writes ``ä`` -> ``ə``. Because keys are stored NFD, such a key only matches if
        combining marks are allowed inside the chunk; skipping them made every one of those
        entries dead data. Longest-match then naturally prefers the composed key over the
        bare base letter, and any marks it consumes are not re-applied as suprasegmentals.

        A chunk may not *start* with a combining mark: that would attach a mark to the
        wrong base, and a stray leading mark is handled by the caller instead.
        """
        upper = min(self._max_len, n - i)
        for length in range(upper, 0, -1):
            chunk = text[i:i + length]
            if unicodedata.combining(chunk[0]):
                continue
            if chunk in self._keys:
                # IPA falls back to the written form for alphabet-only letters
                return self.graphemes.get(chunk, chunk), length
        return None

    def _handle_unknown(self, ch: str) -> str:
        if self.unknown == "drop":
            return ""
        if self.unknown == "mark":
            return "�"
        return ch


def g2p(text: str, lang: str, *, output: str = "grapheme",
        unknown: str = "passthrough", clean: bool = True,
        strip_diacritics: bool = False,
        codeswitch: bool | dict[str, str] = False, **kwargs) -> str:
    """One-shot convenience wrapper: ``g2p("akwaaba", "aka")``.

    Constructor options (output/unknown/clean/strip_diacritics/codeswitch) are accepted here;
    remaining keyword arguments (sep, lower) are passed to ``convert``.

    English routes to espeak — see AfricaPipeline for why the eng.json rule table must not be
    used for it. Imported here rather than at module scope to keep this module free of the
    optional phonemizer dependency for every other language, none of which need it.
    """
    from .english import ENGLISH_CODES, EnglishG2P

    if lang in ENGLISH_CODES:
        return EnglishG2P(
            lang, output="ipa" if output == "grapheme" else output).convert(text, **kwargs)
    return G2P(lang, output=output, unknown=unknown, clean=clean,
               strip_diacritics=strip_diacritics, codeswitch=codeswitch).convert(
                   text, codeswitch=codeswitch, **kwargs)
