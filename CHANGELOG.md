# Changelog

## 0.5.0 — g2p-standard and reversible WorldBet universal (2026-12-30)

### Added

- `G2P(..., output="g2p-standard")` (`STANDARD_IPA`): regularised IPA that keeps the
  existing `ipa`/`grapheme` modes untouched. It canonicalises ASCII `g` → `ɡ`, colon
  length, tie bars/affricates, and NFC composition.
- Reversible WorldBet universal mode: `WORLDBET = "worldbet"` can be used as either a
  target or source in `GraphemeConverter`/`convert_lang`/`g2p-standard` pipelines.
  It encodes standardised IPA as a plain-ASCII WorldBet-style token stream with
  component modifiers joined by `_` and phoneme tokens joined by `|`; decoding returns
  standard IPA and then the target language's orthography.
- CLI `--g2p-standard` and `--to worldbet`.

### Removed

- `PROXY` mode, `to_proxy` / `from_proxy`, its CLI path, data files and tests.

## 0.4.3
## 0.4.3 — English G2P defaults to British espeak (`en-gb`)

### Changed

- `EnglishG2P()` and `g2p(..., "eng" | "en")` now default to espeak-ng's British
  English voice (`en-gb`), matching the `eng-gb` voice already used by the
  cross-language `convert_to_ipa` path. Pass `eng-us` explicitly for American English.
- Example: `EnglishG2P().convert("Titus")` is now `taɪtəs` (crisp `t`) rather than the
  American-flapped `taɪɾəs`.

## 0.4.2 — Romanise non-Latin scripts in the unaccented fallback

### Changed

- `fold_unaccented(text)` now romanises characters from non-Latin scripts using the
  built-in uroman-derived universal fallback table before folding to lowercase `a-z`.
  Scripted languages without an africa-g2p rule table (e.g. Ethiopic Oromo, Cyrillic,
  Arabic, N'Ko, Tifinagh) now produce a usable universal form instead of being dropped.

## 0.4.1 — Unaccented universal fallback for languages without G2P tables

### Added

- `fold_unaccented(text)`: ASCII-fold Latin text to lowercase `a-z` for languages that
  do not yet have an africa-g2p rule table. Accents are removed while base letters are kept
  (`ê -> e`, `ō -> o`, `ñ -> n`, `š -> s`); apostrophes, glottal-stop marks and punctuation
  are dropped.

## 0.4.0 — French code-switching, host-vocabulary protection, initialisms

### Added

- **French code-switch lexicon** (`codeswitch_fr.tsv.gz`, 177k entries): espeak-fr IPA for
  French words and phrases, built from AfriSpeech/africa-nouns `all_fr` (frequency-gated)
  union wordfreq French (zipf >= 3.0), plus unaccented aliases and number words. Entries
  shorter than 4 characters are dropped (they are the look-alike hijack risk: Twi `ase`,
  `bu` vs French *-ase*, *bu*).
- **Host-vocabulary protection** (`host_vocab.tsv.gz`, 91 languages): a word the host
  language itself uses (seen >= 2x in its AfriSpeech TTS transcripts) is always read with
  the host G2P, never with a lexicon entry — Twi `bu`/`ase`/`ne` stay Twi even though
  French has the same spellings.
- **Initialism spelling** (`spell_initialism`, `ALPHABET_IPA`): `USA` / `U.S.A` / `U.S.A.`
  -> ju-ɛs-ej, `U.K` / `U.K.` -> ju-kej, `FAQ`, `CEO`, `BBC`, ... as one continuous IPA
  chunk. Digit-prefixed time abbreviations (`6am`, `9 p.m.`, `2 AM`) spell their letters
  too: `6am` -> `6ejɛm`, `9 p.m.` -> `9piɛm`.
- `load_merged_lexicons(host_lang)`: English + French lexicons merged with host-region
  tie-breaking (`FRANCOPHONE_LANGS`).
- `convert_codeswitch(..., max_phrase=5)`: phrase matching raised from 3 to 5 words to
  match the shipped lexicon's phrase length.

### Changed

- `G2P.convert(codeswitch=True)` now loads both lexicons with host-vocabulary protection
  by default. `load_codeswitch_dict()` gains a `lang` parameter.

# Changelog

## 0.3.5 (2026-11-07)

Package metadata: the author is AfriSpeech (africa-g2p is an AfriSpeech project). No code changes.

## 0.3.4 (2026-11-07)

Same package as 0.3.3, which was tagged but never reached PyPI: the release workflow tested the
wheel without espeak-ng and the english extra. It now installs them, as CI does.

## 0.3.3 (2026-11-07, not published)

### Native C library, kept identical to Python by CI

`native/` is a C port of the universal and IPA conversion paths for on-device use (no
Python, no dictionary, no GPL dependencies; Unicode via vendored utf8proc). It does not
carry its own copy of the data: `native/tools/export_tables.py` exports every language's
finished tables from this package, and the new CI workflow builds the library, exports all
869 languages and checks on every pull request that C and Python output are byte-identical
(804,532 comparisons), plus an AddressSanitizer/UBSan pass. A change to the tables flows to
C by re-exporting; a change to the conversion logic fails CI until the C engine matches.

The repository had no test CI before; `.github/workflows/ci.yml` now also runs the Python
test suite on every pull request.

### Ghanaian grapheme units follow the corrected tables

The TTS-convention fix below corrected `graphemes` but left each table's `alphabet`, which
is what the default grapheme output segments by. Fante `no`, `so`, `tu` and Twi `ia`, `ao`
therefore stayed single units in grapheme mode (`Me no so tu` -> `m e no so tu`). The
alphabets of the five reviewed tables now list exactly their graphemes, and a test keeps
them in step. The README and showcase examples for these languages are regenerated.

### Ghanaian tables follow one TTS phoneme convention

The Twi, Fante, Ewe, Ga and Dagbani tables were auto-extracted from Omniglot charts and
each used its own notation: syllables and diphthongs as single units, aspiration in one
language but not the next, ligature and untied affricates, and symbols that are not IPA
at all. A multilingual TTS model trained on them sees the same sound as several symbols.
Some entries were also simply wrong for speech:

    fat  no -> nʷ   so -> sʷ   tu -> tʷ        the vowel was swallowed
    fat  ua -> ʷia  ue -> ʷei̭                  modifier before the letter
    ewe  ty -> ƫ    dy -> d̡    ŋw -> ŋw͡       not IPA / dangling tie bar
    ewe  si -> ʃi   tsi -> ʧi                  syllables as one unit
    dag  e -> eː    o -> oː                    every e and o long
    twi  k -> kʰ    i -> ɪ     dw -> dʒ        phonetic detail; wrong affricate

All five now follow `docs/IPA_CONVENTION.md`: one phoneme per entry, broad
transcription (no aspiration, written vowel values, no tone), tie bars on affricates
and labial-velars, `ɡ` not `g`, nasal vowels through the tilde, and the same symbol for
the same sound in every language (`ny` is `ɲ`, `kp` is `k͡p` everywhere). Vowel
sequences, doubled vowels and context-dependent spellings are read letter by letter.

The corrections were proposed by gemini-pro-latest against the convention and reviewed
entry by entry; they have not yet been checked by native speakers, so the files carry
the new confidence value `"tts-reviewed"`. `build_rules.py` and `omniglot_build_rules.py`
now protect `tts-reviewed` files from regeneration, as they already did `hand-verified`.

- `d͡ʑʷ` (Akan `dw`) was missing from the universal survey, so `dwuma` came out
  `dʑuma` with an IPA letter in it. It is now spelled `jw`, like its neighbours
  `t͡ɕ -> ch`, `t͡ɕʷ -> chw`, `d͡ʑ -> j`.
- `scripts/validate_tts_convention.py` checks any rule file against the convention, and
  `tests/test_tts_convention.py` asserts it for every `tts-reviewed` table, including
  that each phoneme has a plain a-z universal spelling.
- The aspiration-relaxation tests used Twi as their aspirated example; they now use
  Kisi, whose chart still transcribes aspiration.

## 0.3.2

### A mark no longer falls back on its own Unicode name

uroman returns a character's name when it has nothing phonetic to give, and
three Arabic marks took it:

    U+065C  ARABIC VOWEL SIGN DOT BELOW            -> "dot"
    U+0653  ARABIC MADDAH ABOVE                    -> "maddah"
    U+065B  ARABIC VOWEL SIGN INVERTED SMALL V     -> "v"

A Fulfulde sentence came out `asamanji dot ldotsdi`, so a TTS engine would read
"dot" aloud mid-sentence.

A mark is now rejected when its romanisation is a word from its own name --
exactly the wrong cases and none of the right ones, since fatha still gives
"a", damma "u" and kasra "i". The check is asserted over the whole table, so
regenerating cannot reintroduce the class.

It applies to marks only: for a letter, spelling a word from its own name is
usually correct, and applying it there would have rejected 729 good entries.

## 0.3.1

### Universal output is ASCII, not merely free of non-ASCII letters

An IPA unit the survey has no spelling for passes through whole, tie bar and
all, so `ntsaa` came out with a combining tie bar between every consonant. The
check meant to catch that asked `isalpha()`, and a tie bar is a mark rather
than a letter, so it went straight through -- as did punctuation, which is how
Ethiopic sentence marks and a hundred corpora's guillemets survived too.

Measured across 684 languages on real corpus text:

    non-ASCII characters in universal output   3076 -> 0
    languages affected                         100+ -> 0

- A tie bar, undertie, tone bar, modifier letter, invisible formatting
  character or private-use character is written as nothing.
- Typographic punctuation folds to its ASCII equivalent: guillemets to a
  quote, a non-breaking hyphen to `-`, an inverted question mark to `?`.
- A letter is still kept rather than dropped, so a gap in the tables shows up
  instead of silently deleting words.

Proxy escapes these instead of folding them, since it has to return exactly
what it was given; it had been passing non-ASCII punctuation through
unescaped, which broke its own a-z guarantee.

Reported from a downstream project, which found 123 clips across 11 languages
carrying the tie bar.

## 0.3.0

### `proxy`: write any orthography in plain a-z, and read it back exactly

`universal` spells a sound the way most languages spell it, which makes text
from different languages comparable and loses the difference between Twi `/o/`
and `/ɔ/`. The new `proxy` target keeps everything, by one rule that is the
same in every language: an a-z letter stands for itself, a literal `x` doubles
to `xx`, and anything else is written `x…x`.

```python
convert_lang("Onyankopɔn", "twi", PROXY)    # 'onyankopxoxn'
convert_lang("onyankopxoxn", PROXY, "twi")  # 'onyankopɔn'
```

Reading it back is a scan, so nothing can be misread: 565 of 565 languages
round-trip exactly, every character, measured on real corpus text. A character
with no table entry encodes from its codepoint, so even a letter no rule table
lists still comes back.

### Non-Latin scripts are romanised by uroman

Deriving a whole script letter by letter from our own tables produced a
romanisation nobody uses — Amharic `ክርስቶስ` came out `kirisitosi`. uroman is
context-free over these scripts, so its output is baked into a lookup table and
the library still installs with no dependencies.

```
0.2.4   ወንጌል ማቴዎስ ሦራ፣ ልጆች።  ->  wenugelu matewosi sora፣ lujochi።
0.3.0   ወንጌል ማቴዎስ ሦራ፣ ልጆች።  ->  wanegeele maateewose soraa, lejoche.
```

This also fixes Ethiopic punctuation passing through unconverted, and the
Arabic vowel points being dropped — `يَوْم` was `ywm`, now `yawm`. They are
vowels rather than tone marks, and uroman writes them as letters.

### `normalize_text` normalises last

It applied NFC first and then folded confusables and lowercased, either of
which can leave a string denormalised again, so two canonically identical
strings could compare unequal. This affects every caller.

## 0.2.4

### Collision avoidance no longer injects a schwa

When two different phonemes land on the same target vowel, the earlier one is
rewritten to a near neighbour so the pair stays distinguishable. The neighbour
for `a` was `ə`, which put a schwa into universal output where the source had
none:

```
0.2.3   Unimbɔti ... náań  ->  unimboti ... nəan
0.2.4   Unimbɔti ... náań  ->  unimboti ... nean
```

The universal target now uses a plain-letter neighbour table. Real-language
targets are unchanged: a language that writes `ə` should still get it.

## 0.2.3

### Tone-marked vowels reach the universal orthography

Source orthographies write tone on the vowel, and the marked form is absent from
the survey, so it fell through to passthrough — and once normalisation stripped
the accent, a bare `ɔ` or `ɛ` was left in universal output. Those are exactly the
characters universal exists to remove:

```
0.2.2   lɔ́lɔndai ... ɣɛ́i  ->  lɔlondai ... ghɛi
0.2.3   lɔ́lɔndai ... ɣɛ́i  ->  lolondai ... ghei
```

An unmapped phoneme now retries on its base letters, with combining marks, tone
bars (`˥ ˦ ˧`) and secondary-articulation modifiers (`ˤ ˠ`) removed — none of
which the universal orthography writes. A unit that is nothing but a modifier
writes as nothing.

Yoruba shows the size of it: `Ní ìbẹ̀rẹ̀, nígbà` was `ngi˥ i˩bɛ˩rɛ˩, ngi˥gbä˩` and
is now `ngi ibere, ngigba`.

Across 215 languages this cut stray non-letter characters in universal output
from 18 distinct to 4, the rest being genuine per-language chart gaps (Ethiopic
and Vai syllables with no rule).

## 0.2.2

### The glottal stop is written as nothing, not as `q`

0.2.1 banned apostrophes from the universal orthography, and the glottal stop `ʔ`
— attested in 114 languages, spelled with an apostrophe in 80 of its ~110 votes —
fell through to the next Latin vote, `q`, on 4 votes. But `q` already spells the
postalveolar click, so a glottal stop was written as a letter that reads as a
click or a uvular stop:

```
0.2.1   dunman'n  ->  dunmanqn
0.2.2   dunman'n  ->  dunmann
```

No a-z letter is realised as a glottal stop by a speech model, so it is left
unwritten. `ʔ`, `∅` and `ː` now map to the empty string rather than being absent
from the table: an absent phoneme falls through as unknown and the raw IPA symbol
lands in the text (`dunmanʔn`), which is worse than either.

## 0.2.1

### The universal orthography is plain letters again (#12)

238 of the 2,063 universal grapheme entries wrote a character that is not a plain
letter, and 214 of those were apostrophes marking ejectives and glottals. Speech
synthesisers read an apostrophe as a pause, so Xhosa came out wrong:

```
0.2.0   ukuba nikwazi ukucalula  ->  uk'uba nik'wazi uk'ucalula
0.2.1   ukuba nikwazi ukucalula  ->  ukuba nikwazi ukucalula
```

Also fixed at the source: non-Latin winners now use an attested Latin vote where
one existed (`n-g` -> `ng`, Vai `ꕨ ꔜ ꕁ ꖍ ꖲ` -> `nyja nyje nyji nyjo nyju`); the
`VV` placeholder and the Arabic alef that won the null phoneme `∅` are dropped;
and the 13 clicks with no attested Latin spelling were approximated in plain
letters (`ʘ` -> `p`, `ʘʰ` -> `ph`), the way Zulu and Xhosa orthographies write
clicks as `c`, `q`, `x`.

Ejectives and clicks now share a spelling with their plain consonant. That is the
cost of a plain-letter orthography; `output="ipa"` still carries every contrast.

Each revised entry keeps its previous value in `grapheme_original`, and
`africa_g2p.convert.universal_non_alphabetic()` reports anything that is not
plain letters (empty today, and warned about if a future table regresses).

### `__version__` is no longer stale

It read `0.1.0` through the 0.1.1 and 0.2.0 releases, so anything recording it —
a dataset card, a provenance log — wrote down the wrong version. It is now read
from the installed package metadata.

## 0.2.0

Output changes. Anyone pinning 0.1.1 will get different phonemes from the same input, so
this is a minor bump rather than a patch — every item below was producing plausible-looking
output that was wrong, which is why they survived this long.

### Punctuation is kept (#11)

`phonemes()` emitted word tokens only, so every mark was dropped:

```
0.1.1   ṣé o wà?  ->  ʃ e˥ o w ä˩
0.2.0   ṣé o wà?  ->  ʃ e˥ o w ä˩ ?
```

Forced alignment needs the marks to place pauses, TTS needs them for phrasing, and an ASR
model trained on stripped targets can never learn to emit them. Pass `punctuation=False`
for the old behaviour. Only Unicode punctuation is emitted — not digits, whitespace, or a
combining mark with no base. The apostrophe is unaffected: in these orthographies it is a
glottal stop, and the tokenizer already treats it as a letter.

### One spelling per affricate (#10)

126 of the 400 rule tables wrote `tʃ` where the rest wrote `t͡ʃ`, and a few carried the
ligature `ʧ`. Same sound, three symbols — measured over 141 languages, `t͡ʃ` and `tʃ`
appeared as separate units 134,581 and 70,142 times, splitting one phoneme's probability
mass across two model output classes. Values are normalised at load, so `tʃ`, `ʧ` and
`t͡ʃ` all yield `t͡ʃ`. Grapheme output is untouched.

### Kabuverdianu read letter names (#10)

Its Omniglot extraction captured the chart's alphabet-recitation column, so every consonant
carried its Portuguese *name*: `kaza` came out as `ˈkapɐ a ze a` rather than `kaza`.
Replaced with ALUPEC values. A sweep of all 400 tables found no other case — the eleven
others mapping single characters to CV syllables are genuine syllabaries.

### Clicks, tone bars and borrowed IPA letters (#8, #9)

- Orthographies borrow IPA letters to write those sounds, but charts list them only where
  they are phonemic for that language: 251 of 400 tables had no entry for `ɛ`, 214 none for
  `ŋ`. They now read as themselves.
- Khoekhoe, Nama and Damara write clicks with the IPA click letters. No Latin chart carries
  them, so every click language looked unphonemisable.
- Dot-below is segmental in Yoruba, Igbo and Edoid. Under NFD the base matched alone and
  the mark was discarded as decoration, so `ẹgbẹ` produced the wrong vowel twice over
  rather than an error.
- Kru orthographies mark tone with a raised bar beside the syllable. Being spacing
  characters they never attach to a base, so each counted as an unknown grapheme — tone
  notation alone put Attié at 0.86 coverage.

## 0.1.1

English G2P via espeak-ng, and fallback readings for letters a chart omits.
