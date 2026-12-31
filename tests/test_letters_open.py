"""Offline tests for opening sealed letters and duas — no
Discord, no token needed.

The rule, changed 2026-12-02: opening is permanent. When the
person allowed to open it taps Open, the bot edits the sealed
message in place to show the full letter/dua, the Open button
goes away, and it stays in the channel forever. The seal is
about WHO can open it, not secrecy after opening.

Covered here:

1. Recipient opens a letter: the original message is edited to
   the full-content embed with no button, the letter is marked
   opened in the data (sealed False), nothing ephemeral is sent.
2. Same for a sealed dua.
3. A non-recipient still gets the short ephemeral refusal and
   the message is untouched.
4. A gone letter/dua still gets the ephemeral "gone" reply.
5. An already-opened letter has no working Open button: the
   first open removed it (view=None), and a second tap just
   re-shows the same embed, never an ephemeral copy.

Run: PYTHONPATH=/tmp/discord-pkgs python -m unittest discover -s tests -v
"""

import os
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

_TMP = tempfile.mkdtemp()
os.environ["DATA_DIR"] = _TMP
os.environ.setdefault("DISCORD_TOKEN", "x")
os.environ["KEEPSAKE_SEED_LOCK"] = "off"  # fake users in tests

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import bot  # noqa: E402


class FakeResponse:
    """Records edit_message / send_message calls, like an
    interaction response."""

    def __init__(self):
        self.edits = []
        self.sent = []

    async def edit_message(self, **kwargs):
        self.edits.append(kwargs)

    async def send_message(self, **kwargs):
        self.sent.append(kwargs)


class FakeInteraction:
    def __init__(self, user_id):
        self.user = SimpleNamespace(id=user_id)
        self.response = FakeResponse()


def make_letter(**overrides):
    letter = {
        "id": "L1",
        "author_id": 111,
        "author_name": "Elijah",
        "text": "hello love, this is for you",
        "sealed": True,
        "allowed_ids": [111, 222],
        "opened_by": [],
        "created_at": "2026-12-02T00:00:00",
        "photo_message_id": None,
    }
    letter.update(overrides)
    return letter


def make_dua(**overrides):
    dua = {
        "id": "D1",
        "author_id": 111,
        "author_name": "Elijah",
        "text": "a dua for you",
        "sealed": True,
        "allowed_ids": [111, 222],
        "opened_by": [],
        "created_at": "2026-12-02T00:00:00",
    }
    dua.update(overrides)
    return dua


class TestLetterOpen(unittest.IsolatedAsyncioTestCase):
    async def test_recipient_open_edits_the_message_in_place(self):
        letter = make_letter()
        inter = FakeInteraction(222)
        saved = []
        with mock.patch.object(bot, "load_letters", return_value=[letter]):
            with mock.patch.object(bot, "save_letters", side_effect=lambda ls: saved.append(ls)):
                view = bot.LetterView("L1")
                await view.children[0].callback(inter)
        # The reveal is the edit: full content, no button, and it
        # stays in the channel. Nothing ephemeral is sent.
        self.assertEqual(len(inter.response.edits), 1)
        edit = inter.response.edits[0]
        self.assertEqual(edit["embed"].title, "Letter from Elijah")
        self.assertIn("hello love, this is for you", edit["embed"].description)
        self.assertIsNone(edit["view"])
        self.assertEqual(inter.response.sent, [])
        # Marked opened in the data, so a restart never re-seals
        # it or re-shows the button.
        self.assertFalse(letter["sealed"])
        self.assertEqual(letter["opened_by"], [222])
        self.assertEqual(len(saved), 1)

    async def test_author_can_open_their_own_letter(self):
        letter = make_letter()
        inter = FakeInteraction(111)
        with mock.patch.object(bot, "load_letters", return_value=[letter]):
            with mock.patch.object(bot, "save_letters"):
                await bot.LetterView("L1").children[0].callback(inter)
        self.assertEqual(len(inter.response.edits), 1)
        self.assertIsNone(inter.response.edits[0]["view"])

    async def test_non_recipient_gets_ephemeral_refusal(self):
        letter = make_letter()
        inter = FakeInteraction(999)
        with mock.patch.object(bot, "load_letters", return_value=[letter]):
            with mock.patch.object(bot, "save_letters") as save:
                await bot.LetterView("L1").children[0].callback(inter)
        self.assertEqual(inter.response.edits, [])
        self.assertEqual(len(inter.response.sent), 1)
        self.assertTrue(inter.response.sent[0]["ephemeral"])
        self.assertIn(
            "This letter is not for you.",
            inter.response.sent[0]["embed"].description,
        )
        # The message is untouched and the letter stays sealed.
        self.assertTrue(letter["sealed"])
        self.assertEqual(letter["opened_by"], [])
        save.assert_not_called()

    async def test_gone_letter_gets_ephemeral_reply(self):
        inter = FakeInteraction(222)
        with mock.patch.object(bot, "load_letters", return_value=[]):
            await bot.LetterView("no-such-letter").children[0].callback(inter)
        self.assertEqual(inter.response.edits, [])
        self.assertEqual(len(inter.response.sent), 1)
        self.assertTrue(inter.response.sent[0]["ephemeral"])
        self.assertIn("That letter is gone.", inter.response.sent[0]["embed"].description)

    async def test_already_opened_letter_has_no_working_button(self):
        letter = make_letter(sealed=False, opened_by=[222])
        inter = FakeInteraction(222)
        with mock.patch.object(bot, "load_letters", return_value=[letter]):
            with mock.patch.object(bot, "save_letters") as save:
                view = bot.LetterView("L1")
                await view.children[0].callback(inter)
        # The first open already removed the button (view=None);
        # a second tap just re-shows the same embed in place —
        # never an ephemeral copy, never a re-seal.
        self.assertEqual(len(inter.response.edits), 1)
        self.assertIsNone(inter.response.edits[0]["view"])
        self.assertEqual(inter.response.sent, [])
        self.assertFalse(letter["sealed"])
        save.assert_not_called()


class TestDuaOpen(unittest.IsolatedAsyncioTestCase):
    async def test_recipient_open_edits_the_message_in_place(self):
        dua = make_dua()
        inter = FakeInteraction(222)
        with mock.patch.object(bot, "load_duas", return_value=[dua]):
            with mock.patch.object(bot, "save_duas"):
                await bot.DuaView("D1").children[0].callback(inter)
        self.assertEqual(len(inter.response.edits), 1)
        edit = inter.response.edits[0]
        self.assertEqual(edit["embed"].title, "A dua from Elijah")
        self.assertIn("a dua for you", edit["embed"].description)
        self.assertIsNone(edit["view"])
        self.assertEqual(inter.response.sent, [])
        self.assertFalse(dua["sealed"])
        self.assertEqual(dua["opened_by"], [222])

    async def test_author_cannot_open_their_own_dua(self):
        dua = make_dua()
        inter = FakeInteraction(111)
        with mock.patch.object(bot, "load_duas", return_value=[dua]):
            await bot.DuaView("D1").children[0].callback(inter)
        self.assertEqual(inter.response.edits, [])
        self.assertEqual(len(inter.response.sent), 1)
        self.assertTrue(inter.response.sent[0]["ephemeral"])
        self.assertIn(
            "This dua is for the other person.",
            inter.response.sent[0]["embed"].description,
        )
        self.assertTrue(dua["sealed"])

    async def test_non_recipient_gets_ephemeral_refusal(self):
        dua = make_dua()
        inter = FakeInteraction(999)
        with mock.patch.object(bot, "load_duas", return_value=[dua]):
            await bot.DuaView("D1").children[0].callback(inter)
        self.assertEqual(inter.response.edits, [])
        self.assertEqual(len(inter.response.sent), 1)
        self.assertTrue(inter.response.sent[0]["ephemeral"])
        self.assertTrue(dua["sealed"])

    async def test_gone_dua_gets_ephemeral_reply(self):
        inter = FakeInteraction(222)
        with mock.patch.object(bot, "load_duas", return_value=[]):
            await bot.DuaView("no-such-dua").children[0].callback(inter)
        self.assertEqual(inter.response.edits, [])
        self.assertEqual(len(inter.response.sent), 1)
        self.assertTrue(inter.response.sent[0]["ephemeral"])
        self.assertIn("That dua is gone.", inter.response.sent[0]["embed"].description)

    async def test_already_opened_dua_has_no_working_button(self):
        dua = make_dua(sealed=False, opened_by=[222])
        inter = FakeInteraction(222)
        with mock.patch.object(bot, "load_duas", return_value=[dua]):
            with mock.patch.object(bot, "save_duas") as save:
                await bot.DuaView("D1").children[0].callback(inter)
        self.assertEqual(len(inter.response.edits), 1)
        self.assertIsNone(inter.response.edits[0]["view"])
        self.assertEqual(inter.response.sent, [])
        self.assertFalse(dua["sealed"])
        save.assert_not_called()


if __name__ == "__main__":
    unittest.main()
