"""Offline tests for Keepsake's Adhan DM reminders — no Discord,
no token, no live API needed.

Covered here:

1. dm_user: sends the reminder, returns True; closed DMs
   (discord.Forbidden) return False quietly and never raise, so
   the reminder loop cannot crash on them.
2. The Adhan set message promises channel AND DMs.
3. The minute-by-minute loop sends the Adhan ping to the channel
   AND to the person's DMs, and the pray-together ping to the
   channel AND to every human member's DMs — with fakes standing
   in for the guild, the channel and the user lookup.

Run: PYTHONPATH=/tmp/discord-pkgs python -m unittest discover -s tests -v
"""

import inspect
import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from unittest import mock

_TMP = tempfile.mkdtemp()
os.environ["DATA_DIR"] = _TMP
os.environ.setdefault("DISCORD_TOKEN", "x")
os.environ["KEEPSAKE_SEED_LOCK"] = "off"  # fake users in tests

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import discord  # noqa: E402

import bot  # noqa: E402
import logic  # noqa: E402


class FakeUser:
    """Stands in for a discord.User: send records the embed, or
    raises what the test asks for."""

    def __init__(self, user_id, error=None):
        self.id = user_id
        self.sent = []
        self._error = error

    async def send(self, **kwargs):
        if self._error is not None:
            raise self._error
        self.sent.append(kwargs)


def forbidden_error():
    """A real discord.Forbidden, as Discord raises for closed DMs."""
    response = mock.Mock()
    response.status = 403
    response.reason = "Forbidden"
    return discord.Forbidden(response, "Cannot send messages to this user")


class TestDmUser(unittest.IsolatedAsyncioTestCase):
    async def test_dm_sends_and_returns_true(self):
        user = FakeUser(111)
        with mock.patch.object(bot.bot, "get_user", return_value=user):
            sent = await bot.dm_user(111, bot.keepsake_embed("Test", "hello"))
        self.assertTrue(sent)
        self.assertEqual(len(user.sent), 1)
        self.assertEqual(user.sent[0]["embed"].title, "Test")

    async def test_dm_uses_fetch_when_not_cached(self):
        user = FakeUser(222)
        with mock.patch.object(bot.bot, "get_user", return_value=None):
            with mock.patch.object(
                bot.bot, "fetch_user", new=mock.AsyncMock(return_value=user)
            ):
                sent = await bot.dm_user(222, bot.keepsake_embed("Test", "hello"))
        self.assertTrue(sent)
        self.assertEqual(len(user.sent), 1)

    async def test_closed_dms_return_false_quietly(self):
        user = FakeUser(111, error=forbidden_error())
        with mock.patch.object(bot.bot, "get_user", return_value=user):
            sent = await bot.dm_user(111, bot.keepsake_embed("Test", "hello"))
        self.assertFalse(sent)
        self.assertEqual(user.sent, [])

    async def test_fetch_failure_returns_false_quietly(self):
        with mock.patch.object(bot.bot, "get_user", return_value=None):
            with mock.patch.object(
                bot.bot,
                "fetch_user",
                new=mock.AsyncMock(side_effect=discord.DiscordException("gone")),
            ):
                sent = await bot.dm_user(333, bot.keepsake_embed("Test", "hello"))
        self.assertFalse(sent)


class TestAdhanSetWording(unittest.TestCase):
    def test_set_message_promises_channel_and_dms(self):
        self.assertEqual(
            bot.ADHAN_SET_PING_LINE,
            "prayer posts go in #adhan, and i will DM you too.",
        )

    def test_old_channel_only_promise_is_gone(self):
        source = open(os.path.join(os.path.dirname(__file__), "..", "bot.py")).read()
        self.assertNotIn("I will ping you here at prayer time.", source)

    def test_loop_calls_dm_user(self):
        # Both the Adhan ping and the pray-together ping go through
        # dm_user — a closed DM must never lose the channel ping.
        source = inspect.getsource(bot._adhan_check_once_inner)
        self.assertEqual(source.count("dm_user"), 2)


class TestReminderLoop(unittest.IsolatedAsyncioTestCase):
    def _text_channel(self):
        # A mock with the TextChannel class, so the loop's
        # isinstance(channel, discord.TextChannel) check passes.
        channel = mock.Mock(spec=discord.TextChannel)
        channel.send = mock.AsyncMock()
        return channel

    def _guild_mock(self, channel):
        guild = mock.Mock()
        guild.get_channel.return_value = channel
        return guild

    async def test_adhan_ping_goes_to_channel_and_dm(self):
        now = datetime.now(timezone.utc)
        channel = self._text_channel()
        guild = self._guild_mock(channel)
        settings = {
            "users": {
                "111": {
                    "user_id": 111,
                    "guild_id": 1,
                    "channel_id": 2,
                    "city": "Test City",
                    "country": "US",
                    "method": 2,
                    "enabled": True,
                }
            },
            "cache": {},
        }
        entry = {
            "timings": {
                "Fajr": now.strftime("%H:%M"),
                "Dhuhr": "11:46",
                "Asr": "14:24",
                "Maghrib": "16:42",
                "Isha": "17:57",
            },
            "timezone": "UTC",
            "date": now.date().isoformat(),
            "notified": [],
        }
        with (
            mock.patch.object(bot, "load_adhan", return_value=settings),
            mock.patch.object(bot, "load_v103",
                              return_value=bot.v103_mod.new_state()),
            mock.patch.object(bot, "save_v103"),
            mock.patch.object(bot, "save_adhan"),
            mock.patch.object(
                bot, "ensure_adhan_cache", new=mock.AsyncMock(return_value=entry)
            ),
            mock.patch.object(bot, "load_pray", return_value={"times": []}),
            mock.patch.object(bot, "save_pray"),
            mock.patch.object(bot.bot, "get_guild", return_value=guild),
            mock.patch.object(bot, "dm_user", new=mock.AsyncMock(return_value=True)) as dm,
        ):
            await bot._adhan_check_once_inner()
        # Channel ping once, DM once, same reminder.
        self.assertEqual(channel.send.call_count, 1)
        channel_embed = channel.send.call_args.kwargs["embed"]
        self.assertIn("Fajr", channel_embed.title)
        self.assertEqual(dm.call_count, 1)
        dm_user_id, dm_embed = dm.call_args.args
        self.assertEqual(dm_user_id, 111)
        self.assertIs(dm_embed, channel_embed)

    async def test_adhan_dm_failure_does_not_break_the_loop(self):
        # Closed DMs: the channel ping still goes out, the loop
        # still finishes, and no exception escapes.
        now = datetime.now(timezone.utc)
        channel = self._text_channel()
        guild = self._guild_mock(channel)
        settings = {
            "users": {
                "111": {
                    "user_id": 111,
                    "guild_id": 1,
                    "channel_id": 2,
                    "city": "Test City",
                    "country": "US",
                    "method": 2,
                    "enabled": True,
                }
            },
            "cache": {},
        }
        entry = {
            "timings": {"Fajr": now.strftime("%H:%M")},
            "timezone": "UTC",
            "date": now.date().isoformat(),
            "notified": [],
        }
        with (
            mock.patch.object(bot, "load_adhan", return_value=settings),
            mock.patch.object(bot, "load_v103",
                              return_value=bot.v103_mod.new_state()),
            mock.patch.object(bot, "save_v103"),
            mock.patch.object(bot, "save_adhan"),
            mock.patch.object(
                bot, "ensure_adhan_cache", new=mock.AsyncMock(return_value=entry)
            ),
            mock.patch.object(bot, "load_pray", return_value={"times": []}),
            mock.patch.object(bot, "save_pray"),
            mock.patch.object(bot.bot, "get_guild", return_value=guild),
            mock.patch.object(
                bot, "dm_user", new=mock.AsyncMock(return_value=False)
            ) as dm,
        ):
            await bot._adhan_check_once_inner()
        self.assertEqual(channel.send.call_count, 1)
        self.assertEqual(dm.call_count, 1)

    async def test_pray_ping_goes_to_channel_and_every_member_dm(self):
        now = datetime.now(timezone.utc)
        channel = self._text_channel()
        guild = self._guild_mock(channel)
        pray_store = {
            "times": [
                {
                    "time": now.strftime("%H:%M"),
                    "tz": "UTC",
                    "guild_id": 1,
                    "channel_id": 2,
                }
            ]
        }
        with (
            mock.patch.object(bot, "load_adhan", return_value={"users": {}, "cache": {}}),
            mock.patch.object(bot, "save_adhan"),
            mock.patch.object(bot, "load_pray", return_value=pray_store),
            mock.patch.object(bot, "save_pray"),
            mock.patch.object(bot.bot, "get_guild", return_value=guild),
            mock.patch.object(bot, "human_member_ids", return_value=[111, 222]),
            mock.patch.object(bot, "dm_user", new=mock.AsyncMock(return_value=True)) as dm,
        ):
            await bot._adhan_check_once_inner()
        self.assertEqual(channel.send.call_count, 1)
        channel_embed = channel.send.call_args.kwargs["embed"]
        self.assertEqual(channel_embed.title, "pray together")
        # One DM per human member, same reminder as the channel.
        self.assertEqual(dm.call_count, 2)
        self.assertEqual([call.args[0] for call in dm.call_args_list], [111, 222])
        for call in dm.call_args_list:
            self.assertIs(call.args[1], channel_embed)


if __name__ == "__main__":
    unittest.main()
