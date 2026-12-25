from django.test import SimpleTestCase, TestCase

from .danger import danger_flags
from .routing import get_specialty, get_urgency, need_emergency
from .tests import ALL_CODES, make_answers


class DangerWordsTests(SimpleTestCase):
    def flags(self, text, key="symptoms_text"):
        return danger_flags({key: text})

    def test_russian_chest_and_arm(self):
        found = self.flags("Сильно давит в груди, немеет левая рука, не могу дышать")
        self.assertIn("chest_pain", found)
        self.assertIn("neuro_emergency", found)
        self.assertIn("difficulty_breathing", found)

    def test_kazakh(self):
        self.assertIn("chest_pain", self.flags("кеудем қысады"))
        self.assertIn("difficulty_breathing", self.flags("тыныс ала алмаймын"))
        self.assertIn("severe_bleeding", self.flags("қан тоқтамай жатыр"))

    def test_english(self):
        self.assertIn("chest_pain", self.flags("I have chest pain and pressure"))
        self.assertIn("difficulty_breathing", self.flags("I can't breathe"))
        self.assertIn("unconscious", self.flags("he passed out"))
        self.assertIn("neuro_emergency", self.flags("slurred speech and face droop"))

    def test_negation_is_ignored(self):
        self.assertEqual(self.flags("нет боли в груди, только кашель"), [])
        self.assertEqual(self.flags("no chest pain"), [])

    def test_harmless_text(self):
        self.assertEqual(self.flags("Сыпь на руке уже неделю"), [])

    def test_any_text_field_is_scanned(self):
        self.assertIn("chest_pain", self.flags("давит в груди", key="reason_text"))


class DangerRoutingTests(TestCase):
    def test_text_makes_it_urgent_and_103(self):
        answers = make_answers(preferred_specialty="dermatologist", symptoms_text="Сильно давит в груди, не могу дышать")
        urgency, reasons = get_urgency(answers)
        self.assertEqual(urgency, "urgent")
        self.assertTrue(need_emergency(answers))
        self.assertEqual(get_specialty(answers, ALL_CODES), "cardiologist")

    def test_child_goes_to_pediatrician(self):
        self.assertEqual(get_specialty(make_answers(age_group="child"), ALL_CODES), "pediatrician")

    def test_senior_with_pain_is_priority(self):
        urgency, _ = get_urgency(make_answers(age_group="senior", pain_level=3))
        self.assertEqual(urgency, "priority")
