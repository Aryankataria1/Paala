import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from paala.speech import spoken_hi, ssml_hi  # noqa: E402


class SpeechTests(unittest.TestCase):
    def test_degrees_are_said_in_words(self):
        self.assertEqual(spoken_hi("लगभग -1°C तक"), "लगभग शून्य से 1 डिग्री नीचे तक")
        self.assertEqual(spoken_hi("लगभग 4°C रहेगा"), "लगभग 4 डिग्री रहेगा")

    def test_helpline_digits_and_emoji(self):
        self.assertEqual(spoken_hi("🟢 कॉल करें 1800-180-1551"), "कॉल करें 1 8 0 0, 1 8 0, 1 5 5 1")

    def test_ssml_is_escaped_slower_and_paused(self):
        out = ssml_hi("नमस्ते <जी> & पाला। अगला")
        self.assertTrue(out.startswith('<speak><prosody rate="90%">'))
        self.assertIn("&lt;जी&gt; &amp;", out)
        self.assertIn('। <break time="300ms"/>अगला', out)


if __name__ == "__main__":
    unittest.main()
