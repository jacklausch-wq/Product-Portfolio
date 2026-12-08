"""Target languages: translation codes, output naming, subtitle font, and flag-colour UI themes."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Language:
    key: str                 # output file suffix + settings key, e.g. "uk", "es-419"
    name: str                # English name shown in the UI
    native: str              # endonym, used as the subtitle-track title
    country: str             # the nation whose flag themes the UI
    nllb: str                # NLLB-200 target language code
    iso639_2: str            # MP4 subtitle-track language tag (ISO 639-2/B)
    opus_repo: str | None    # dedicated English→X OPUS-MT model, if a good one exists
    opus_gb: float           # its download size
    stripes: tuple[tuple[str, float], ...]  # (colour, relative width) for the flag ribbon
    primary: str             # main button colour (a flag colour)
    accent: str              # progress bar / radios / links (a flag colour, lifted for a dark UI)
    tint: str | None = None  # colour blended into the backgrounds (default: accent)
    font: str = "Helvetica Neue"  # font used when rendering subtitles into the picture
    cjk: bool = False        # text has no spaces between words (affects line breaking)

    @property
    def flag_file(self) -> str:
        """SVG file name in assets/flags (official proportions, from Wikimedia Commons)."""
        return self.country.lower().replace(" ", "_") + ".svg"

    @property
    def label(self) -> str:
        return f"{self.name}  ·  {self.native}" if self.native != self.name else self.name


LANGUAGES: list[Language] = [
    Language("uk", "Ukrainian", "Українська", "Ukraine", "ukr_Cyrl", "ukr",
             "Helsinki-NLP/opus-mt-en-uk", 0.3,
             (("#0057B7", 1), ("#FFD700", 1)), primary="#FFD700", accent="#4F9CF9", tint="#0057B7"),
    Language("lv", "Latvian", "Latviešu", "Latvia", "lvs_Latn", "lav",
             "Helsinki-NLP/opus-mt-tc-big-en-lv", 0.5,
             (("#9E3039", 2), ("#FFFFFF", 1), ("#9E3039", 2)), primary="#9E3039", accent="#D65C66"),
    Language("et", "Estonian", "Eesti", "Estonia", "est_Latn", "est",
             "Helsinki-NLP/opus-mt-en-et", 0.3,
             (("#0072CE", 1), ("#000000", 1), ("#FFFFFF", 1)), primary="#0072CE", accent="#4DA6F0"),
    Language("lt", "Lithuanian", "Lietuvių", "Lithuania", "lit_Latn", "lit",
             "Helsinki-NLP/opus-mt-tc-big-en-lt", 0.5,
             (("#FDB913", 1), ("#006A44", 1), ("#C1272D", 1)), primary="#FDB913", accent="#21A872", tint="#006A44"),
    # The only English→Japanese OPUS-MT model is trained on Bible text, so Japanese is NLLB-only.
    Language("ja", "Japanese", "日本語", "Japan", "jpn_Jpan", "jpn",
             None, 0.0,
             (("#FFFFFF", 2), ("#BC002D", 1), ("#FFFFFF", 2)), primary="#BC002D", accent="#E8475F",
             font="Hiragino Sans", cjk=True),
    Language("de", "German", "Deutsch", "Germany", "deu_Latn", "ger",
             "Helsinki-NLP/opus-mt-en-de", 0.3,
             (("#000000", 1), ("#DD0000", 1), ("#FFCE00", 1)), primary="#FFCE00", accent="#FF4040", tint="#DD0000"),
    # NLLB and OPUS-MT have a single Spanish; the two entries differ in flag, label and file suffix.
    Language("es-419", "Spanish (Latin America)", "Español (Latinoamérica)", "Mexico",
             "spa_Latn", "spa", "Helsinki-NLP/opus-mt-en-es", 0.3,
             (("#006847", 1), ("#FFFFFF", 1), ("#CE1126", 1)), primary="#006847", accent="#E5394C", tint="#006847"),
    Language("es-ES", "Spanish (Spain)", "Español (España)", "Spain", "spa_Latn", "spa",
             "Helsinki-NLP/opus-mt-en-es", 0.3,
             (("#AA151B", 1), ("#F1BF00", 2), ("#AA151B", 1)), primary="#F1BF00", accent="#DD3A40", tint="#AA151B"),
    Language("fr", "French", "Français", "France", "fra_Latn", "fre",
             "Helsinki-NLP/opus-mt-en-fr", 0.3,
             (("#0055A4", 1), ("#FFFFFF", 1), ("#EF4135", 1)), primary="#0055A4", accent="#EF4135", tint="#0055A4"),
    Language("it", "Italian", "Italiano", "Italy", "ita_Latn", "ita",
             "Helsinki-NLP/opus-mt-en-it", 0.3,
             (("#009246", 1), ("#FFFFFF", 1), ("#CE2B37", 1)), primary="#009246", accent="#E5464F", tint="#009246"),
    Language("tl", "Tagalog", "Tagalog", "Philippines", "tgl_Latn", "tgl",
             "Helsinki-NLP/opus-mt-en-tl", 0.3,
             (("#0038A8", 3), ("#FFFFFF", 1), ("#FCD116", 1), ("#CE1126", 3)),
             primary="#0038A8", accent="#FCD116", tint="#0038A8"),
]

BY_KEY: dict[str, Language] = {lang.key: lang for lang in LANGUAGES}
DEFAULT = LANGUAGES[0]


def get(key: str | None) -> Language:
    return BY_KEY.get(key or "", DEFAULT)
