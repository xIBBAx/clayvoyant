"""Hindi in Roman letters (hi-Latn): the spelling itself, and a film that shows it while the voices stay Hindi."""

import json
import re
from importlib import resources
from unicodedata import normalize

import pytest

from sastudio.cli import main
from sastudio.project import errors, load_project, validate
from sastudio.text import romanize as R
from sastudio.voices.engine import build_plan


@pytest.mark.parametrize("word, roman", [
    ("करना", "karna"), ("समझना", "samajhna"), ("जानवर", "jaanvar"), ("लगभग", "lagbhag"),      # the unspoken vowel
    ("सत्य", "satya"), ("मित्र", "mitra"), ("दोस्त", "dost"), ("शब्द", "shabd"),                # after a cluster
    ("रखिए", "rakhiye"), ("गए", "gaye"), ("गई", "gayi"), ("बताओ", "batao"), ("जाएगा", "jayega"),  # vowels that meet
    ("में", "mein"), ("हैं", "hain"), ("नहीं", "nahin"), ("हूँ", "hoon"), ("यहाँ", "yahan"),        # nasal endings
    ("अंदर", "andar"), ("संभव", "sambhav"),                                                    # n before most, m before lips
    ("ज़रूर", "zaroor"), ("फ़र्क़", "farq"), ("बड़ा", "bada"), ("पढ़ना", "padhna"),                 # dotted letters
    ("अच्छा", "achha"), ("बच्चा", "bachcha"), ("गिरफ़्तार", "giraftaar"), ("आप", "aap"), ("का", "ka"),
])
def test_everyday_spelling(word, roman):
    assert R._spell(word) == roman


def test_dotted_letters_are_the_same_typed_either_way():
    assert R._spell("ज़रूर") == R._spell("ज़रूर") == "zaroor"       # ज + dot, and the single character


@pytest.mark.parametrize(("typed", "expected"), [
    ("\u0958र्ज़", "Karz"), ("\u0959ुद", "Khud"), ("\u095aलत", "Galat"), ("\u095b्यादा", "Zyada"),
    ("ब\u095cा", "Bada"), ("प\u095dना", "Padhna"), ("\u095eोन", "Phone"), ("ला\u095fक", "Laayak"),
])
def test_nukta_forms_find_the_same_spelling(typed, expected):
    assert R.hindi(typed) == R.hindi(normalize("NFC", typed)) == R.hindi(normalize("NFD", typed)) == expected


def test_hindi_shaping_joiners_are_ignored_and_emoji_joiners_survive():
    assert R.hindi("व्हाट्\u200dसऐप से फ़ो\u200cन करें 👩\u200d💻") == "WhatsApp se phone karein 👩\u200d💻"
    assert R.hindi("क्\u200dषमा…\n\tफ़ोन") == "Kshama…\n\tPhone"
    assert R.hindi("\u200dफ़ोन\u200c") == "Phone"


@pytest.mark.parametrize(("word", "spelling"), [
    ("ओटीपी", "OTP"), ("यूपीआई", "UPI"), ("केवाईसी", "KYC"), ("पिन", "PIN"), ("सीवीवी", "CVV"),
    ("एटीएम", "ATM"), ("पैन", "PAN"), ("सिम", "SIM"), ("एसएमएस", "SMS"), ("यूआरएल", "URL"),
    ("एपीके", "APK"), ("पीडीएफ़", "PDF"), ("क्यूआर", "QR"), ("एफ़आईआर", "FIR"), ("आरबीआई", "RBI"),
    ("सीबीआई", "CBI"), ("टीआरएआई", "TRAI"), ("ईडी", "ED"), ("आईवीआर", "IVR"), ("आईएफ़एससी", "IFSC"),
    ("एनईएफ़टी", "NEFT"), ("आईएमपीएस", "IMPS"), ("आरटीजीएस", "RTGS"), ("ईएमआई", "EMI"),
    ("जीएसटी", "GST"), ("यूआईडीएआई", "UIDAI"), ("व्हाट्सऐप", "WhatsApp"), ("यूट्यूब", "YouTube"),
    ("फ़ोनपे", "PhonePe"), ("पेटीएम", "Paytm"), ("आईफ़ोन", "iPhone"), ("डिजिलॉकर", "DigiLocker"),
    ("ट्रूकॉलर", "Truecaller"),
])
def test_acronyms_and_brands_keep_their_case(word, spelling):
    assert R.hindi(f"“{word}”। {spelling} भी लिखिए।") == f"“{spelling}”. {spelling} bhi likhiye."
    assert R.hindi(f"अब {word} लिखिए।") == f"Ab {spelling} likhiye."


@pytest.mark.parametrize(("source", "expected"), [
    ("[फ़ोन], (बैंक): “ऐप”; 'लिंक'!", "[Phone], (bank): “app”; 'link'!"),
    ('"फ़ोन"। ‘बैंक’॥ ऐप... लिंक… स्क्रीन?', '"Phone". ‘Bank’. App... Link… Screen?'),
    ("“रुको!”\t[फ़ोन] रखिए…\u00a0फ़ोन कीजिए॥\r\n(बैंक)", "“Ruko!”\t[Phone] rakhiye…\u00a0Phone kijiye.\r\n(Bank)"),
    ("वाई-फ़ाई/यूपीआई—ओटीपी–पिन। ई-केवाईसी के लिए बैंक-अकाउंट, संचार साथी।",
     "Wi-Fi/UPI—OTP–PIN. e-KYC ke liye bank-account, Sanchar Saathi."),
    ("फ़ोन/ऐप और बैंक‑अकाउंट। यूपीआई/ओटीपी।", "Phone/app aur bank‑account. UPI/OTP."),
])
def test_punctuation_preserves_lookups_and_sentence_case(source, expected):
    assert R.hindi(source) == expected


def test_longest_listed_phrase_wins_at_a_word_boundary(monkeypatch):
    listed = {"फ़ोन": "phone", "फ़ोन नंबर": "phone number", "फ़ोन नंबर बदलें": "change number"}
    monkeypatch.setattr(R, "_listed", lambda: listed)
    monkeypatch.setattr(R, "_word_pattern", R._word_pattern.__wrapped__)
    assert R.hindi("फ़ोन नंबर बदलें। फ़ोन नंबर लिखिए। फ़ोनवाला।") == (
        "Change number. Phone number likhiye. Fonvaala."
    )


def test_exact_word_lookups_do_not_replace_substrings():
    assert R.hindi("पिनाक के पास फ़ोनिक्स की किताब है।") == "Pinaak ke paas foniks ki kitaab hai."


@pytest.mark.parametrize("text", ["", "  \t\n\r\u00a0", "  OTP / iPhone: [PIN]... \t\n", "Cafe\u0301 👩\u200d💻 ₹£€"])
def test_non_hindi_text_and_spacing_are_left_as_written(text):
    assert R.hindi(text) == text


def test_mixed_script_keeps_spacing_currencies_punctuation_and_emoji():
    text = "  UPI/OTP\t₹१,२३४.५०  फ़ोन करें। \n👩\u200d💻 Cafe\u0301…\tऐप देखें!"
    assert R.hindi(text) == "  UPI/OTP\t₹1,234.50  phone karein. \n👩\u200d💻 Cafe\u0301…\tApp dekhein!"
    assert R.hindi("०१२३४५६७८९") == "0123456789"


def test_borrowed_words_come_back_as_english_and_the_rest_is_left_alone():
    assert R.hindi("वीडियो कॉल पर कोई गिरफ़्तारी नहीं।") == "Video call par koi giraftaari nahin."
    assert R.hindi("{gopal}, 1930 पर कॉल करें। फिर cybercrime.gov.in खोलें!") == \
        "{gopal}, 1930 par call karein. Phir cybercrime.gov.in kholein!"
    assert R.hindi("१२ बजे") == "12 baje"
    assert R.hindi("Already in English.") == "Already in English."
    assert R.romanize("नमस्ते", "hi-IN") == "नमस्ते" and R.romanize("नमस्ते", "hi-Latn") == "Namaste"


def test_the_spelling_list_is_canonical_and_sorted():
    def unique_object(pairs):
        obj = dict(pairs)
        assert len(obj) == len(pairs), pairs
        return obj

    source = resources.files("sastudio").joinpath("data", "romanize_hi.json").read_bytes().decode("utf-8")
    data = json.loads(source, object_pairs_hook=unique_object)
    assert source == normalize("NFC", source) == json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    seen = set()
    matches_fallback = set()
    for group in data["words"].values():
        assert list(group) == sorted(group, key=lambda word: (group[word].casefold(), word))
        for word, roman in group.items():
            assert word not in seen, word
            assert re.fullmatch(r"[ऀ-ॣॱ-ॿ]+(?:[ -][ऀ-ॣॱ-ॿ]+)*", word), word
            assert roman and roman.isascii() and roman.strip() == roman, roman
            assert R.hindi(f"see {word}") == f"see {roman}", word
            seen.add(word)
            if roman == "".join(R._spell(part) for part in re.split(r"([ -])", word)):
                matches_fallback.add(word)
    # These original entries document familiar spellings. New entries must improve on the fallback.
    assert matches_fallback <= {"फ़ॉर्म", "गिफ़्ट", "लिंक", "पोर्टल", "बेटा", "बेटी", "रुपए"}


@pytest.mark.parametrize(("text", "expected"), [
    ("आईफ़ोन पर व्हाट्सऐप खोलिए। किसी को भी अपना ओटीपी, यूपीआई पिन या सीवीवी मत बताइए।",
     "iPhone par WhatsApp kholiye. Kisi ko bhi apna OTP, UPI PIN ya CVV mat bataiye."),
    ("मां, आपके खाते में ₹१,५०० का कैशबैक आया है? पहले उसे बैंक के ऐप पर वेरिफाई कीजिए।",
     "Maa, aapke khaate mein ₹1,500 ka cashback aaya hai? Pehle use bank ke app par verify kijiye."),
])
def test_everyday_scam_awareness_subtitles(text, expected):
    assert R.hindi(text) == expected


@pytest.fixture()
def film(tmp_path):
    root = tmp_path / "film"
    assert main(["init", str(root), "--template", "india"]) == 0
    return root


def test_a_roman_film_shows_roman_and_speaks_hindi(film):
    p = load_project(film)
    assert "hi-Latn" in p.languages and errors(validate(p)) == []
    line = p.scenes[0].lines[2]
    shown = p.display(line.template_for("hi-Latn", p.language, p.fallback), "hi-Latn")
    assert shown.isascii() and shown.startswith("Papa?")
    # the voice reads the Devanagari line, and it is the very recording the hi-IN film uses
    roman, hindi = build_plan(p, ["hi-Latn"]), build_plan(p, ["hi-IN"])
    assert [it.key for it in roman.items] == [it.key for it in hindi.items]
    assert not roman.items[0].req.text.isascii()
    assert len(build_plan(p, ["hi-IN", "hi-Latn"]).items) == len(hindi.items)      # generated once, not twice
    # names, titles and labels follow
    assert p.title_for("hi-Latn").isascii()
    assert p.display(p.scenes[0].field_for("takeaway", "hi-Latn", p.language), "hi-Latn").isascii()


@pytest.mark.parametrize(("scene", "line_id", "expected"), [
    ("the_call", "nt_08", "Do ghante se yahan baitha paseene mein bheeg raha hoon. Tumhari maa ko bhi nahin bataya."),
    ("pin_is_for_paying", "pp_08", "Aapke paas aane wale paise ke liye kabhi PIN nahin lagta. Ye yaad rakhiye, ye chaal khatam."),
    ("six_numbers", "sn_02", "Aunty, rukiye. Wo chhe number kise chahiye?"),
    ("the_light_bill", "lb_02", "Message mein app? Uncle, wahi app to poori chaal hai. Usse wo aapke phone mein ghus jaate hain."),
    ("the_first_number", "fn_07", "Maine abhi tak install nahin kiya. Shukr hai."),
])
def test_subtitles_from_the_india_template(film, scene, line_id, expected):
    project = load_project(film)
    line = next(line for line in project.scene(scene).lines if line.id == line_id)
    assert project.display(line.template_for("hi-Latn", project.language, project.fallback), "hi-Latn") == expected


def test_a_line_can_carry_its_own_roman_text(film):
    scene = film / "scenes" / "01_the_call.yaml"
    text = scene.read_text("utf-8")
    assert "पापा? किसको" in text
    scene.write_text(text.replace('translations: { hi-IN: "पापा? किसको', 'translations: { hi-Latn: "Papa! Ruko.", hi-IN: "पापा? किसको', 1), "utf-8")
    p = load_project(film)
    line = next(ln for ln in p.scenes[0].lines if "hi-Latn" in ln.translations)
    assert p.display(line.template_for("hi-Latn", p.language, p.fallback), "hi-Latn") == "Papa! Ruko."


def test_roman_letters_are_only_claimed_for_languages_that_have_them(film):
    yml = film / "studio.yaml"
    text = yml.read_text("utf-8")
    yml.write_text(text.replace("hi-Latn]", "hi-Latn, ta-Latn]", 1), "utf-8")
    assert any("ta-Latn" in i.message for i in errors(validate(load_project(film))))
    yml.write_text(text.replace("language: en-IN", "language: hi-Latn", 1), "utf-8")
    assert any("cannot be the language the lines are written in" in i.message for i in errors(validate(load_project(film))))
