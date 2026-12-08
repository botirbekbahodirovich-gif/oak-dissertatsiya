"""Recognise OAK form headings that can leak into a person's name field."""
import re

# Match the entire heading or an explicit separator before a field value.
# A surname such as Фишер or the initials in Ф. И. Шарипов are both names.
_ROLE = (
    r"илмий\s+(?:ра[ҳх]бар|масла[ҳх]атчи)|ilmiy\s+(?:ra[hx]bar|maslahatchi)"
    r"|талабгор|talabgor|расмий\s+оппонент|rasmiy\s+opponent"
)
_POSSESSIVE = r"(?:лар|lar)?(?:ининг|нинг|ining|ning)"
_INITIALS = r"(?:ф[.\s]*и[.\s]*[шо]|f[.\s]*i[.\s]*(?:sh|o))\.?"
_QUALIFICATION = r"илмий даражаси ва (?:илмий )?унвони|ilmiy darajasi va (?:ilmiy )?unvoni"
_HEADING = re.compile(
    rf"(?:{_ROLE})?(?:{_POSSESSIVE})?\s*{_INITIALS}(?:\s*,\s*(?:{_QUALIFICATION}))?"
    r"(?:[.:;,\s–—-]*$|[ \t]*[:\r\n–—]|[ \t]+-[ \t]+)",
    re.IGNORECASE,
)


def person_field_value(value):
    """Remove a recognised leading heading, keeping the source spelling of the value."""
    text = (value or "").strip()
    match = _HEADING.match(text)
    return text[match.end():].strip() if match else text


def is_person_field_label(value):
    """True only for a nonempty field consisting entirely of a form heading."""
    return _HEADING.fullmatch((value or "").strip()) is not None
