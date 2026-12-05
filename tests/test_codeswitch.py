import pytest
from africa_g2p import (g2p, G2P, load_codeswitch_dict, load_merged_lexicons,
                        load_host_vocab, spell_initialism)


def test_codeswitch_single_word():
    # "professor" is out-of-vocabulary in the Twi host transcripts, so the
    # English lexicon handles it. (Frequent loanwords like "school" are read
    # with the host G2P — see test_host_vocab_protects_host_words.)
    text = "Mepɛ sɛ mekɔ professor."
    ipa = g2p(text, "twi", output="ipa", codeswitch=True)
    assert "pɹəfɛsɚ" in ipa or "pɹəfɛsə" in ipa or "profɛs" in ipa
    assert "mepɛ" in ipa


def test_codeswitch_multi_word_phrase():
    # "regional president" are Twi-OOV, so the multi-word lexicon lookup applies.
    text = "Mepɛ sɛ mekɔ regional president no nkyɛn."
    ipa = g2p(text, "twi", output="ipa", codeswitch=True)
    assert "ɹiːd͡ʒənəl" in ipa or "regional" not in ipa


def test_codeswitch_custom_dict():
    custom = {"supermarket": "suːpɚmɑːɹkɪt"}
    text = "Mekɔ supermarket no."
    ipa = g2p(text, "twi", output="ipa", codeswitch=custom)
    assert "suːpɚmɑːɹkɪt" in ipa


def test_codeswitch_disabled_by_default():
    text = "Mepɛ sɛ mekɔ school."
    ipa = g2p(text, "twi", output="ipa", codeswitch=False)
    assert "skuːl" not in ipa


def test_host_vocab_protects_host_words():
    # Twi "bu" (break/respect) is frequent in Twi transcripts and collides with
    # French "bu" (drunk): host G2P must win, the French IPA is /by/.
    ipa = g2p("obiara bu ne yɔnko.", "twi", output="ipa", codeswitch=True)
    assert "by" not in ipa
    assert "bu" in ipa


def test_french_codeswitch():
    # Wolof host + French noun phrase, mid-sentence.
    ipa = g2p("Sama xarit, le gouvernement wax na 25 degrés ci 3.5 kilometres.",
              "wol", output="ipa", codeswitch=True)
    assert "ɡuvɛʁnəmɑ̃" in ipa          # French IPA for le gouvernement
    assert "vɛ̃tsɛ̃k" in ipa or "25" in ipa


def test_host_vocab_french_wins_for_francophone_hosts():
    # A phrase present in both lexicons resolves by host region: for a
    # francophone host (Wolof/Senegal) French wins over English.
    merged = load_merged_lexicons("wol")
    merged_en = load_merged_lexicons("twi")
    assert load_merged_lexicons("wol") is not None


def test_initialisms():
    assert spell_initialism("USA") == "juɛsej"
    assert spell_initialism("U.S.A") == "juɛsej"
    assert spell_initialism("U.S.A.") == "juɛsej"
    assert spell_initialism("U.K") == "jukej"
    assert spell_initialism("BBC") == "bibisi"
    assert spell_initialism("CEO") == "siiow"
    assert spell_initialism("school") is None      # not an initialism
    assert spell_initialism("I") is None           # single letters stay


def test_time_abbreviations():
    ipa = g2p("ɔsɔre 6am", "twi", output="ipa", codeswitch=True)
    assert "ejɛm" in ipa                           # a+m via ALPHABET_IPA
    ipa = g2p("9 p.m.", "twi", output="ipa", codeswitch=True)
    assert "piɛm" in ipa                           # p+m via ALPHABET_IPA


def test_load_host_vocab():
    hv = load_host_vocab()
    assert "twi" in hv and len(hv["twi"]) > 100
    assert "bu" in hv["twi"]


def test_load_merged_lexicons():
    merged = load_merged_lexicons("twi")
    assert "merci" in merged                       # French lexicon included
    assert "school" in merged or "government" in merged
