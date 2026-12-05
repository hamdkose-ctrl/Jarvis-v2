"""Turkish character folding and edit distance for matching known targets."""

_FOLD = str.maketrans("çğıöşüâîû", "cgiosuaiu")


def fold(s: str) -> str:
    """Türkçe karakter katlaması (ç→c, ı→i…); dönüş uzunluğu girdiyle aynıdır."""
    return s.translate(_FOLD)


def one_edit(a: str, b: str) -> bool:
    """Katlanmış iki biçim arasında tek harf düzenlemesi veya komşu harf değişimi arar."""
    if a == b or abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        diff = [i for i in range(len(a)) if a[i] != b[i]]
        if len(diff) == 1:
            return True
        return len(diff) == 2 and diff[1] == diff[0] + 1 and a[diff[0]] == b[diff[1]] and a[diff[1]] == b[diff[0]]
    if len(a) > len(b):
        a, b = b, a
    i = 0
    while i < len(a) and a[i] == b[i]:
        i += 1
    return a[i:] == b[i + 1:]
