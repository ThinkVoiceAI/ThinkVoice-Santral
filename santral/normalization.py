"""Text normalization and error-rate scoring for Turkish ASR evaluation.

A reference and a system output often write the same spoken words differently: "%35" or "yüzde otuz beş",
"0532" or "sıfır beş yüz otuz iki", "B O Z" or "be o ze", an e-mail address with symbols or read aloud.
normalize() brings both sides to one canonical token sequence so that only real recognition errors are
counted: a wrong word, a wrong digit, or a missing or extra suffix still differs after normalization.

How it works
    1. Surface stage: the raw string is scanned for written forms (addresses, clock times, codes, symbols,
       units, ordinals, hesitations, spelled letters, digit groups) and each one is rewritten to the way it is
       spoken. Every rule is a small scanner over the string plus a function that produces the spoken form.
    2. Token stage: the spoken text is split into tokens; number words and digits are read with a small Turkish
       cardinal grammar and written as single digits, so numbers are compared digit by digit and the grouping
       the speaker used does not matter ("kırk sekiz yirmi bir" equals "4821"). Digits after a scale word go on
       with the same number, as number words do ("14 bin 800" equals "on dört bin sekiz yüz").
    3. Pair stage (normalize_pair): differences that are whitespace only, such as a compound written as one
       word or two, or a name spelled letter by letter against the same name written out, are resolved by
       looking at the other side. An ASCII capital I at the start of a word is resolved the same way: it is
       read as İ ("Iki" = "İki") when that reading is on the other side and the dotless one is not, so words
       that do start with I ("Işık", "Isparta") stay as they are. This is the only step that is not applied
       to each side on its own.

Public API
    normalize(text)                       -> canonical string for one side
    normalize_pair(reference, hypothesis) -> both sides, with the pair stage applied
    align(ref_tokens, hyp_tokens)         -> (substitutions, deletions, insertions)
    corpus_wer(references, hypotheses)    -> corpus-level WER, CER and error counts

Run `python santral/normalization.py` to check the built-in examples.
"""
import itertools
import re
import unicodedata

__all__ = ["normalize", "normalize_pair", "corpus_wer", "align"]


# =========================================================================================================
# Language data
# =========================================================================================================
_UNIT_NAMES = ("sıfır", "bir", "iki", "üç", "dört", "beş", "altı", "yedi", "sekiz", "dokuz")
_DECADE_NAMES = ("on", "yirmi", "otuz", "kırk", "elli", "altmış", "yetmiş", "seksen", "doksan")
_HUNDRED = "yüz"
_MAGNITUDES = {"bin": 1_000, "milyon": 1_000_000, "milyar": 1_000_000_000}
_MAGNITUDE_SIZES = frozenset(_MAGNITUDES.values())

# word -> (kind, value); kinds: "zero", "unit", "decade", "hundred", "magnitude"
_CARDINALS = {"sıfır": ("zero", 0), _HUNDRED: ("hundred", 100)}
_CARDINALS.update({name: ("unit", value) for value, name in enumerate(_UNIT_NAMES) if value})
_CARDINALS.update({name: ("decade", 10 * (i + 1)) for i, name in enumerate(_DECADE_NAMES)})
_CARDINALS.update({name: ("magnitude", value) for name, value in _MAGNITUDES.items()})

# Cardinals that are everyday words as well ("bir" a/an, "on" front, "altı" its underside, "yedi" ate,
# "yüz" face, "bin" get on). Standing alone they are kept as words, and a lone digit with the same value is
# written as the word, so "7 gün" and "yedi gün" meet in the middle.
_EVERYDAY_CARDINALS = {"1": "bir", "6": "altı", "7": "yedi", "10": "on", "100": "yüz", "1000": "bin"}
_EVERYDAY_WORDS = frozenset(_EVERYDAY_CARDINALS.values())

_ORDINAL_OF = dict(zip(
    _UNIT_NAMES[1:] + _DECADE_NAMES + (_HUNDRED, "bin", "milyon", "milyar"),
    ("birinci", "ikinci", "üçüncü", "dördüncü", "beşinci", "altıncı", "yedinci", "sekizinci", "dokuzuncu",
     "onuncu", "yirminci", "otuzuncu", "kırkıncı", "ellinci", "altmışıncı", "yetmişinci", "sekseninci",
     "doksanıncı", "yüzüncü", "bininci", "milyonuncu", "milyarıncı")))

# Names of the consonants; vowels are named by themselves.
_CONSONANT_NAMES = {c: c + "e" for c in "bcçdfghjklmnprsştvyz"}
_CONSONANT_NAMES["ğ"] = "yumuşak ge"
_LETTER_OF_NAME = {name: letter for letter, name in _CONSONANT_NAMES.items() if " " not in name}
_FOREIGN_LETTER_NAMES = {"dabılyu": "w", "dabılyü": "w", "dabilyu": "w", "iks": "x", "kü": "q"}
_ALL_CONSONANTS = frozenset("bcçdfgğhjklmnprsştvyzBCÇDFGĞHJKLMNPRSŞTVYZ")
_RUN_CONSONANTS = _ALL_CONSONANTS - frozenset("yY")          # "y" alone is a letter, inside a run it is not
_CAPITALS = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZÇĞİÖŞÜ")
_VOWELS = frozenset("aeıioöuü")
_BACK_VOWELS = frozenset("aıou")

_MEASURES = (("km²", "kilometrekare"), ("m²", "metrekare"), ("km", "kilometre"), ("cm", "santimetre"),
             ("mm", "milimetre"), ("kg", "kilogram"), ("mg", "miligram"), ("m", "metre"))
_SHORT_FORMS = {"km": "kilometre", "cm": "santimetre", "kg": "kilogram", "mg": "miligram", "dr": "doktor"}

_MAIL_HOSTS = frozenset(("gmail", "hotmail", "outlook", "yahoo", "protonmail", "icloud", "yandex", "com"))
_ASCII_FOLD = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")
_CIRCUMFLEX_FOLD = str.maketrans("âîûÂÎÛ", "aiuAİU")

# Words that never merge with a neighbour in the pair stage ("da yanmıyor" is not "dayanmıyor").
_PARTICLES = frozenset(("da", "de", "ki", "mi", "mı", "mu", "mü", "ya", "ve"))
_PARTICLE_FORM = re.compile(r"(?:d[ae]|ki|m[iıuü](?:y?[dmsz]\w*)?)\Z")

# A lone "e" is a hesitation unless the words around it show that a letter is being spelled.
_LETTER_CUE_BEFORE = frozenset(("harf", "harfi", "harfim", "harfin", "harfini", "harfimi", "harfiniz", "değil"))
_LETTER_CUE_AFTER = frozenset(("değil", "olacak", "ile", "diyorsunuz", "dediniz", "yazdınız", "söylediniz",
                               "yerine", "harfi", "olarak", "var", "yok", "yazın", "yazınız"))
_GENITIVE_END = re.compile(r"['’]n?[ıiuü]n\Z")

_HESITATION = re.compile(r"[eE]{2,}|[aA]{2,}|[mM]{2,}|ı|[Iı]{2,}|[hH](?:[Iı]+|[mM]+)|(?:[hH][Iı]){2,}|[Iı][mM]+")
_HESITATION_TOKEN = re.compile(r"e+h|ö+h*|h[ıi]+m+|ı+h|e{2,}")
_PROGRESSIVE = re.compile(r"(\w*[ıiuü])yo(m|z|sun|sunuz|du|dum|dun|duk|dunuz|lar|muş|ken)?")
_PROGRESSIVE_END = {None: "", "m": "um", "z": "uz"}

_APOSTROPHES = "'’"
_ANY_APOSTROPHE = "'’`´ʼ"


# =========================================================================================================
# Character and word helpers
# =========================================================================================================
def _tr_lower(text):
    """Lower case with Turkish dotted and dotless i."""
    return text.replace("I", "ı").replace("İ", "i").lower()


def _is_word_char(ch):
    return ch == "_" or ch.isalnum()


def _is_digit(ch):
    return ch.isdecimal()


def _is_letter(ch):
    return ch.isalnum() and not ch.isdecimal()


def _char(text, index):
    """Character at index, or '' outside the string."""
    return text[index] if 0 <= index < len(text) else ""


def _glued(ch):
    """True if ch would make the neighbouring characters part of a longer word (word character or apostrophe)."""
    return ch != "" and (_is_word_char(ch) or ch in _APOSTROPHES)


def _run_end(text, start, test):
    end = start
    while end < len(text) and test(text[end]):
        end += 1
    return end


def _run_start(text, end, test):
    start = end
    while start > 0 and test(text[start - 1]):
        start -= 1
    return start


_CHUNK = re.compile(r"[\w'’]+")


def _chunk_before(text, index):
    found = _CHUNK.findall(text[:index])
    return found[-1] if found else None


def _chunk_after(text, index):
    found = _CHUNK.search(text, index)
    return found.group() if found else None


def _splice(text, edits):
    """Apply non-overlapping (start, end, replacement) edits given in increasing order."""
    out, cursor = [], 0
    for start, end, replacement in edits:
        out.append(text[cursor:start])
        out.append(replacement)
        cursor = end
    out.append(text[cursor:])
    return "".join(out)


def _is_number_token(token):
    return token in _CARDINALS or token.isdigit()


def _with_ile(word):
    """Attach the postposition "ile" as a suffix: Steam -> Steamla, iki -> ikiyle (vowel harmony)."""
    last_vowel = next((c for c in reversed(word) if c in _VOWELS), "e")
    buffer = "y" if word[-1] in _VOWELS else ""
    return word + buffer + ("la" if last_vowel in _BACK_VOWELS else "le")


_CARDINAL_WITH_ILE = {_with_ile(name): name for name in _CARDINALS}
_CARDINALS_LONGEST_FIRST = sorted(_CARDINALS, key=len, reverse=True)


# =========================================================================================================
# Cardinal numbers
# =========================================================================================================
def _below_thousand_words(n):
    words = []
    hundreds, rest = divmod(n, 100)
    if hundreds:
        words += ([_UNIT_NAMES[hundreds]] if hundreds > 1 else []) + [_HUNDRED]
    decades, units = divmod(rest, 10)
    if decades:
        words.append(_DECADE_NAMES[decades - 1])
    if units:
        words.append(_UNIT_NAMES[units])
    return words


def _read_aloud(digits):
    """Digit string to words. Long strings and strings with a leading zero are read digit by digit."""
    if len(digits) > 9 or (len(digits) > 1 and digits[0] == "0"):
        return " ".join(_UNIT_NAMES[int(d)] for d in digits)
    value = int(digits)
    if value == 0:
        return _UNIT_NAMES[0]
    words = []
    for name, size in sorted(_MAGNITUDES.items(), key=lambda item: -item[1]):
        count, value = divmod(value, size)
        if count:
            words += ([] if (size == 1000 and count == 1) else _below_thousand_words(count)) + [name]
    return " ".join(words + _below_thousand_words(value))


class _CardinalReader:
    """Reads a run of number tokens (number words and digit strings) and returns the numbers in it.

    A number keeps growing while Turkish number grammar allows it ("iki yüz" + "on" + "beş"); a token that
    cannot continue the current number starts a new one ("on" + "on" is two numbers). Digits after a scale
    word continue the number ("14" + "bin" + "800"); other digit strings always start a new one.
    """

    def __init__(self):
        self.numbers = []
        self._closed_part = 0      # value of the magnitudes already completed (thousands, millions ...)
        self._open_part = 0        # value below the current magnitude
        self._last = None          # size of the last element read: 1, 10, 100 or a magnitude; None = no number

    def _finish(self):
        if self._last is not None:
            self.numbers.append(str(self._closed_part + self._open_part))
        self._closed_part, self._open_part, self._last = 0, 0, None

    def _start(self, value, size):
        self._finish()
        self._open_part, self._last = value, size

    def feed(self, token):
        if token.isdigit():
            if self._last in _MAGNITUDE_SIZES and token.isdecimal() and token[0] != "0" and len(token) <= 3:
                self._open_part, self._last = int(token), 1   # "14 bin 800" goes on like "on dört bin sekiz yüz"
                return
            self._finish()
            if token[0] == "0" or len(token) > 3 or not token.isdecimal():
                self.numbers.append(token)                # codes and long numbers are kept as written
            else:
                self._open_part, self._last = int(token), 1
            return
        kind, value = _CARDINALS[token]
        last = self._last
        if kind == "zero":
            self._finish()
            self.numbers.append("0")
        elif kind == "unit":
            if last is not None and last > 1:
                self._open_part += value
                self._last = 1
            else:
                self._start(value, 1)
        elif kind == "decade":
            if last is not None and last > 10:
                self._open_part += value
                self._last = 10
            else:
                self._start(value, 10)
        elif kind == "hundred":
            if last == 1 and self._open_part < 10:
                self._open_part *= 100
                self._last = 100
            elif last is not None and last > 100:
                self._open_part += 100
                self._last = 100
            else:
                self._start(100, 100)
        else:
            if last is not None and last < value:
                count = self._open_part or 1
                if value == 1000:
                    self._closed_part += count * 1000
                else:
                    self._closed_part = (self._closed_part + count) * value
                self._open_part, self._last = 0, value
            else:
                self._finish()
                self._closed_part, self._last = value, value

    def result(self):
        self._finish()
        return self.numbers


def _read_numbers(tokens):
    reader = _CardinalReader()
    for token in tokens:
        reader.feed(token)
    return reader.result()


def _single_digits(digits):
    """'4821' -> ['4', '8', '2', '1']; a run of two or more zeros stays one token ('1000' -> ['1', '000'])."""
    out = []
    for digit, group in itertools.groupby(digits):
        if not digit.isdecimal():
            continue
        count = len(list(group))
        out += [digit * count] if (digit == "0" and count > 1) else [digit] * count
    return out


# =========================================================================================================
# Surface stage: written forms -> spoken forms
# =========================================================================================================
_ADDRESS = re.compile(r"[\w.+\-]+@[\w\-]+(?:\.[\w\-]+)+")
_ADDRESS_SIGNS = {"@": " at ", "_": " alt tire ", "-": " tire ", ".": " nokta "}


def _speak_addresses(text):
    """tuncay_bozdag84@gmail.com -> tuncay alt tire bozdag84 at gmail nokta com"""
    def spoken(match):
        return " " + "".join(_ADDRESS_SIGNS.get(ch, ch) for ch in match.group()) + " "
    return _ADDRESS.sub(spoken, text)


def _speak_clock_times(text):
    """10.40 -> on kırk, 10:00 -> on. Hours 0-23 and minutes 00-59, not inside a longer number."""
    edits = []
    for i, ch in enumerate(text):
        if ch not in ".:":
            continue
        hour_start = _run_start(text, i, _is_digit)
        hour, minute = text[hour_start:i], text[i + 1:i + 3]
        if not hour or len(hour) > 2 or (len(hour) == 2 and int(hour) > 23):
            continue
        if _char(text, hour_start - 1) in tuple(".,:"):
            continue
        if len(minute) != 2 or not (minute[0].isdecimal() and minute[1].isdecimal()) or minute[0] > "5":
            continue
        after, after2 = _char(text, i + 3), _char(text, i + 4)
        if _is_digit(after) if after else False:
            continue
        if after and after in ".,:" and after2 and _is_digit(after2):
            continue
        words = _read_aloud(str(int(hour)))
        if minute != "00":
            words += " " + _read_aloud(minute)
        edits.append((hour_start, i + 3, " " + words))
    return _splice(text, edits)


def _detach_ile_suffix(text):
    """Steam'le -> Steam ile (the token stage attaches it again in one consistent way)."""
    edits = []
    for i, ch in enumerate(text):
        if ch not in _APOSTROPHES or not _is_word_char(_char(text, i - 1) or " "):
            continue
        j = i + 2 if _char(text, i + 1) == "y" else i + 1
        if _char(text, j) == "l" and _char(text, j + 1) in ("a", "e") and not _is_word_char(_char(text, j + 2) or " "):
            edits.append((i, j + 2, " ile"))
    return _splice(text, edits)


def _space_out_capitals(text):
    """A short all-capital token is an abbreviation read letter by letter: RFE -> R F E."""
    edits, i = [], 0
    while i < len(text):
        if text[i] not in _CAPITALS:
            i += 1
            continue
        end = _run_end(text, i, lambda c: c in _CAPITALS)
        if 2 <= end - i <= 5 and not _glued(_char(text, i - 1)) and not _glued(_char(text, end)):
            edits.append((i, end, " ".join(text[i:end])))
        i = end
    return _splice(text, edits)


def _word_for_lone_everyday_digit(text):
    """A lone 1, 6, 7, 10, 100 or 1000 is written as its word unless it stands next to another number."""
    edits, i = [], 0
    while i < len(text):
        if not _is_digit(text[i]):
            i += 1
            continue
        end = _run_end(text, i, _is_digit)
        digits, before, after = text[i:end], _char(text, i - 1), _char(text, end)
        candidate = (digits in _EVERYDAY_CARDINALS
                     and not (before and (_is_word_char(before) or before in ".,:/" + _APOSTROPHES))
                     and not _glued(after)
                     and not (after and after in ".,:/" and _is_digit(_char(text, end + 1) or " ")))
        if candidate:
            neighbours = (_chunk_before(text, i), _chunk_after(text, end))
            if not any(n and (n.isdigit() or _tr_lower(n) in _CARDINALS) for n in neighbours):
                edits.append((i, end, _EVERYDAY_CARDINALS[digits]))
        i = end
    return _splice(text, edits)


def _speak_measures(text):
    """5 km -> 5 kilometre. Only directly after a digit, and only when the unit is not the start of a word."""
    edits, i = [], 0
    while i < len(text):
        if i == 0 or not _is_digit(text[i - 1]):
            i += 1
            continue
        start = i + 1 if text[i].isspace() else i
        hit = None
        for symbol, name in _MEASURES:
            if text.startswith(symbol, start):
                following = _char(text, start + len(symbol))
                if not (following and _is_letter(following)):
                    hit = (i, start + len(symbol), " " + name)
                    break
        if hit:
            edits.append(hit)
            i = hit[1]
        else:
            i += 1
    return _splice(text, edits)


def _speak_ordinals(text):
    """3. kat -> üçüncü kat (a number, a full stop, and a word that continues in lower case)."""
    edits, i = [], 0
    while i < len(text):
        if not _is_digit(text[i]):
            i += 1
            continue
        end = _run_end(text, i, _is_digit)
        gap_end = _run_end(text, end + 1, str.isspace) if _char(text, end) == "." else end
        continues = gap_end > end + 1 and _char(text, gap_end) and _char(text, gap_end) in "abcdefghijklmnopqrstuvwxyzçğıöşü"
        if continues and _char(text, i - 1) not in tuple(".,"):
            words = _read_aloud(text[i:end]).split()
            words[-1] = _ORDINAL_OF.get(words[-1], words[-1])
            edits.append((i, gap_end, " ".join(words) + " "))
        i = end
    return _splice(text, edits)


def _standalone_chunks(text):
    """(start, end) of every maximal run of word characters and apostrophes."""
    return [m.span() for m in _CHUNK.finditer(text)]


def _drop_hesitations(text):
    """Remove eee, ıı, hmm, ım ... and a lone "e" that is not a spelled letter."""
    text = _splice(text, [(a, b, " ") for a, b in _standalone_chunks(text) if _HESITATION.fullmatch(text[a:b])])
    edits = []
    for a, b in _standalone_chunks(text):
        if text[a:b] not in ("e", "E"):
            continue
        before, after = _chunk_before(text, a), _chunk_after(text, b)
        spelled = ((before and _tr_lower(before) in _LETTER_CUE_BEFORE)
                   or (after and _tr_lower(after) in _LETTER_CUE_AFTER)
                   or (after and _GENITIVE_END.search(_tr_lower(after)))
                   or _is_spelled_letter(before) or _is_spelled_letter(after))
        if not spelled:
            edits.append((a, b, " "))
    return _splice(text, edits)


def _is_spelled_letter(chunk):
    return chunk is not None and len(chunk) == 1 and chunk.isalpha() and chunk != "o"


def _speak_code(token):
    """B7TN25 -> be 7 te ne 25: letters of a code are read one by one, pronounceable parts stay words."""
    letters = [c for c in token if c.isalpha()]
    if not letters or not any(c.isdigit() for c in token):
        return None
    if token[0].isdigit() and not all(c.isupper() for c in letters):
        return None                                        # "5te", "3lü": a number with a suffix, not a code
    spoken = []
    for is_number, group in itertools.groupby(token, key=_is_digit):
        part = "".join(group)
        if is_number or part[0].isdigit():
            spoken.append(part)
        elif len(part) > 1 and not (len(part) <= 3 and part.isupper()) and _VOWELS & set(_tr_lower(part)):
            spoken.append(_tr_lower(part))
        else:
            spoken += [_CONSONANT_NAMES.get(c, c) for c in _tr_lower(part)]
    return " " + " ".join(spoken) + " "


def _speak_codes(text):
    edits, i = [], 0
    while i < len(text):
        if not text[i].isalnum():
            i += 1
            continue
        end = _run_end(text, i, str.isalnum)
        if not _glued(_char(text, i - 1)) and _char(text, end) != "_":
            spoken = _speak_code(text[i:end])
            if spoken is not None:
                edits.append((i, end, spoken))
        i = end
    return _splice(text, edits)


_NUMBER = r"\d+(?:[.,]\d+)?"
_PERCENT = re.compile(rf"%\s?({_NUMBER})|({_NUMBER})\s?%")


def _speak_signs(text):
    """Dots inside addresses, @, %, a plus sign before a number, and fractions."""
    edits = [(i, i + 1, " nokta ") for i, ch in enumerate(text)
             if ch == "." and i >= 2 and all(map(_is_letter, text[i - 2:i]))
             and len(text) - i > 2 and all(map(_is_letter, text[i + 1:i + 3]))]
    text = _splice(text, edits).replace("@", " at ")
    text = _PERCENT.sub(lambda m: f" yüzde {m.group(1) or m.group(2)} ", text)
    edits = []
    for i, ch in enumerate(text):
        if ch == "+" and _is_digit(_char(text, i + 2 if _char(text, i + 1).isspace() else i + 1) or " "):
            edits.append((i, i + 1, " artı "))
    text = _splice(text, edits)
    edits, i = [], 0
    while i < len(text):                                   # 9/12 -> 9 bölü 12
        if not _is_digit(text[i]):
            i += 1
            continue
        end = _run_end(text, i, _is_digit)
        slash = end + 1 if _char(text, end).isspace() else end
        second = slash + 2 if _char(text, slash + 1).isspace() else slash + 1
        second_end = _run_end(text, second, _is_digit)
        if (_char(text, slash) == "/" and second_end > second and _char(text, i - 1) != "/"
                and _char(text, second_end) != "/"):
            edits.append((i, second_end, f"{text[i:end]} bölü {text[second:second_end]}"))
            i = second_end
        else:
            i = end
    return _splice(text, edits)


def _speak_letters(text):
    """Consonants standing alone or in a short run are spelled letters: K L M / KLM -> ke le me."""
    def name_run(run):
        return _SHORT_FORMS.get(_tr_lower(run)) or " ".join(_CONSONANT_NAMES[c] for c in _tr_lower(run))

    for alphabet, sizes in ((_RUN_CONSONANTS, range(2, 6)), (_ALL_CONSONANTS, (1,))):
        edits, i = [], 0
        while i < len(text):
            if not _is_word_char(text[i]):
                i += 1
                continue
            end = _run_end(text, i, _is_word_char)
            run = text[i:end]
            if len(run) in sizes and alphabet.issuperset(run) and not _glued(_char(text, i - 1)):
                edits.append((i, end, name_run(run)))
            i = end
        text = _splice(text, edits)
    return _tr_lower(text)


_E_MAIL_WORD = re.compile(r"(?<!\w)e[- ]?(?=mail|posta)")


def _join_e_mail(text):
    return _E_MAIL_WORD.sub("e", text)


def _join_thousands(text):
    """8.000 -> 8000, 851.046 -> 851046 (groups of exactly three digits)."""
    edits, i = [], 0
    while i < len(text):
        if not _is_digit(text[i]):
            i += 1
            continue
        end = _run_end(text, i, _is_digit)
        best, cursor = None, end
        if end - i <= 3:
            while (_char(text, cursor) and _char(text, cursor) in ".,"
                   and len(text) >= cursor + 4 and all(map(_is_digit, text[cursor + 1:cursor + 4]))):
                cursor += 4
                if not _is_digit(_char(text, cursor) or " "):
                    best = cursor
        if best:
            edits.append((i, best, text[i:best].replace(".", "").replace(",", "")))
            i = _run_end(text, best, _is_digit)
        else:
            i = end
    return _splice(text, edits)


def _speak_decimals(text):
    """3,5 / 3.5 -> 3 virgül 5 (one digit after a point, one or two after a comma)."""
    edits, i = [], 0
    while i < len(text):
        if not _is_digit(text[i]):
            i += 1
            continue
        end = _run_end(text, i, _is_digit)
        mark = _char(text, end)
        frac_end = _run_end(text, end + 1, _is_digit) if mark and mark in ".," else end
        size = frac_end - end - 1
        ok = ((mark == "," and size in (1, 2)) or (mark == "." and size == 1)) if mark else False
        if (ok and _char(text, i - 1) not in tuple(".,")
                and not (_char(text, frac_end) and _char(text, frac_end) in ".,"
                         and _is_digit(_char(text, frac_end + 1) or " "))):
            edits.append((i, frac_end, f"{text[i:end]} virgül {text[end + 1:frac_end]}"))
            i = frac_end
        else:
            i = end
    return _splice(text, edits)


def _separate_digits(text):
    """Digit groups become separate tokens; a group with a suffix is read as a word (5'te -> beşte)."""
    edits, i = [], 0
    while i < len(text):
        if not _is_digit(text[i]):
            i += 1
            continue
        end = _run_end(text, i, _is_digit)
        following = _char(text, end)
        if following and following in _ANY_APOSTROPHE:
            following = _char(text, end + 1)
        has_suffix = bool(following) and _is_letter(following)
        edits.append((i, end, _read_aloud(text[i:end]) if has_suffix else f" {text[i:end]} "))
        i = end
    return _splice(text, edits)


def _strip_marks(text):
    """Drop apostrophes inside words; every other punctuation mark or symbol becomes a space."""
    kept = []
    for i, ch in enumerate(text):
        if ch in _ANY_APOSTROPHE and _is_word_char(_char(text, i - 1) or " ") and _is_word_char(_char(text, i + 1) or " "):
            continue
        kept.append(" " if unicodedata.category(ch)[0] in "PS" else ch)
    return "".join(kept)


_SURFACE_RULES = (
    _speak_addresses,
    _speak_clock_times,
    _detach_ile_suffix,
    _space_out_capitals,
    _word_for_lone_everyday_digit,
    lambda text: text.translate(_CIRCUMFLEX_FOLD),
    _speak_measures,
    _speak_ordinals,
    _drop_hesitations,
    _speak_codes,
    _speak_signs,
    _speak_letters,
    _join_e_mail,
    _join_thousands,
    _speak_decimals,
    _separate_digits,
    _strip_marks,
)


# =========================================================================================================
# Token stage
# =========================================================================================================
def _attach_ile(tokens):
    """X ile -> Xle, so that "Steam ile" and "Steam'le" are the same token."""
    out = []
    for token in tokens:
        if token == "ile" and out and not out[-1].isdigit():
            out[-1] = _with_ile(out[-1])
        else:
            out.append(token)
    return out


def _trailing_number_run(tokens):
    start = len(tokens)
    while start and _is_number_token(tokens[start - 1]):
        start -= 1
    return tokens[start:]


def _split_number_stems(tokens):
    """Separate a number from what is attached to it: "beşle" -> beş ile, "kırkta" -> kırk ta (after a number)."""
    out = []
    for token in tokens:
        previous_is_number = bool(out) and _is_number_token(out[-1])
        stem = _CARDINAL_WITH_ILE.get(token)
        if stem is not None and (stem not in _EVERYDAY_WORDS or previous_is_number):
            out += [stem, "ile"]
            continue
        if previous_is_number and not _is_number_token(token):
            head = next((c for c in _CARDINALS_LONGEST_FIRST if token.startswith(c) and len(token) > len(c)), None)
            if head is not None and token[len(head):].isalpha():
                run = _trailing_number_run(out)
                if len(_read_numbers(run + [head])) == len(_read_numbers(run)):   # head continues the number
                    out += [head, token[len(head):]]
                    continue
        out.append(token)
    return out


def _numbers_as_digits(tokens):
    """Number words and digit strings -> single digit tokens. A lone everyday cardinal stays a word."""
    out = []
    for is_number, group in itertools.groupby(_split_number_stems(tokens), key=_is_number_token):
        run = list(group)
        if not is_number or (len(run) == 1 and run[0] in _EVERYDAY_WORDS):
            out += run
        else:
            out += _single_digits("".join(_read_numbers(run)))
    return out


def _spoken_at_before_dot(tokens):
    """"et" two tokens before "nokta" is the @ of a dictated address."""
    return ["at" if (token == "et" and i + 2 < len(tokens) and tokens[i + 2] == "nokta") else token
            for i, token in enumerate(tokens)]


def _standard_word(token):
    if token in _FOREIGN_LETTER_NAMES:
        return _FOREIGN_LETTER_NAMES[token]
    if token == "bi":
        return "bir"
    match = _PROGRESSIVE.fullmatch(token)                   # gidiyo -> gidiyor, bilmiyom -> bilmiyorum
    if match:
        ending = match.group(2)
        return match.group(1) + "yor" + _PROGRESSIVE_END.get(ending, ending)
    return token


def _standard_words(tokens):
    out = []
    for token in tokens:
        if _HESITATION_TOKEN.fullmatch(token):
            continue
        token = _standard_word(token)
        if token == "ve" and out and out[-1] == "çift":      # "çift ve" is the letter W
            out[-1] = "w"
        else:
            out.append(token)
    return out


def _dictated_addresses(tokens):
    """In a dictated address "et" is @, and Turkish letters fold to ASCII ("bozdağ" = "bozdag")."""
    tokens = list(tokens)
    count = len(tokens)
    for i, token in enumerate(tokens):
        if token in ("at", "et") and i + 1 < count:
            if tokens[i + 1] in _MAIL_HOSTS or (i + 2 < count and tokens[i + 2] == "nokta"):
                tokens[i] = "at"
    anchors = [i for i, token in enumerate(tokens)
               if token in _MAIL_HOSTS or (token == "nokta" and i + 1 < count and tokens[i + 1] in _MAIL_HOSTS)]
    for anchor in anchors:
        for j in range(max(0, anchor - 8), min(count, anchor + 3)):
            tokens[j] = tokens[j].translate(_ASCII_FOLD)
    return tokens


_TOKEN_RULES = (_attach_ile, _numbers_as_digits, _spoken_at_before_dot, _standard_words, _dictated_addresses)


def normalize(text):
    """Canonical form of one side (reference or hypothesis): space-separated tokens."""
    text = unicodedata.normalize("NFC", "" if text is None else str(text))
    for rule in _SURFACE_RULES:
        text = rule(text)
    tokens = text.split()
    for rule in _TOKEN_RULES:
        tokens = rule(tokens)
    return " ".join(tokens)


# =========================================================================================================
# Pair stage
# =========================================================================================================
def _spelled_runs(tokens):
    """(start, end, letters) for every maximal run of spelled letters; other tokens come as runs of one."""
    i = 0
    while i < len(tokens):
        j, letters = i, []
        while j < len(tokens):
            token = tokens[j]
            if token == "yumuşak" and j + 1 < len(tokens) and tokens[j + 1] == "ge":
                letters.append("ğ")
                j += 2
            elif token in _VOWELS or token in ("w", "x", "q"):
                letters.append(token)
                j += 1
            elif token in _LETTER_OF_NAME:
                letters.append(_LETTER_OF_NAME[token])
                j += 1
            else:
                break
        j = max(j, i + 1)
        yield i, j, "".join(letters)
        i = j


def _spellings(tokens):
    found = set()
    for _, _, letters in _spelled_runs(tokens):
        if len(letters) >= 3:
            found.update((letters, letters.translate(_ASCII_FOLD)))
    return found


def _collapse_spellings(tokens, other_words, other_spellings):
    """"ze a fe e re" against "zafer": a spelled run of three or more letters becomes the word when the other
    side has that word written out, this side does not, and the other side did not spell it as well."""
    own_words, out = set(tokens), []
    for start, end, letters in _spelled_runs(tokens):
        word = None
        if len(letters) >= 3:
            for candidate in (letters, letters.translate(_ASCII_FOLD)):
                if candidate in other_words and candidate not in own_words and candidate not in other_spellings:
                    word = candidate
                    break
        out += [word] if word else tokens[start:end]
    return out


def _merge_compounds(tokens, other_words):
    """"think voice" against "thinkvoice": two neighbours merge when the other side has them as one word."""
    own_words, out, i = set(tokens), [], 0
    while i < len(tokens):
        if i + 1 < len(tokens):
            first, second = tokens[i], tokens[i + 1]
            merged = first + second
            if (merged in other_words and merged not in own_words and first not in _PARTICLES
                    and not _PARTICLE_FORM.match(second) and not first.isdigit()):
                out.append(merged)
                i += 2
                continue
        out.append(tokens[i])
        i += 1
    return out


# A word written with an ASCII capital I followed by lower case: "Iki", "Instagram'dan", but also "Işık", "Isparta".
_CAPITAL_I_WORD = re.compile(r"(?<![\w'’])I[a-zçğıöşüâîû]\w*(?:['’]\w+)?")


def _dot_capital_i(text, other_tokens):
    """"Iki" against "iki": an ASCII capital I at the start of a word is the dotted İ when the dotted reading is
    on the other side and the dotless one is not. Both readings exist in Turkish ("İki", "İnstagram" but "Işık",
    "Isparta"), so only a capital I is ambiguous; a lower-case "ıki" is a real error and stays one."""
    def resolve(match):
        word = match.group()
        dotless, dotted = normalize(word).split(), normalize("İ" + word[1:]).split()
        if (dotless and dotted and dotted != dotless
                and other_tokens.issuperset(dotted) and not other_tokens.issuperset(dotless)):
            return "İ" + word[1:]
        return word
    return _CAPITAL_I_WORD.sub(resolve, text)


def normalize_pair(reference, hypothesis, join=True):
    """Normalize both sides; with join=True also resolve whitespace-only differences and word-initial ASCII
    capital I against the other side."""
    reference, hypothesis = (unicodedata.normalize("NFC", "" if t is None else str(t)) for t in (reference, hypothesis))
    ref, hyp = normalize(reference).split(), normalize(hypothesis).split()
    if join:
        dotted_ref, dotted_hyp = _dot_capital_i(reference, set(hyp)), _dot_capital_i(hypothesis, set(ref))
        if dotted_ref != reference:
            ref = normalize(dotted_ref).split()
        if dotted_hyp != hypothesis:
            hyp = normalize(dotted_hyp).split()
        ref_spellings, hyp_spellings = _spellings(ref), _spellings(hyp)
        hyp, ref = (_collapse_spellings(hyp, set(ref), ref_spellings),
                    _collapse_spellings(ref, set(hyp), hyp_spellings))
        hyp = _merge_compounds(hyp, set(ref))
        ref = _merge_compounds(ref, set(hyp))
    return " ".join(ref), " ".join(hyp)


# =========================================================================================================
# Scoring
# =========================================================================================================
def align(ref, hyp):
    """Minimum edit distance between two sequences -> (substitutions, deletions, insertions).

    Among alignments with the same total, a match or substitution is preferred to a deletion, and a deletion
    to an insertion, when walking back from the end.
    """
    rows, cols = len(ref) + 1, len(hyp) + 1
    cost = [list(range(cols))] + [[r] + [0] * (cols - 1) for r in range(1, rows)]
    for r in range(1, rows):
        above, current, item = cost[r - 1], cost[r], ref[r - 1]
        for c in range(1, cols):
            current[c] = min(above[c - 1] + (item != hyp[c - 1]), above[c] + 1, current[c - 1] + 1)
    substitutions = deletions = insertions = 0
    r, c = len(ref), len(hyp)
    while r or c:
        if r and c and cost[r][c] == cost[r - 1][c - 1] + (ref[r - 1] != hyp[c - 1]):
            substitutions += ref[r - 1] != hyp[c - 1]
            r, c = r - 1, c - 1
        elif r and cost[r][c] == cost[r - 1][c] + 1:
            deletions += 1
            r -= 1
        else:
            insertions += 1
            c -= 1
    return substitutions, deletions, insertions


def corpus_wer(references, hypotheses, join=True):
    """Corpus-level WER and CER: total edits divided by total reference tokens (characters for CER).

    A segment whose reference is empty after normalization contributes all hypothesis tokens as insertions.
    """
    if not references or len(references) != len(hypotheses):
        raise ValueError("references and hypotheses must be non-empty and aligned")
    totals = dict(substitutions=0, deletions=0, insertions=0, reference_words=0)
    char_errors = reference_chars = 0
    for reference, hypothesis in zip(references, hypotheses):
        ref, hyp = normalize_pair(reference, hypothesis, join)
        if not ref:
            totals["insertions"] += len(hyp.split())
            char_errors += len(hyp)
            continue
        substitutions, deletions, insertions = align(ref.split(), hyp.split())
        totals["substitutions"] += substitutions
        totals["deletions"] += deletions
        totals["insertions"] += insertions
        totals["reference_words"] += len(ref.split())
        char_errors += sum(align(list(ref), list(hyp)))
        reference_chars += len(ref)
    errors = totals["substitutions"] + totals["deletions"] + totals["insertions"]
    return {"wer": errors / max(1, totals["reference_words"]), "cer": char_errors / max(1, reference_chars), **totals}


# =========================================================================================================
# Self-check: (reference, hypothesis, expected number of word errors)
# =========================================================================================================
EXAMPLES = [
    # written form against spoken form: no error
    ("Faturam yüzde yirmi beş artmış.", "Faturam %25 artmış", 0),
    ("Kurye saat on dört otuzda geldi.", "Kurye saat 14.30'da geldi", 0),
    ("Toplantı saat 09:00'da", "toplantı saat dokuzda", 0),
    ("İzmir'den arıyorum.", "izmirden arıyorum", 0),
    ("Telefonum sıfır beş yüz kırk iki üç yüz on sekiz yetmiş altı elli dokuz.", "Telefonum 0542 318 76 59", 0),
    ("Sipariş numarası altı bir dokuz dört sıfır yedi.", "Sipariş numarası 619407.", 0),
    ("Plaka otuz dört K L M dört yüz seksen iki.", "Plaka 34 KLM 482", 0),
    ("Nur nokta kaya doksan bir et hotmail nokta com.", "nur.kaya91@hotmail.com", 0),
    ("Selin alt tire yıldız et gmail nokta com", "selin_yildiz@gmail.com", 0),
    ("B U L U T.", "Be u le u te.", 0),
    ("soyadım D E M İ R", "soyadım demir", 0),
    ("sonunda dabılyu var", "sonunda W var", 0),
    ("Kartla ödedim", "Kart ile ödedim", 0),
    ("altı ay oldu", "6 ay oldu", 0),
    ("ııı şey hmm tamam", "Şey, tamam.", 0),
    ("paketim hâlâ gelmiyo", "paketim hala gelmiyor", 0),
    ("bi dakika bakıyorum", "bir dakika bakıyorum", 0),
    ("Hepsi burada sitesinden aldım", "hepsiburada sitesinden aldım", 0),
    ("Üç buçuk kilometre uzakta", "3 buçuk km uzakta", 0),
    ("İki yüz kırk bir", "Iki yüz kırk bir", 0),
    ("İnstagram'dan aldım", "Instagram'dan aldım", 0),
    ("ılık su", "Ilık su", 0),
    ("Isparta'dan geldim", "Isparta'dan geldim", 0),
    ("on dört bin sekiz yüz", "14 bin 800", 0),
    ("iki bin sekiz yüz kırk yedi", "2 bin 847", 0),
    ("on dört sekiz yüz", "14 800", 0),
    # recognition errors are still counted
    ("İki paket geldi.", "Üç paket geldi.", 1),
    ("Dün akşam aradım.", "Dün aradım.", 1),
    ("Kargo bugün geldi.", "Kargo bugün geç geldi.", 1),
    ("Dört bir yedi sıfır dokuz iki.", "417082", 1),
    ("faturayı ödedim", "fatura ödedim", 1),
    ("iki tane", "ıki tane", 1),                     # a lower-case dotless i is a real error
    ("o da yandı", "oda yandı", 2),
]

if __name__ == "__main__":
    failures = 0
    for reference, hypothesis, expected in EXAMPLES:
        result = corpus_wer([reference], [hypothesis])
        errors = result["substitutions"] + result["deletions"] + result["insertions"]
        failures += errors != expected
        print(f"{'ok  ' if errors == expected else 'FAIL'} {errors} | {reference[:46]:46} | {hypothesis[:34]:34}")
    print("all examples pass" if not failures else f"{failures} example(s) failed")
