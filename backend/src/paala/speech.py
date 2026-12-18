"""Hindi message text -> SSML that Amazon Polly (Kajal, hi-IN) reads clearly.

The written message keeps symbols that read well on a screen ("-1°C", "1800-180-1551",
emoji). Spoken as is they come out garbled, so the voice gets a spoken version:
degrees in words, the helpline digit by digit, a slightly slower pace and short pauses.
"""

import re
from xml.sax.saxutils import escape

RATE = "90%"  # a little slower than default: farmers often hear it on a phone speaker

_EMOJI = re.compile("[\U0001F000-\U0001FAFF☀-➿️‍]")
_NEG_DEG = re.compile(r"[-−](\d+)\s*°\s*C")
_DEG = re.compile(r"(\d+)\s*°\s*C")
_HELPLINE = re.compile(r"1800-180-1551")


def spoken_hi(text: str) -> str:
    """The same message, written the way it should be said."""
    t = _EMOJI.sub("", text)
    t = _NEG_DEG.sub(lambda m: f"शून्य से {m.group(1)} डिग्री नीचे", t)
    t = _DEG.sub(lambda m: f"{m.group(1)} डिग्री", t)
    t = _HELPLINE.sub("1 8 0 0, 1 8 0, 1 5 5 1", t)
    t = t.replace("Paala", "पाला")
    return re.sub(r"\s+", " ", t).strip()


def ssml_hi(text: str) -> str:
    body = escape(spoken_hi(text))
    body = body.replace("। ", '। <break time="300ms"/>').replace("! ", '! <break time="300ms"/>')
    return f'<speak><prosody rate="{RATE}">{body}</prosody></speak>'
