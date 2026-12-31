"""Camera-roll slash photo tests (v10.1) — offline, fakes only.

Covers: `photo` attachment option present on the seven slash
commands, image/size validation, re-post-then-save flow (record
points at the bot re-post message, credited to the picker), bot
re-posts not double-saving via on_message, message_link path
unchanged, and unauthorized refusal.
"""

import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest import mock

os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="keepsake-cam-")
os.environ.setdefault("DISCORD_TOKEN", "x")
os.environ["KEEPSAKE_SEED_LOCK"] = "off"  # fake users in tests
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import discord  # noqa: E402
import bot  # noqa: E402
from keepsake.auth import AuthPolicy  # noqa: E402

NOW = datetime(2026, 12, 30, 12, 0, tzinfo=timezone.utc)


class FakeAttachment:
    def __init__(self, filename="IMG_0001.jpg", size=1234,
                 content_type="image/jpeg", data=b"jpegbytes", url=None, id=9001):
        self.filename = filename
        self.size = size
        self.content_type = content_type
        self._data = data
        self.url = url or f"https://cdn.example/{filename}"
        self.id = id

    async def read(self):
        return self._data


class FakeMessage:
    _next = 5000

    def __init__(self, channel, content="", attachments=None, author=None):
        FakeMessage._next += 1
        self.id = FakeMessage._next
        self.channel = channel
        self.content = content
        self.attachments = attachments or []
        self.author = author or SimpleNamespace(
            id=999, display_name="Keepsake", bot=True)
        self.created_at = NOW
        self.guild = channel.guild if channel else None
        self.reference = None
        self.deleted = False

    async def delete(self):
        self.deleted = True


class FakeChannel:
    def __init__(self, name, guild, id=700):
        self.name = name
        self.guild = guild
        self.id = id
        self.sent = []
        self.mention = f"#{name}"

    async def send(self, content=None, file=None, embed=None, view=None):
        attachments = []
        if file is not None:
            attachments = [FakeAttachment(
                filename=file.filename, url="https://cdn.example/reposted.jpg",
                id=9100 + len(self.sent))]
        message = FakeMessage(self, content or "", attachments)
        self.sent.append(message)
        return message

    async def fetch_message(self, message_id):
        for message in self.sent:
            if message.id == message_id:
                return message
        raise discord.NotFound(mock.Mock(status=404), "not found")


class FakeGuild:
    def __init__(self):
        self.id = 444
        self.owner_id = 111
        self.members = [
            SimpleNamespace(id=111, display_name="Person A", bot=False),
            SimpleNamespace(id=222, display_name="Person B", bot=False),
        ]
        self.text_channels = [
            FakeChannel(name, self, id=700 + i)
            for i, name in enumerate(
                ["memories", "letters", "future-home", "pets", "general"])
        ]
        self.categories = []

    def get_channel(self, channel_id):
        return next((c for c in self.text_channels if c.id == channel_id), None)

    def channel(self, name):
        return next(c for c in self.text_channels if c.name == name)


class FakeResponse:
    def __init__(self):
        self.sent = []
        self.deferred = False

    def is_done(self):
        return self.deferred or bool(self.sent)

    async def send_message(self, **kwargs):
        self.sent.append(kwargs)

    async def defer(self, **kwargs):
        self.deferred = True


class FakeFollowup:
    def __init__(self):
        self.sent = []

    async def send(self, **kwargs):
        self.sent.append(kwargs)


class FakeInteraction:
    def __init__(self, guild, user_id=111, channel=None):
        self.guild = guild
        self.user = SimpleNamespace(
            id=user_id, display_name="Person A" if user_id == 111 else "Stranger")
        self.channel = channel or (guild.channel("general") if guild else None)
        self.channel_id = self.channel.id if self.channel else None
        self.response = FakeResponse()
        self.followup = FakeFollowup()


def replies(inter):
    return inter.response.sent + inter.followup.sent


class TestPhotoOptionPresent(unittest.TestCase):
    def test_photo_attachment_option_on_all_seven(self):
        expected = {
            ("vault", "add"), ("home", "add"), ("pets", "add"),
            ("sunset", "add"), ("outfit", "add"), ("cook", "done"),
            ("letter", "write"),
        }
        for group_name, sub_name in expected:
            group = bot.bot.tree.get_command(group_name)
            self.assertIsNotNone(group, group_name)
            command = group.get_command(sub_name)
            self.assertIsNotNone(command, f"{group_name} {sub_name}")
            params = {p.name: p for p in command.parameters}
            self.assertIn("photo", params, f"{group_name} {sub_name}")
            self.assertEqual(
                params["photo"].type, discord.AppCommandOptionType.attachment,
                f"{group_name} {sub_name} photo must be an attachment option")
            self.assertFalse(params["photo"].required)


class TestValidation(unittest.TestCase):
    def test_non_image_rejected(self):
        error = bot.validate_photo_attachment(
            FakeAttachment("notes.pdf", content_type="application/pdf"))
        self.assertIn("Nothing was saved", error)

    def test_oversize_rejected(self):
        error = bot.validate_photo_attachment(
            FakeAttachment(size=bot.PHOTO_MAX_BYTES + 1))
        self.assertIn("too big", error)
        self.assertIn("Nothing was saved", error)

    def test_good_photo_passes(self):
        self.assertIsNone(bot.validate_photo_attachment(FakeAttachment()))
        self.assertIsNone(bot.validate_photo_attachment(None))


class TestRepostFlow(unittest.IsolatedAsyncioTestCase):
    async def test_vault_add_camera_roll_reposts_and_saves(self):
        guild = FakeGuild()
        inter = FakeInteraction(guild)
        saved = []
        with mock.patch.object(bot, "load_memories", return_value=[]), \
                mock.patch.object(bot, "save_memories",
                                  side_effect=lambda m: saved.extend(m)):
            await bot.vault_add_slash.callback(
                inter, photo=FakeAttachment(), caption="beach day")
        memories_channel = guild.channel("memories")
        self.assertEqual(len(memories_channel.sent), 1)  # re-posted there
        repost = memories_channel.sent[0]
        self.assertEqual(repost.content, "beach day")
        self.assertTrue(inter.response.deferred)  # deferred before upload
        self.assertEqual(len(saved), 1)
        entry = saved[0]
        self.assertEqual(entry["message_id"], repost.id)  # durable record
        self.assertEqual(entry["channel_id"], memories_channel.id)
        self.assertEqual(entry["author_id"], 111)  # picker, not the bot
        self.assertEqual(entry["caption"], "beach day")
        self.assertIn(str(repost.id), entry["jump_url"])
        self.assertEqual(replies(inter)[0]["embed"].title, "saved")

    async def test_vault_add_neither_photo_nor_link_errors(self):
        inter = FakeInteraction(FakeGuild())
        await bot.vault_add_slash.callback(inter)
        self.assertTrue(replies(inter)[0]["ephemeral"])
        self.assertIn("camera roll", replies(inter)[0]["embed"].description)

    async def test_vault_add_bad_file_saves_nothing(self):
        guild = FakeGuild()
        inter = FakeInteraction(guild)
        with mock.patch.object(bot, "save_memories") as save:
            await bot.vault_add_slash.callback(
                inter, photo=FakeAttachment("x.pdf", content_type="application/pdf"))
        save.assert_not_called()
        self.assertEqual(guild.channel("memories").sent, [])
        self.assertIn("Nothing was saved", replies(inter)[0]["embed"].description)

    async def test_home_add_camera_roll_goes_to_future_home(self):
        guild = FakeGuild()
        inter = FakeInteraction(guild)
        saved = []
        with mock.patch.object(bot, "load_future_home", return_value=[]), \
                mock.patch.object(bot, "save_future_home",
                                  side_effect=lambda m: saved.extend(m)):
            await bot.home_add_slash.callback(inter, photo=FakeAttachment())
        self.assertEqual(len(guild.channel("future-home").sent), 1)
        self.assertEqual(saved[0]["channel_id"], guild.channel("future-home").id)

    async def test_pets_add_camera_roll(self):
        guild = FakeGuild()
        inter = FakeInteraction(guild)
        saved = []
        with mock.patch.object(bot, "load_pets", return_value=[]), \
                mock.patch.object(bot, "save_pets",
                                  side_effect=lambda m: saved.extend(m)):
            await bot.pets_add_slash.callback(
                inter, photo=FakeAttachment(), pet_name="Miso")
        self.assertEqual(len(guild.channel("pets").sent), 1)
        self.assertEqual(saved[0]["pet_name"], "Miso")
        self.assertEqual(saved[0]["author_id"], 111)

    async def test_sunset_add_camera_roll(self):
        guild = FakeGuild()
        inter = FakeInteraction(guild)
        store = {"days": {}}
        with mock.patch.object(bot, "load_sunsets", return_value=store), \
                mock.patch.object(bot, "save_sunsets"):
            await bot.sunset_add_slash.callback(inter, photo=FakeAttachment())
        day = store["days"]["2026-12-30"]["entries"][0]
        self.assertEqual(day["user_id"], 111)
        self.assertEqual(len(guild.channel("general").sent), 1)

    async def test_letter_write_camera_roll_photo_wins_over_link(self):
        guild = FakeGuild()
        inter = FakeInteraction(guild)
        saved = []
        with mock.patch.object(bot, "load_letters", return_value=[]), \
                mock.patch.object(bot, "save_letters",
                                  side_effect=lambda m: saved.extend(m)):
            await bot.letter_write_slash.callback(
                inter, text="for you", photo=FakeAttachment(),
                photo_link="https://discord.com/channels/444/700/123456789012345678")
        repost = guild.channel("letters").sent[0]
        self.assertEqual(saved[0]["photo_message_id"], repost.id)
        self.assertEqual(len(guild.channel("letters").sent), 2)  # photo + sealed

    async def test_download_failure_saves_nothing(self):
        guild = FakeGuild()
        inter = FakeInteraction(guild)
        broken = FakeAttachment()

        async def boom():
            raise RuntimeError("cdn down")
        broken.read = boom
        with mock.patch.object(bot, "save_memories") as save:
            await bot.vault_add_slash.callback(inter, photo=broken)
        save.assert_not_called()
        self.assertIn("Nothing was saved", replies(inter)[0]["embed"].description)


class TestLinkPathUnchanged(unittest.IsolatedAsyncioTestCase):
    async def test_pets_add_message_link_still_works(self):
        guild = FakeGuild()
        inter = FakeInteraction(guild)
        target = FakeMessage(
            guild.channel("memories"), "cat pic", [FakeAttachment()],
            author=SimpleNamespace(id=222, display_name="Person B", bot=False))
        saved = []
        with mock.patch.object(
                bot, "resolve_photo_message",
                new=mock.AsyncMock(return_value=target)), \
                mock.patch.object(bot, "load_pets", return_value=[]), \
                mock.patch.object(bot, "save_pets",
                                  side_effect=lambda m: saved.extend(m)):
            await bot.pets_add_slash.callback(
                inter, message_link="https://discord.com/channels/444/700/5001")
        self.assertEqual(saved[0]["message_id"], target.id)
        self.assertEqual(saved[0]["author_id"], 222)
        self.assertEqual(saved[0]["caption"], "cat pic")
        self.assertFalse(inter.response.deferred)


class TestNoDoubleSave(unittest.IsolatedAsyncioTestCase):
    async def test_bot_repost_ignored_by_on_message(self):
        guild = FakeGuild()
        channel = guild.channel("memories")
        repost = FakeMessage(channel, "beach day", [FakeAttachment()])
        repost.guild = guild
        with mock.patch.object(bot.bot, "process_commands",
                               new=mock.AsyncMock()) as process, \
                mock.patch.object(bot, "save_memories") as save:
            await bot.on_message(repost)
        save.assert_not_called()
        process.assert_awaited_once()


class TestUnauthorized(unittest.IsolatedAsyncioTestCase):
    async def test_tree_check_refuses_stranger(self):
        inter = FakeInteraction(FakeGuild(), user_id=999)
        with mock.patch.object(bot, "AUTH", AuthPolicy({111, 222}, {111})):
            allowed = await bot._tree_interaction_check(inter)
        self.assertFalse(allowed)
        self.assertIn("private", replies(inter)[0]["embed"].description)
        self.assertTrue(replies(inter)[0]["ephemeral"])


if __name__ == "__main__":
    unittest.main()
