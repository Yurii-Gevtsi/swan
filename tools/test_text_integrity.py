"""Text broken by an encoding error is caught by every gate; sound text passes."""

import importlib.util
import sys
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
from text_integrity import find_damage, text_damage  # noqa: E402

_spec = importlib.util.spec_from_file_location("import_weekly_input", TOOLS / "import-weekly-input.py")
wk = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(wk)

SOUND = [
    "Ураження нафтопереробного заводу «ТАНЕКО» в Нижньокамську",
    "ТОВ «СПЛАВ» — РІК ЗАСНУВАННЯ",
    "Сіверськ, Рівне, С-400, Р-73",
    "Мережа «Газпромнефть»; дизпаливо без обмежень — 30–50 л",
    "Чи це було влучання?? Невідомо.",
    "https://finance.mail.ru/article/x?utm=1&b=2",
    "Gazprom Neft network; 60 L at staffed stations",
]
UKRAINIAN = "Завод імені Я. М. Свердлова, Дзержинськ — пожежа"


class TextDamageTest(unittest.TestCase):
    def test_sound_text_passes(self):
        for text in SOUND:
            self.assertIsNone(text_damage(text), text)

    def test_utf8_read_as_cp1251_is_mojibake(self):
        broken = UKRAINIAN.encode("utf-8").decode("cp1251", errors="replace")
        self.assertIn("mojibake", text_damage(broken))

    def test_utf8_read_as_latin1_is_mojibake(self):
        broken = UKRAINIAN.encode("utf-8").decode("latin-1")
        self.assertIn("mojibake", text_damage(broken))

    def test_undecodable_bytes_are_mojibake(self):
        self.assertIn("mojibake", text_damage("Завод �� Свердлова"))

    def test_letters_lost_to_a_code_page_without_cyrillic(self):
        # What Windows PowerShell 5.1 does to Cyrillic in a command line.
        lost = UKRAINIAN.encode("ascii", errors="replace").decode("ascii")
        self.assertIn("???", text_damage(lost))
        self.assertIn("???", text_damage("Перебої ??????????????? у Бєлгороді"))

    def test_non_text_values_are_ignored(self):
        for value in (None, 3, 4.5, True):
            self.assertIsNone(text_damage(value))

    def test_find_damage_walks_nested_json(self):
        tree = {"regions": [{"iso": "RU-LEN", "statusUk": "????????? ?????????",
                             "history": [{"coverageUk": "Р—Р°РІРѕРґ"}]}]}
        paths = [path for path, _, _ in find_damage(tree)]
        self.assertEqual(paths, ["$.regions[0].statusUk", "$.regions[0].history[0].coverageUk"])


class WeeklyImportRejectsBrokenTextTest(unittest.TestCase):
    def entry(self, **changes):
        entry = {"objectNameUk": "Ураження НПЗ «ТАНЕКО»", "objectNameEn": "Strike on the TANECO refinery",
                 "summaryUk": "Генштаб підтвердив ураження.", "source": {"name": "Новина «Мілітарного»"}}
        entry.update(changes)
        return entry

    def test_sound_entry_is_accepted(self):
        self.assertIsNone(wk.entry_damage(self.entry()))

    def test_lost_letters_anywhere_in_the_entry_are_an_error(self):
        damage = wk.entry_damage(self.entry(source={"name": "???? Deutsche Welle, 2 ?????? 2026"}))
        self.assertIn("source.name", damage)
        self.assertIn("UTF-8", damage)

    def test_mojibake_is_an_error(self):
        broken = "Ураження".encode("utf-8").decode("cp1251")
        self.assertIn("summaryUk", wk.entry_damage(self.entry(summaryUk=broken)))


if __name__ == "__main__":
    unittest.main()
