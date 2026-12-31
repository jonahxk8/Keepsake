"""Offline tests for slash-command visibility — no Discord,
no token needed.

The rule, changed 2026-12-02: a slash command's RESULT is a
normal public channel message, so both people see it and it
stays in the channel. Only things that must stay private or
are just errors stay ephemeral: the sealed letter/dua guards,
the run-inside-server / setup guards, and short validation
errors.

Covered here:

1. /vault list, /letters, /quran verse and /help slash replies
   are NOT ephemeral.
2. A /quran verse error still IS ephemeral.
3. The on_command_error reply no longer auto-deletes
   (no delete_after) — it stays in the channel too.

The sealed letter/dua Open reveal itself is covered in
tests/test_letters_open.py: it edits the sealed message in
place, it is never ephemeral.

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


class FakeSlashResponse:
    """Records send_message / defer calls, like an interaction
    response."""

    def __init__(self):
        self.sent = []
        self.deferred = False
        self.defer_kwargs = {}

    async def send_message(self, **kwargs):
        self.sent.append(kwargs)

    async def defer(self, **kwargs):
        self.deferred = True
        self.defer_kwargs = kwargs


class FakeFollowup:
    def __init__(self):
        self.sent = []

    async def send(self, **kwargs):
        self.sent.append(kwargs)


class FakeSlashInteraction:
    def __init__(self, user_id=111):
        self.user = SimpleNamespace(id=user_id)
        self.guild = None
        self.response = FakeSlashResponse()
        self.followup = FakeFollowup()


def is_public(send_kwargs):
    """A send is public when it does not ask for ephemeral."""
    return not send_kwargs.get("ephemeral", False)


class TestSlashResultsArePublic(unittest.IsolatedAsyncioTestCase):
    async def test_vault_list_is_public(self):
        inter = FakeSlashInteraction()
        await bot.vault_list_slash.callback(inter)
        self.assertEqual(len(inter.response.sent), 1)
        self.assertTrue(is_public(inter.response.sent[0]))
        self.assertEqual(inter.response.sent[0]["embed"].title, "memories")

    async def test_vault_list_bad_month_is_still_ephemeral(self):
        # A validation error stays private — only the result went public.
        inter = FakeSlashInteraction()
        await bot.vault_list_slash.callback(inter, month="nope")
        self.assertEqual(len(inter.response.sent), 1)
        self.assertTrue(inter.response.sent[0]["ephemeral"])

    async def test_letters_is_public(self):
        inter = FakeSlashInteraction()
        letter = {
            "id": "L1",
            "author_id": 111,
            "author_name": "Elijah",
            "text": "hi",
            "sealed": True,
            "allowed_ids": [111, 222],
            "opened_by": [],
            "created_at": "2026-12-02T00:00:00",
        }
        with mock.patch.object(bot, "load_letters", return_value=[letter]):
            await bot.letters_slash.callback(inter)
        self.assertEqual(len(inter.response.sent), 1)
        self.assertTrue(is_public(inter.response.sent[0]))
        self.assertEqual(inter.response.sent[0]["embed"].title, "letters")
        self.assertIn("sealed", inter.response.sent[0]["embed"].description)

    async def test_letters_empty_is_public(self):
        inter = FakeSlashInteraction()
        with mock.patch.object(bot, "load_letters", return_value=[]):
            await bot.letters_slash.callback(inter)
        self.assertEqual(len(inter.response.sent), 1)
        self.assertTrue(is_public(inter.response.sent[0]))

    async def test_quran_verse_is_public(self):
        inter = FakeSlashInteraction()
        with mock.patch.object(
            bot, "quran_verse_data",
            new=mock.AsyncMock(return_value=("2:152", "verse body")),
        ):
            await bot.quran_verse_slash.callback(inter, "2:152")
        # The result goes through the followup, in public.
        self.assertTrue(inter.response.deferred)
        self.assertFalse(inter.response.defer_kwargs.get("ephemeral", False))
        self.assertEqual(len(inter.followup.sent), 1)
        self.assertTrue(is_public(inter.followup.sent[0]))
        self.assertEqual(inter.followup.sent[0]["embed"].title, "2:152")

    async def test_quran_verse_error_is_still_ephemeral(self):
        inter = FakeSlashInteraction()
        with mock.patch.object(
            bot, "quran_verse_data",
            new=mock.AsyncMock(return_value=(None, "Use a reference like 2:152.")),
        ):
            await bot.quran_verse_slash.callback(inter, "nope")
        self.assertEqual(len(inter.followup.sent), 1)
        self.assertTrue(inter.followup.sent[0]["ephemeral"])

    async def test_help_is_public(self):
        inter = FakeSlashInteraction()
        await bot.help_slash.callback(inter)
        self.assertEqual(len(inter.response.sent), 1)
        self.assertTrue(is_public(inter.response.sent[0]))
        self.assertEqual(inter.response.sent[0]["embed"].title, "Keepsake — help")
        self.assertIn("view", inter.response.sent[0])


class FakeCtx:
    """Stands in for a prefix-command context: records sends."""

    def __init__(self):
        self.sent = []

    async def send(self, **kwargs):
        self.sent.append(kwargs)


class TestErrorReplyStays(unittest.IsolatedAsyncioTestCase):
    async def test_command_error_reply_has_no_delete_after(self):
        ctx = FakeCtx()
        try:
            raise RuntimeError("boom")
        except RuntimeError as error:
            await bot.bot.on_command_error(ctx, error)
        self.assertEqual(len(ctx.sent), 1)
        self.assertNotIn("delete_after", ctx.sent[0])


if __name__ == "__main__":
    unittest.main()
