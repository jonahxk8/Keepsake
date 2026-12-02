"""Offline tests for Keepsake's `,` prefix and paged help — no
Discord, no token needed.

Two things are covered here:

1. Prefixes: every prefix command works with BOTH `!` and `,`
   (like Wild), and `!` still works. The on_message guards that
   keep commands out of the dua list / reading lines / pot replies
   must treat both prefixes as commands.

2. Paged help: /help (and !help / ,help) shows one category per
   page, with Prev / Next buttons and a category jump menu. The
   pager is persistent and stateless — it reads the current page
   back from the message's embed footer, so it keeps working after
   a restart. The buttons must be recognised: in Wild, a global
   interaction handler swallowed buttons it did not know, and they
   answered "That button isn't available anymore". This bot has no
   global handler at all, and every custom_id is on the recognised
   list in logic.is_recognised_button_custom_id.

   A second button bug is caught here too: discord.py calls
   item.callback(interaction) with ONE argument, so a callback
   written as (self, interaction, button) raises TypeError at
   dispatch time and the button silently fails. That was the
   LetterView / DuaView bug — their Open buttons never worked —
   fixed alongside this help work.

Run: PYTHONPATH=/tmp/discord-pkgs python -m unittest discover -s tests -v
"""

import inspect
import os
import sys
import tempfile
import unittest
from types import SimpleNamespace

_TMP = tempfile.mkdtemp()
os.environ["DATA_DIR"] = _TMP
os.environ.setdefault("DISCORD_TOKEN", "x")

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import discord  # noqa: E402

import bot  # noqa: E402
import logic  # noqa: E402


def slash_command_names():
    """Every registered slash command, as the full name a user
    types (e.g. "vault list", "help", "quran verse")."""
    names = set()
    for cmd in bot.bot.tree.get_commands():
        if hasattr(cmd, "commands"):
            for sub in cmd.commands:
                names.add(f"{cmd.name} {sub.name}")
        else:
            names.add(cmd.name)
    return names


class TestPrefixes(unittest.TestCase):
    def test_both_prefixes_listed(self):
        self.assertIn("!", logic.COMMAND_PREFIXES)
        self.assertIn(",", logic.COMMAND_PREFIXES)

    def test_bot_uses_both_prefixes(self):
        self.assertIn("!", bot.bot.command_prefix)
        self.assertIn(",", bot.bot.command_prefix)

    def test_is_command_message(self):
        self.assertTrue(logic.is_command_message("!vault list"))
        self.assertTrue(logic.is_command_message(",vault list"))
        self.assertTrue(logic.is_command_message("  !help"))
        self.assertTrue(logic.is_command_message(",help"))
        self.assertFalse(logic.is_command_message("vault list"))
        self.assertFalse(logic.is_command_message("hello"))
        self.assertFalse(logic.is_command_message(""))
        self.assertFalse(logic.is_command_message(None))

    def test_prefix_command_names_unchanged(self):
        # `!` must not break: the same 30 prefix commands as before,
        # now reachable under `,` too.
        self.assertEqual(
            {c.name for c in bot.bot.commands},
            {
                "setup", "help", "vault", "journal", "find", "backup",
                "export", "letter", "letters", "datenight", "movienight",
                "lovenote", "cook", "reading", "home", "pets", "sunset",
                "verse", "dua", "outfit", "pray", "adhan", "duas",
                "names", "nikahprep", "surah", "quran", "photo-pot",
                "game-pot", "pot",
            },
        )

    def test_prefixes_resolve_to_the_same_help(self):
        # The help command is one command; both prefixes reach it.
        # discord.py resolves a prefix command by stripping the
        # prefix, so the command object found under "," is the same
        # one found under "!".
        self.assertIn("help", {c.name for c in bot.bot.commands})
        self.assertEqual(bot.bot.command_prefix, list(logic.COMMAND_PREFIXES))


class TestHelpPages(unittest.TestCase):
    def test_seven_pages_in_order(self):
        self.assertEqual(
            [page["key"] for page in logic.HELP_PAGES],
            ["index", "memories", "couple", "deen", "quran", "letters", "setup"],
        )

    def test_covers_every_slash_command_exactly_once(self):
        covered = logic.help_all_slash_commands()
        self.assertEqual(len(covered), len(set(covered)), "a command is listed twice")
        self.assertEqual(set(covered), slash_command_names())
        self.assertEqual(len(covered), 86)

    def test_index_lists_every_category(self):
        description = logic.help_page_description(0)
        for page in logic.HELP_PAGES[1:]:
            self.assertIn(page["menu"], description)
        self.assertIn("page 2", description)
        self.assertIn("page 7", description)

    def test_navigation_wraps_around(self):
        # Next past the last page goes back to the index; prev
        # before the index goes to the last page.
        self.assertEqual(logic.help_next_index(6), 0)
        self.assertEqual(logic.help_prev_index(0), 6)
        self.assertEqual(logic.help_next_index(0), 1)
        self.assertEqual(logic.help_prev_index(3), 2)
        self.assertEqual(logic.help_page(7)["key"], "index")
        self.assertEqual(logic.help_page(-1)["key"], "setup")

    def test_category_jump_goes_to_the_right_page(self):
        self.assertEqual(logic.help_index_for_key("index"), 0)
        self.assertEqual(logic.help_index_for_key("memories"), 1)
        self.assertEqual(logic.help_index_for_key("couple"), 2)
        self.assertEqual(logic.help_index_for_key("deen"), 3)
        self.assertEqual(logic.help_index_for_key("quran"), 4)
        self.assertEqual(logic.help_index_for_key("letters"), 5)
        self.assertEqual(logic.help_index_for_key("setup"), 6)
        self.assertIsNone(logic.help_index_for_key("nope"))

    def test_footer_roundtrip(self):
        for i in range(len(logic.HELP_PAGES)):
            footer = logic.help_footer_text(i)
            self.assertEqual(footer, f"Page {i + 1} of 7")
            self.assertEqual(logic.help_page_from_footer(footer), i)
        self.assertIsNone(logic.help_page_from_footer(None))
        self.assertIsNone(logic.help_page_from_footer("hello"))
        self.assertIsNone(logic.help_page_from_footer("Page 9 of 7"))
        self.assertIsNone(logic.help_page_from_footer("Page 1 of 9"))

    def test_every_line_shows_all_three_forms(self):
        for page in logic.HELP_PAGES[1:]:
            description = logic.help_page_description(logic.help_index_for_key(page["key"]))
            for slash, _ in page["entries"]:
                self.assertIn(f"/{slash}", description)
                self.assertIn(f"!{slash}", description)
                self.assertIn(f",{slash}", description)

    def test_deen_split_keeps_quran_separate(self):
        # Deen was too big for one page, so Quran has its own page.
        deen = logic.help_all_slash_commands()
        self.assertIn("quran verse", deen)
        quran_page = logic.HELP_PAGES[logic.help_index_for_key("quran")]
        self.assertEqual(len(quran_page["entries"]), 19)
        self.assertTrue(all(slash.startswith("quran ") for slash, _ in quran_page["entries"]))


class TestHelpButtons(unittest.TestCase):
    def test_no_global_interaction_handler(self):
        # The Wild bug: a global on_interaction handler swallowed
        # buttons it did not recognise. This bot must not have one
        # — component interactions reach their view directly.
        self.assertNotIn("on_interaction", bot.KeepsakeBot.__dict__)

    def test_help_view_is_persistent(self):
        view = bot.HelpView()
        self.assertIsNone(view.timeout)

    def test_help_view_items_are_recognised(self):
        for item in bot.HelpView().children:
            self.assertTrue(
                logic.is_recognised_button_custom_id(item.custom_id),
                item.custom_id,
            )

    def test_recognised_custom_ids(self):
        self.assertTrue(logic.is_recognised_button_custom_id("keepsake_help_prev"))
        self.assertTrue(logic.is_recognised_button_custom_id("keepsake_help_next"))
        self.assertTrue(logic.is_recognised_button_custom_id("keepsake_help_jump"))
        self.assertTrue(logic.is_recognised_button_custom_id("keepsake_open:abc-123"))
        self.assertTrue(logic.is_recognised_button_custom_id("keepsake_dua_open:abc-123"))
        self.assertFalse(logic.is_recognised_button_custom_id("wild_help:1"))
        self.assertFalse(logic.is_recognised_button_custom_id("keepsake_help_bogus"))
        self.assertFalse(logic.is_recognised_button_custom_id(""))
        self.assertFalse(logic.is_recognised_button_custom_id(None))

    def test_setup_hook_registers_help_view(self):
        # After a restart the pager only works if setup_hook
        # re-registers it. Check the registration is in the hook.
        source = inspect.getsource(bot.KeepsakeBot.setup_hook)
        self.assertIn("HelpView", source)
        self.assertIn("add_view", source)

    def test_letter_and_dua_callbacks_take_one_argument(self):
        # Regression for the LetterView / DuaView bug: discord.py
        # calls item.callback(interaction) with ONE argument, so a
        # callback written as (self, interaction, button) raised
        # TypeError at dispatch and the Open button silently failed.
        self.assertEqual(len(inspect.signature(bot.LetterView.open_letter).parameters), 2)
        self.assertEqual(len(inspect.signature(bot.DuaView.open_dua).parameters), 2)
        self.assertEqual(len(inspect.signature(bot.HelpView.go_prev).parameters), 2)
        self.assertEqual(len(inspect.signature(bot.HelpView.go_next).parameters), 2)
        self.assertEqual(len(inspect.signature(bot.HelpView.jump_to).parameters), 2)

    def test_help_embed_carries_its_page_in_the_footer(self):
        embed = bot.help_embed(3)
        self.assertEqual(embed.title, "Keepsake — Deen")
        self.assertEqual(embed.footer.text, "Page 4 of 7")
        self.assertIn("/adhan set", embed.description)


class FakeResponse:
    """Records edit_message calls, like an interaction response."""

    def __init__(self):
        self.edits = []

    async def edit_message(self, **kwargs):
        self.edits.append(kwargs)


class FakeInteraction:
    """A component interaction on a help message whose embed footer
    says which page it is on."""

    def __init__(self, footer_text, values=None):
        self.message = SimpleNamespace(
            embeds=[SimpleNamespace(footer=SimpleNamespace(text=footer_text))]
        )
        self.response = FakeResponse()
        self.data = {"values": values} if values is not None else {}
        self.user = SimpleNamespace(bot=False)


class TestHelpPager(unittest.IsolatedAsyncioTestCase):
    def _item(self, view, custom_id):
        return next(c for c in view.children if c.custom_id == custom_id)

    async def test_next_moves_one_page(self):
        view = bot.HelpView()
        inter = FakeInteraction("Page 1 of 7")
        await self._item(view, logic.HELP_NEXT_CUSTOM_ID).callback(inter)
        self.assertEqual(len(inter.response.edits), 1)
        edit = inter.response.edits[0]
        self.assertEqual(edit["embed"].footer.text, "Page 2 of 7")
        self.assertEqual(edit["embed"].title, "Keepsake — Memories")
        self.assertIsInstance(edit["view"], bot.HelpView)

    async def test_prev_moves_one_page(self):
        view = bot.HelpView()
        inter = FakeInteraction("Page 2 of 7")
        await self._item(view, logic.HELP_PREV_CUSTOM_ID).callback(inter)
        self.assertEqual(inter.response.edits[0]["embed"].footer.text, "Page 1 of 7")

    async def test_next_wraps_from_last_to_index(self):
        view = bot.HelpView()
        inter = FakeInteraction("Page 7 of 7")
        await self._item(view, logic.HELP_NEXT_CUSTOM_ID).callback(inter)
        self.assertEqual(inter.response.edits[0]["embed"].footer.text, "Page 1 of 7")

    async def test_prev_wraps_from_index_to_last(self):
        view = bot.HelpView()
        inter = FakeInteraction("Page 1 of 7")
        await self._item(view, logic.HELP_PREV_CUSTOM_ID).callback(inter)
        self.assertEqual(inter.response.edits[0]["embed"].footer.text, "Page 7 of 7")

    async def test_jump_menu_goes_to_the_right_page(self):
        view = bot.HelpView()
        inter = FakeInteraction("Page 1 of 7", values=["4"])
        await self._item(view, logic.HELP_JUMP_CUSTOM_ID).callback(inter)
        edit = inter.response.edits[0]
        self.assertEqual(edit["embed"].footer.text, "Page 5 of 7")
        self.assertEqual(edit["embed"].title, "Keepsake — Quran")

    async def test_missing_footer_starts_from_the_index(self):
        view = bot.HelpView()
        inter = FakeInteraction(None)
        await self._item(view, logic.HELP_NEXT_CUSTOM_ID).callback(inter)
        self.assertEqual(inter.response.edits[0]["embed"].footer.text, "Page 2 of 7")

    async def test_letter_open_button_works_with_one_argument(self):
        # The old two-argument callback raised TypeError when
        # discord.py dispatched it. With the fix, a tap on Open for
        # a letter that is gone answers with a message, not an error.
        view = bot.LetterView("no-such-letter")
        inter = FakeInteraction("Page 1 of 7")

        sent = {}

        async def send_message(**kwargs):
            sent.update(kwargs)

        inter.response.send_message = send_message
        button = view.children[0]
        await button.callback(inter)
        self.assertIn("embed", sent)
        self.assertTrue(sent["ephemeral"])


if __name__ == "__main__":
    unittest.main()
