"""Offline tests. All Graph calls are mocked."""
from contextlib import redirect_stdout
import io
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch, Mock

draft = runpy.run_path(str(Path(__file__).with_name("draft.py")))


class DraftTest(unittest.TestCase):
    def test_render(self):
        self.assertEqual(draft["render"]("one & <two>\n**three**\n \nfour"),
                         ["<p>one &amp; &lt;two&gt;<br><b>three</b></p>", "<p>four</p>"])
        with self.assertRaises(ValueError):
            draft["render"](" \n ")

    def test_insert(self):
        self.assertEqual(draft["insert"]('<BODY dir="ltr">quote</BODY>', "mine"),
                         '<BODY dir="ltr">minequote</BODY>')

    def test_send_guard(self):
        api = Mock()
        main = draft["main"]
        with tempfile.TemporaryDirectory() as home, patch.object(Path, "home", return_value=Path(home)), \
                patch.dict(main.__globals__, api=api), redirect_stdout(io.StringIO()), \
                patch("sys.argv", ["draft.py", "send", "--draft-id", "id"]):
            stored = {"isDraft": True, **draft["body"]("<p>A</p>\n<p>B</p>")}
            api.return_value = stored
            self.assertEqual(main(), 1)
            for parts in (["<p>A</p>"] * 2, ["<p>B</p>", "<p>A</p>"]):
                with self.assertRaises(ValueError):
                    draft["check"]("id", parts)
            draft["check"]("id", ["<p>A</p>", "<p>B</p>"])
            stored["isDraft"] = False
            self.assertEqual(main(), 1)
            stored["isDraft"] = True
            stored["body"]["content"] = "A B"
            self.assertEqual(main(), 1)
            self.assertTrue(all(c.args[0] == "GET" for c in api.call_args_list))
            stored["body"]["content"] = "<p>A</p>\n<p>B</p>"
            self.assertEqual(main(), 0)
            api.assert_called_with("POST", "/messages/id/send")


if __name__ == "__main__":
    unittest.main()
