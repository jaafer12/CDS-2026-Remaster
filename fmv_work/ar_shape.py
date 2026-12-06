"""Arabic shaping + simple bidi for an engine that only draws left-to-right glyphs.

shape_line(text) -> string of presentation-form characters in visual (left-to-right) order.
wrap(text, max_units, width_fn) -> list of logical lines.
"""
import unicodedata

# letter -> (unicode name stem, dual_joining)
LETTERS = {
    "ء": ("HAMZA", None), "آ": ("ALEF WITH MADDA ABOVE", False), "أ": ("ALEF WITH HAMZA ABOVE", False),
    "ؤ": ("WAW WITH HAMZA ABOVE", False), "إ": ("ALEF WITH HAMZA BELOW", False), "ئ": ("YEH WITH HAMZA ABOVE", True),
    "ا": ("ALEF", False), "ب": ("BEH", True), "ة": ("TEH MARBUTA", False), "ت": ("TEH", True), "ث": ("THEH", True),
    "ج": ("JEEM", True), "ح": ("HAH", True), "خ": ("KHAH", True), "د": ("DAL", False), "ذ": ("THAL", False),
    "ر": ("REH", False), "ز": ("ZAIN", False), "س": ("SEEN", True), "ش": ("SHEEN", True), "ص": ("SAD", True),
    "ض": ("DAD", True), "ط": ("TAH", True), "ظ": ("ZAH", True), "ع": ("AIN", True), "غ": ("GHAIN", True),
    "ف": ("FEH", True), "ق": ("QAF", True), "ك": ("KAF", True), "ل": ("LAM", True), "م": ("MEEM", True),
    "ن": ("NOON", True), "ه": ("HEH", True), "و": ("WAW", False), "ى": ("ALEF MAKSURA", False), "ي": ("YEH", True),
}
TATWEEL = "ـ"
LAM_ALEF = {"ا": "LAM WITH ALEF", "أ": "LAM WITH ALEF WITH HAMZA ABOVE", "إ": "LAM WITH ALEF WITH HAMZA BELOW",
            "آ": "LAM WITH ALEF WITH MADDA ABOVE"}
TASHKEEL = set(chr(c) for c in range(0x064B, 0x0653)) | {"ٰ"}
MIRROR = {"(": ")", ")": "(", "[": "]", "]": "[", "<": ">", ">": "<", "«": "»", "»": "«"}


def form(name, which):
    if which == "isolated":
        return unicodedata.lookup(f"ARABIC LETTER {name} ISOLATED FORM")
    return unicodedata.lookup(f"ARABIC LETTER {name} {which.upper()} FORM")


def ligature(name, final):
    return unicodedata.lookup(f"ARABIC LIGATURE {name} {'FINAL' if final else 'ISOLATED'} FORM")


def is_ar(c):
    return c in LETTERS or c == TATWEEL


def joins_next(c):
    """Can c connect to the following letter?"""
    return c == TATWEEL or (c in LETTERS and LETTERS[c][1] is True)


def joins_prev(c):
    return c == TATWEEL or (c in LETTERS and LETTERS[c][1] is not None)


def shape_word(s):
    """Logical-order Arabic letters -> logical-order presentation forms."""
    out, i = [], 0
    while i < len(s):
        c = s[i]
        prev = s[i - 1] if i > 0 else ""
        connect_prev = bool(prev) and joins_next(prev) and joins_prev(c)
        if c == "ل" and i + 1 < len(s) and s[i + 1] in LAM_ALEF:
            out.append(ligature(LAM_ALEF[s[i + 1]], connect_prev))
            i += 2
            continue
        if c == TATWEEL or c not in LETTERS:
            out.append(c)
            i += 1
            continue
        nxt = s[i + 1] if i + 1 < len(s) else ""
        connect_next = bool(nxt) and joins_next(c) and joins_prev(nxt)
        name, dual = LETTERS[c]
        if dual is None:
            out.append(form(name, "isolated"))
        elif connect_prev and connect_next:
            out.append(form(name, "medial"))
        elif connect_prev:
            out.append(form(name, "final"))
        elif connect_next:
            out.append(form(name, "initial"))
        else:
            out.append(form(name, "isolated"))
        i += 1
    return out


def clean(text):
    return "".join(c for c in text if c not in TASHKEEL).replace("آ", "ا")


def shape_line(text):
    """One logical line -> visual left-to-right string."""
    text = clean(text)
    # 1. shape Arabic letter runs (in logical order)
    chars, i = [], 0
    while i < len(text):
        if is_ar(text[i]):
            j = i
            while j < len(text) and is_ar(text[j]):
                j += 1
            chars += [(c, "R") for c in shape_word(text[i:j])]
            i = j
        else:
            c = text[i]
            if c.isdigit() or ("a" <= c.lower() <= "z") or c == "%":
                d = "L"
            else:
                d = "N"
            chars.append((c, d))
            i += 1
    # 2. a neutral directly between two L chars becomes L (keeps "23:00", "C-4" together); others are R
    n = len(chars)
    res = []
    for k, (c, d) in enumerate(chars):
        if d == "N":
            left = chars[k - 1][1] if k > 0 else "R"
            right = chars[k + 1][1] if k + 1 < n else "R"
            d = "L" if left == "L" and right == "L" and c != " " else "R"
        res.append((c, d))
    # 3. visual order: base direction RTL -> reverse everything, then re-reverse each L run
    vis = list(reversed(res))
    out, k = [], 0
    while k < len(vis):
        if vis[k][1] == "L":
            m = k
            while m < len(vis) and vis[m][1] == "L":
                m += 1
            out += [c for c, _ in reversed(vis[k:m])]
            k = m
        else:
            c = vis[k][0]
            out.append(MIRROR.get(c, c))
            k += 1
    return "".join(out)


def wrap(text, max_width, width_fn):
    """Greedy word wrap of a logical line; width_fn(shaped_visual_string) -> pixels."""
    lines = []
    for para in text.replace("\r\n", "\n").split("\n"):
        cur = ""
        for w in para.split(" "):
            cand = w if not cur else cur + " " + w
            if cur and width_fn(shape_line(cand)) > max_width:
                lines.append(cur)
                cur = w
            else:
                cur = cand
        lines.append(cur)
    return lines
