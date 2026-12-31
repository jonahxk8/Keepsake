"""Offline test for the reading-hour timer task — no Discord, no token.

The timer runs on a real asyncio sleep, but with a 0.05s duration,
not 30 minutes. The guild/channel are fakes; the bot's get_guild is
patched, and discord.TextChannel is patched to the fake channel
class so the isinstance check in reading_timer_done passes.

Run: python -m unittest discover -s tests -v
"""

import asyncio
import os
import sys
import tempfile
import unittest
from datetime import timedelta
from unittest import mock

_TMP = tempfile.mkdtemp()
os.environ["DATA_DIR"] = _TMP
os.environ.setdefault("DISCORD_TOKEN", "x")
os.environ["KEEPSAKE_SEED_LOCK"] = "off"  # fake users in tests

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import discord  # noqa: E402

import bot  # noqa: E402
import logic  # noqa: E402


class FakeMember:
    def __init__(self, member_id):
        self.id = member_id
        self.bot = False


class FakeChannel:
    def __init__(self):
        self.sent = []

    async def send(self, embed=None, **kwargs):
        self.sent.append(embed)
        return None


class FakeGuild:
    def __init__(self, channel):
        self.members = [FakeMember(111), FakeMember(222)]
        self._channel = channel

    def get_channel(self, channel_id):
        return self._channel


class TestReadingTimerTask(unittest.IsolatedAsyncioTestCase):
    async def asyncTearDown(self):
        bot.cancel_reading_task()

    async def test_timer_rings_and_pings_both(self):
        now = bot.datetime.now(bot.timezone.utc)
        ends = now + timedelta(seconds=0.05)
        state = logic.new_reading_state()
        ok, err = logic.start_reading(
            state, 111, "Elijah", 30, "Dune", 10, 20,
            now.isoformat(), ends.isoformat(),
        )
        self.assertTrue(ok, err)
        bot.save_reading(state)

        fake_channel = FakeChannel()
        fake_guild = FakeGuild(fake_channel)
        with (
            mock.patch.object(bot.bot, "get_guild", return_value=fake_guild),
            mock.patch.object(discord, "TextChannel", FakeChannel),
        ):
            bot.start_reading_task(0.05)
            await asyncio.sleep(0.3)

        state_after = bot.load_reading()
        self.assertIsNotNone(state_after["active"])
        self.assertTrue(state_after["active"]["collecting"])
        self.assertEqual(len(fake_channel.sent), 1)
        ping = fake_channel.sent[0]
        self.assertEqual(ping.title, "Reading time is up")
        self.assertIn("<@111>", ping.description)
        self.assertIn("<@222>", ping.description)
        self.assertIn("Dune", ping.description)

    async def test_timer_does_nothing_when_cancelled_first(self):
        now = bot.datetime.now(bot.timezone.utc)
        ends = now + timedelta(seconds=0.05)
        state = logic.new_reading_state()
        logic.start_reading(
            state, 111, "Elijah", 30, None, 10, 20,
            now.isoformat(), ends.isoformat(),
        )
        bot.save_reading(state)
        fake_channel = FakeChannel()
        fake_guild = FakeGuild(fake_channel)
        with (
            mock.patch.object(bot.bot, "get_guild", return_value=fake_guild),
            mock.patch.object(discord, "TextChannel", FakeChannel),
        ):
            bot.start_reading_task(0.05)
            bot.cancel_reading_task()
            # The session itself is cancelled the same way /reading cancel does.
            logic.cancel_reading(state)
            bot.save_reading(state)
            await asyncio.sleep(0.3)
        self.assertEqual(fake_channel.sent, [])
        self.assertIsNone(bot.load_reading()["active"])


if __name__ == "__main__":
    unittest.main()
