import re
import unicodedata

from .models import Place

ABBREVIATIONS = {
    "st": "saint",
    "ste": "sainte",
    "ft": "fort",
    "mt": "mount",
    "n": "north",
    "s": "south",
    "e": "east",
    "w": "west",
}


def normalize(name):
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    words = re.sub(r"[^a-z0-9 ]", "", plain.lower().replace("-", " ")).split()
    return "".join(ABBREVIATIONS.get(word, word) for word in words)


def find(name, state):
    return Place.objects.filter(key=normalize(name), state=state.upper()).first()
