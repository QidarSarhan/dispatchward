import unittest

from slug import slug


class SlugTests(unittest.TestCase):
    def test_words(self):
        self.assertEqual(slug("Hello World"), "hello-world")

    def test_punctuation_is_dropped(self):
        self.assertEqual(slug("Hello, World!"), "hello-world")

    def test_spaces_and_dashes_never_repeat(self):
        self.assertEqual(slug("  one  -  two "), "one-two")

    def test_accents_become_plain_letters(self):
        self.assertEqual(slug("Café Zürich"), "cafe-zurich")

    def test_nothing_left(self):
        self.assertEqual(slug("!!!"), "")


if __name__ == "__main__":
    unittest.main()
