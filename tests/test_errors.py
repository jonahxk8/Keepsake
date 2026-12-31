"""Offline tests for Keepsake's error handling and prefix
case-insensitivity — no Discord, no token needed.

Two things are covered here:

1. A failing prefix command used to answer "Something went
   wrong." and swallow the exception with no log at all — that
   is how the ,quran join failure stayed undiagnosed. Now
   on_command_error prints the full traceback to stdout (Railway
   logs) before sending the short user-facing embed. A
   CommandNotFound is still silent: ,Quran with a capital Q is a
   real command now, but a typo is not an error worth logging.

2. Prefix commands are case-insensitive: ,Quran, ,QURAN and
   ,quran all resolve to the same command, for every prefix
   command — the live failure was ,Quran join being silently
   ignored because command names were case-sensitive.

Run: PYTHONPATH=/tmp/discord-pkgs python -m unittest discover -s tests -v
"""

import contextlib
import io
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

from discord.ext import commands  # noqa: E402

import bot  # noqa: E402


class FakeCtx:
    """Stands in for a prefix-command context: records sends."""

    def __init__(self):
        self.sent = []

    async def send(self, **kwargs):
        self.sent.append(kwargs)


class TestOnCommandError(unittest.IsolatedAsyncioTestCase):
    async def test_failing_command_logs_the_traceback(self):
        ctx = FakeCtx()
        try:
            raise RuntimeError("boom in the voice handshake")
        except RuntimeError as error:
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                await bot.bot.on_command_error(ctx, error)
        logged = out.getvalue()
        # The full traceback goes to stdout, where Railway logs it.
        self.assertIn("Traceback", logged)
        self.assertIn("RuntimeError", logged)
        self.assertIn("boom in the voice handshake", logged)
        # The user still only sees the short message.
        self.assertEqual(len(ctx.sent), 1)
        description = ctx.sent[0]["embed"].description
        self.assertIn("Something went wrong", description)
        self.assertIn("Nothing new was saved", description)
        self.assertNotIn("Traceback", description)

    async def test_command_not_found_stays_silent(self):
        ctx = FakeCtx()
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            await bot.bot.on_command_error(ctx, commands.CommandNotFound("nope"))
        self.assertEqual(out.getvalue(), "")
        self.assertEqual(ctx.sent, [])

    async def test_error_handler_is_the_bot_event(self):
        # The handler must be the one the bot actually calls —
        # not a helper that nothing wires up.
        self.assertIs(bot.bot.on_command_error, bot.on_command_error)


class TestCaseInsensitiveDispatch(unittest.TestCase):
    def test_bot_is_case_insensitive(self):
        self.assertTrue(bot.bot.case_insensitive)

    def test_capitalised_commands_resolve(self):
        # The live failure: ,Quran join was silently ignored.
        for typed in ("Quran", "QURAN", "quran", "VAULT", "Vault", "Help", "HELP", "SETUP"):
            self.assertIsNotNone(
                bot.bot.get_command(typed),
                f"{typed!r} did not resolve to a command",
            )

    def test_case_variants_are_the_same_command(self):
        self.assertIs(bot.bot.get_command("Quran"), bot.bot.get_command("quran"))
        self.assertIs(bot.bot.get_command("VAULT"), bot.bot.get_command("vault"))
        self.assertIs(bot.bot.get_command("Help"), bot.bot.get_command("help"))

    def test_unknown_command_still_not_found(self):
        self.assertIsNone(bot.bot.get_command("Nope"))
        self.assertIsNone(bot.bot.get_command("QURANNN"))


def _fake_message(content):
    """A message just real enough for bot.get_context to parse
    the prefix and the command word out of it."""
    return SimpleNamespace(
        content=content,
        author=SimpleNamespace(id=111, bot=False),
        channel=SimpleNamespace(id=222),
        guild=None,
        _state=SimpleNamespace(),
    )


class TestPrefixDispatch(unittest.IsolatedAsyncioTestCase):
    """The real dispatch entry point, not just get_command: a
    typed message goes through get_context, and the command it
    resolves to is what actually runs."""

    def setUp(self):
        # get_context compares the author against the logged-in
        # bot user — offline there is none, so stand one in.
        self._old_user = bot.bot._connection.user
        bot.bot._connection.user = SimpleNamespace(id=999)
        self.addCleanup(setattr, bot.bot._connection, "user", self._old_user)

    async def test_quran_daily_with_capital_q(self):
        # The live failure: ,Quran daily was ignored completely
        # — no reply at all — because the capital Q made it a
        # CommandNotFound, which the error handler swallows.
        ctx = await bot.bot.get_context(_fake_message(",Quran daily"))
        self.assertIsNotNone(ctx.command)
        self.assertEqual(ctx.command.name, "quran")
        self.assertEqual(ctx.invoked_with, "Quran")

    async def test_quran_verse_with_capital_q(self):
        ctx = await bot.bot.get_context(_fake_message(",Quran verse 33:1"))
        self.assertIsNotNone(ctx.command)
        self.assertEqual(ctx.command.name, "quran")

    async def test_vault_list_all_caps(self):
        ctx = await bot.bot.get_context(_fake_message(",VAULT list"))
        self.assertIsNotNone(ctx.command)
        self.assertEqual(ctx.command.name, "vault")

    async def test_help_all_caps(self):
        ctx = await bot.bot.get_context(_fake_message(",Help"))
        self.assertIsNotNone(ctx.command)
        self.assertEqual(ctx.command.name, "help")

    async def test_lowercase_still_works(self):
        ctx = await bot.bot.get_context(_fake_message(",quran daily"))
        self.assertIsNotNone(ctx.command)
        self.assertEqual(ctx.command.name, "quran")

    async def test_bang_is_not_a_prefix(self):
        # ! is not a prefix any more: no command resolves.
        ctx = await bot.bot.get_context(_fake_message("!quran daily"))
        self.assertIsNone(ctx.command)

    async def test_plain_text_is_not_a_command(self):
        ctx = await bot.bot.get_context(_fake_message("hello there"))
        self.assertIsNone(ctx.command)


class TestQuranSubwordCase(unittest.IsolatedAsyncioTestCase):
    """The subcommand word after ,quran is lowercased before
    dispatch (sub = args[0].lower()), so ,Quran DAILY and
    ,Quran VERSE work too — not just the command name."""

    def _ctx(self):
        ctx = FakeCtx()
        ctx.author = SimpleNamespace(id=111, display_name="Elijah")
        ctx.guild = None
        return ctx

    async def test_daily_all_caps_subword(self):
        ctx = self._ctx()
        with mock.patch.object(
            bot, "quran_daily_data", new=mock.AsyncMock(
                return_value=("Verse of the day — 2:152", "body")
            ),
        ):
            await bot.quran_prefix.callback(ctx, "DAILY")
        self.assertEqual(len(ctx.sent), 1)
        self.assertEqual(ctx.sent[0]["embed"].title, "Verse of the day — 2:152")

    async def test_verse_mixed_case_subword(self):
        ctx = self._ctx()
        with mock.patch.object(
            bot, "quran_verse_data", new=mock.AsyncMock(
                return_value=("2:152", "body")
            ),
        ):
            await bot.quran_prefix.callback(ctx, "VERSE", "33:1")
        self.assertEqual(len(ctx.sent), 1)
        self.assertEqual(ctx.sent[0]["embed"].title, "2:152")

    async def test_unknown_subword_still_answers_with_usage(self):
        # A capitalised unknown sub-word is still unknown — it
        # gets the usage line, not silence.
        ctx = self._ctx()
        await bot.quran_prefix.callback(ctx, "NOPE")
        self.assertEqual(len(ctx.sent), 1)
        self.assertIn(",quran daily", ctx.sent[0]["embed"].description)


if __name__ == "__main__":
    unittest.main()
