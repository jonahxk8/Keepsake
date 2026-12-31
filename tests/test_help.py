"""Offline tests for Keepsake's `,` prefix and paged help — no
Discord, no token needed.

Two things are covered here:

1. Prefixes: only `,` works as a prefix now — `!` is not a
   prefix any more, and a message starting with `!` is ordinary
   text. The on_message guards that keep commands out of the dua
   list / reading lines / pot replies must treat only `,` as a
   command. Prefix commands are case-insensitive, so `,Quran`
   works just like `,quran`.

2. Paged help, redesigned: /help (and ,help) opens on
   the category list — the index has NO Prev / Next, only the
   category select. Pick a category and it has Prev / Next to
   flip through that category's pages, 10 commands per page,
   wrapping inside the category. The footer carries where it is
   ("Memories — page 1 of 2" / "All categories"), so the pager
   is persistent and stateless and keeps working after a restart.
   Each help shows only the form it was opened with: ,help shows
   only `,` commands, no `/` or `!` anywhere. In ,help, Setup &
   help is only shown to the server owner — anyone else does not
   see it at all.

   The buttons must be recognised: in Wild, a global interaction
   handler swallowed buttons it did not know, and they answered
   "That button isn't available anymore". This bot has no global
   handler at all, and every custom_id is on the recognised list
   in logic.is_recognised_button_custom_id.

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
os.environ["KEEPSAKE_SEED_LOCK"] = "off"  # fake users in tests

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
    def test_only_comma_prefix_listed(self):
        # Only `,` is a prefix now — `!` is not one any more.
        self.assertEqual(logic.COMMAND_PREFIXES, (",",))

    def test_bot_uses_only_comma_prefix(self):
        self.assertEqual(bot.bot.command_prefix, [","])

    def test_is_command_message(self):
        self.assertTrue(logic.is_command_message(",vault list"))
        self.assertTrue(logic.is_command_message("  ,help"))
        self.assertTrue(logic.is_command_message(",help"))
        # A `!` message is ordinary text now, not a command.
        self.assertFalse(logic.is_command_message("!vault list"))
        self.assertFalse(logic.is_command_message("!help"))
        self.assertFalse(logic.is_command_message("vault list"))
        self.assertFalse(logic.is_command_message("hello"))
        self.assertFalse(logic.is_command_message(""))
        self.assertFalse(logic.is_command_message(None))

    def test_prefix_command_names_unchanged(self):
        # The original 30 prefix commands plus the v10 additions,
        # all reachable under `,` only.
        self.assertEqual(
            {c.name for c in bot.bot.commands},
            {
                "setup", "help", "vault", "journal", "find", "backup",
                "export", "letter", "letters", "datenight", "movienight",
                "lovenote", "cook", "reading", "home", "pets", "sunset",
                "verse", "dua", "outfit", "pray", "adhan", "duas",
                "names", "nikahprep", "surah", "quran", "photo-pot",
                "game-pot", "pot", "search", "timeline",
                "stats", "tag", "relate", "anniversary", "health", "forget",
                "onboard", "remind", "lock", "repair", "daily",
                "posts", "checkin", "goal", "hadith", "ask", "adhkar",
            },
        )

    def test_prefixes_resolve_to_the_same_help(self):
        # The help command is one command, reached under `,`.
        self.assertIn("help", {c.name for c in bot.bot.commands})
        self.assertEqual(bot.bot.command_prefix, list(logic.COMMAND_PREFIXES))

    def test_prefix_commands_are_case_insensitive(self):
        # ,Quran join failed live because command names were
        # case-sensitive. With case_insensitive=True, any case
        # resolves to the same command — for every prefix command,
        # not just quran.
        self.assertTrue(bot.bot.case_insensitive)
        for typed in ("Quran", "QURAN", "quran", "VAULT", "Vault", "Help", "HELP"):
            self.assertIsNotNone(
                bot.bot.get_command(typed),
                f"{typed!r} did not resolve to a command",
            )
        self.assertIs(bot.bot.get_command("Quran"), bot.bot.get_command("quran"))
        self.assertIs(bot.bot.get_command("VAULT"), bot.bot.get_command("vault"))


class TestHelpCategories(unittest.TestCase):
    def test_six_categories_in_order(self):
        # The index is not a category — it is the category list
        # itself, rendered separately by help_render_index.
        self.assertEqual(
            [cat["key"] for cat in logic.HELP_CATEGORIES],
            ["memories", "couple", "deen", "quran", "letters", "setup"],
        )

    def test_covers_every_slash_command_exactly_once(self):
        covered = logic.help_all_slash_commands()
        self.assertEqual(len(covered), len(set(covered)), "a command is listed twice")
        self.assertEqual(set(covered), slash_command_names())
        self.assertEqual(len(covered), 124)

    def test_ten_per_page_and_big_categories_split(self):
        # No page holds more than 10 commands; big categories
        # split across several pages of 10.
        for cat in logic.HELP_CATEGORIES:
            total = logic.help_category_page_total(cat)
            self.assertGreaterEqual(total, 1)
            for page in range(total):
                entries = logic.help_category_page_entries(cat, page)
                self.assertLessEqual(len(entries), 10)
        self.assertEqual(logic.help_category_page_total(logic.help_category("memories")), 3)
        self.assertEqual(logic.help_category_page_total(logic.help_category("couple")), 3)
        self.assertEqual(logic.help_category_page_total(logic.help_category("deen")), 3)
        self.assertEqual(logic.help_category_page_total(logic.help_category("quran")), 3)
        self.assertEqual(logic.help_category_page_total(logic.help_category("letters")), 1)
        self.assertEqual(logic.help_category_page_total(logic.help_category("setup")), 1)
        # Every entry appears on exactly one page.
        for cat in logic.HELP_CATEGORIES:
            seen = []
            for page in range(logic.help_category_page_total(cat)):
                seen.extend(logic.help_category_page_entries(cat, page))
            self.assertEqual(len(seen), len(cat["entries"]))
            self.assertEqual(set(seen), set(cat["entries"]))

    def test_index_lists_every_category(self):
        title, description = logic.help_render_index(",", True)
        self.assertEqual(title, "Keepsake — help")
        for cat in logic.HELP_CATEGORIES:
            self.assertIn(cat["menu"], description)
        self.assertIn("Pick a category.", description)
        # And the index shows the page count, so the split is visible.
        self.assertIn("Memories — 3 pages", description)
        self.assertIn("Quran — 3 pages", description)

    def test_setup_hidden_for_non_owner_in_comma_help(self):
        # The Setup & help category and the ,setup line must not
        # appear at all when the invoker is not the server owner.
        self.assertEqual(
            [cat["key"] for cat in logic.help_visible_categories(False)],
            ["memories", "couple", "deen", "quran", "letters"],
        )
        _title, description = logic.help_render_index(",", False)
        self.assertNotIn("Setup", description)
        self.assertNotIn("setup", description)
        self.assertIsNone(logic.help_render_category(",", "setup", 0, False))

    def test_setup_shown_for_owner(self):
        self.assertEqual(
            [cat["key"] for cat in logic.help_visible_categories(True)][-1],
            "setup",
        )
        _title, description = logic.help_render_index(",", True)
        self.assertIn("Setup & help", description)
        rendered = logic.help_render_category(",", "setup", 0, True)
        self.assertIsNotNone(rendered)
        self.assertIn(",setup", rendered[1])
        self.assertIn(",help", rendered[1])

    def test_comma_help_contains_no_slash_or_bang(self):
        # In ,help, no mention of / or ! anywhere — not in the
        # index, not in any category page, not in a footer.
        for cat in logic.HELP_CATEGORIES:
            for page in range(logic.help_category_page_total(cat)):
                rendered = logic.help_render_category(",", cat["key"], page, True)
                self.assertIsNotNone(rendered)
                title, description = rendered
                footer = logic.help_footer_category(cat, page)
                self.assertNotIn("/", title + description + footer, cat["key"])
                self.assertNotIn("!", title + description + footer, cat["key"])
        title, description = logic.help_render_index(",", True)
        self.assertNotIn("/", title + description + logic.help_footer_index())
        self.assertNotIn("!", title + description + logic.help_footer_index())

    def test_prefix_aware_forms(self):
        # Each flavour shows only its own form, on every line.
        for flavour, prefix in logic.HELP_FLAVOURS.items():
            for cat in logic.HELP_CATEGORIES:
                rendered = logic.help_render_category(prefix, cat["key"], 0, True)
                self.assertIsNotNone(rendered)
                _title, description = rendered
                for line in description.split("\n"):
                    self.assertTrue(
                        line.startswith(prefix),
                        f"{flavour} line does not start with {prefix!r}: {line!r}",
                    )
        # Slash help never mentions the comma form.
        _t, desc = logic.help_render_category("/", "memories", 0, True)
        self.assertNotIn(",vault", desc)
        # And there are only two flavours now — no "bang".
        self.assertEqual(set(logic.HELP_FLAVOURS), {"slash", "comma"})

    def test_navigation_wraps_within_category(self):
        # Next past the last page of a category wraps to its first
        # page; Prev before the first wraps to its last. It never
        # leaves the category.
        self.assertEqual(logic.help_next_page("memories", 2), 0)
        self.assertEqual(logic.help_prev_page("memories", 0), 2)
        self.assertEqual(logic.help_next_page("quran", 2), 0)
        self.assertEqual(logic.help_prev_page("quran", 0), 2)
        self.assertEqual(logic.help_next_page("letters", 0), 0)
        self.assertEqual(logic.help_prev_page("letters", 0), 0)
        self.assertEqual(logic.help_next_page("nope", 0), 0)
        self.assertEqual(logic.help_prev_page("nope", 0), 0)

    def test_footer_roundtrip(self):
        self.assertEqual(logic.help_footer_index(), "All categories")
        self.assertEqual(logic.help_parse_footer("All categories"), ("index", 0))
        for cat in logic.HELP_CATEGORIES:
            for page in range(logic.help_category_page_total(cat)):
                footer = logic.help_footer_category(cat, page)
                self.assertEqual(
                    footer,
                    f"{cat['menu']} — page {page + 1} of {logic.help_category_page_total(cat)}",
                )
                self.assertEqual(logic.help_parse_footer(footer), (cat["key"], page))
        self.assertIsNone(logic.help_parse_footer(None))
        self.assertIsNone(logic.help_parse_footer("hello"))
        self.assertIsNone(logic.help_parse_footer("Memories — page 9 of 2"))
        # A stale total from an older version still parses (page kept).
        self.assertEqual(logic.help_parse_footer("Memories — page 1 of 9"), ("memories", 0))
        self.assertIsNone(logic.help_parse_footer("Nope — page 1 of 1"))

    def test_quran_category_has_the_voice_commands(self):
        quran = logic.help_category("quran")
        slash = [entry[0] for entry in quran["entries"]]
        self.assertIn("quran join", slash)
        self.assertIn("quran recite", slash)
        self.assertIn("quran stop", slash)
        self.assertIn("quran leave", slash)


class TestHelpButtons(unittest.TestCase):
    def test_no_global_interaction_handler(self):
        # The Wild bug: a global on_interaction handler swallowed
        # buttons it did not recognise. This bot must not have one
        # — component interactions reach their view directly.
        self.assertNotIn("on_interaction", bot.KeepsakeBot.__dict__)

    def test_help_view_is_persistent(self):
        view = bot.HelpView()
        self.assertIsNone(view.timeout)

    def test_index_view_has_no_prev_or_next(self):
        # The first view is only the category select.
        view = bot.HelpView("comma", with_nav=False)
        buttons = [c for c in view.children if isinstance(c, discord.ui.Button)]
        self.assertEqual(buttons, [])
        selects = [c for c in view.children if isinstance(c, discord.ui.Select)]
        self.assertEqual(len(selects), 1)

    def test_category_view_has_prev_next_and_select(self):
        view = bot.HelpView("comma", with_nav=True)
        buttons = [c for c in view.children if isinstance(c, discord.ui.Button)]
        self.assertEqual(len(buttons), 2)
        self.assertEqual(
            {b.custom_id for b in buttons},
            {"keepsake_help_prev:comma", "keepsake_help_next:comma"},
        )
        selects = [c for c in view.children if isinstance(c, discord.ui.Select)]
        self.assertEqual(len(selects), 1)
        self.assertEqual(selects[0].custom_id, "keepsake_help_jump:comma")

    def test_flavour_is_baked_into_custom_ids(self):
        for flavour in logic.HELP_FLAVOURS:
            view = bot.HelpView(flavour, with_nav=True)
            for item in view.children:
                self.assertTrue(item.custom_id.endswith(f":{flavour}"), item.custom_id)
                self.assertTrue(
                    logic.is_recognised_button_custom_id(item.custom_id),
                    item.custom_id,
                )

    def test_help_view_items_are_recognised(self):
        for flavour in logic.HELP_FLAVOURS:
            for with_nav in (False, True):
                for item in bot.HelpView(flavour, with_nav=with_nav).children:
                    self.assertTrue(
                        logic.is_recognised_button_custom_id(item.custom_id),
                        item.custom_id,
                    )

    def test_recognised_custom_ids(self):
        self.assertTrue(logic.is_recognised_button_custom_id("keepsake_help_prev"))
        self.assertTrue(logic.is_recognised_button_custom_id("keepsake_help_next"))
        self.assertTrue(logic.is_recognised_button_custom_id("keepsake_help_jump"))
        self.assertTrue(logic.is_recognised_button_custom_id("keepsake_help_prev:comma"))
        self.assertTrue(logic.is_recognised_button_custom_id("keepsake_help_next:slash"))
        # The old "bang" flavour is gone — its ids are not
        # recognised any more.
        self.assertFalse(logic.is_recognised_button_custom_id("keepsake_help_jump:bang"))
        self.assertFalse(logic.is_recognised_button_custom_id("keepsake_help_next:bang"))
        self.assertTrue(logic.is_recognised_button_custom_id("keepsake_open:abc-123"))
        self.assertTrue(logic.is_recognised_button_custom_id("keepsake_dua_open:abc-123"))
        self.assertFalse(logic.is_recognised_button_custom_id("wild_help:1"))
        self.assertFalse(logic.is_recognised_button_custom_id("keepsake_help_bogus"))
        self.assertFalse(logic.is_recognised_button_custom_id("keepsake_help_next:weird"))
        self.assertFalse(logic.is_recognised_button_custom_id(""))
        self.assertFalse(logic.is_recognised_button_custom_id(None))

    def test_setup_hook_registers_help_view_per_flavour(self):
        # After a restart the pager only works if setup_hook
        # re-registers it — one nav view per flavour, so the index
        # view (which shares the jump custom_id) is covered too.
        source = inspect.getsource(bot.KeepsakeBot.setup_hook)
        self.assertIn("HelpView", source)
        self.assertIn("add_view", source)
        self.assertIn("HELP_FLAVOURS", source)

    def test_letter_and_dua_callbacks_take_one_argument(self):
        # Regression for the LetterView / DuaView bug: discord.py
        # calls item.callback(interaction) with ONE argument, so a
        # callback written as (self, interaction, button) raised
        # TypeError at dispatch time and the button silently failed.
        self.assertEqual(len(inspect.signature(bot.LetterView.open_letter).parameters), 2)
        self.assertEqual(len(inspect.signature(bot.DuaView.open_dua).parameters), 2)
        self.assertEqual(len(inspect.signature(bot.HelpView.go_prev).parameters), 2)
        self.assertEqual(len(inspect.signature(bot.HelpView.go_next).parameters), 2)
        self.assertEqual(len(inspect.signature(bot.HelpView.jump_to).parameters), 2)

    def test_help_embed_carries_its_page_in_the_footer(self):
        embed = bot.help_embed("slash", "deen", 0, True)
        self.assertEqual(embed.title, "Keepsake — Deen")
        self.assertEqual(embed.footer.text, "Deen — page 1 of 3")
        self.assertIn("/verse add", embed.description)
        # Adhan is on the third page of Deen (goals added in v10.3).
        embed2 = bot.help_embed("slash", "deen", 2, True)
        self.assertEqual(embed2.footer.text, "Deen — page 3 of 3")
        self.assertIn("/adhan set", embed2.description)

    def test_help_embed_index_has_no_navigation(self):
        embed = bot.help_embed("comma", "index", 0, False)
        self.assertEqual(embed.footer.text, "All categories")
        self.assertNotIn("/", embed.description)
        self.assertNotIn("!", embed.description)
        self.assertNotIn("Setup", embed.description)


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
    """A component interaction on a help message whose embed footer
    says which category and page it is on."""

    def __init__(self, footer_text, values=None, flavour="comma", user_id=111, owner_id=999):
        self.message = SimpleNamespace(
            embeds=[SimpleNamespace(footer=SimpleNamespace(text=footer_text))]
        )
        self.response = FakeResponse()
        self.data = {"values": values} if values is not None else {}
        self.user = SimpleNamespace(bot=False, id=user_id)
        self.guild = SimpleNamespace(owner_id=owner_id)
        self.flavour = flavour


class TestHelpPager(unittest.IsolatedAsyncioTestCase):
    def _item(self, view, custom_id):
        return next(c for c in view.children if c.custom_id == custom_id)

    async def test_next_moves_one_page_within_category(self):
        view = bot.HelpView("comma", with_nav=True)
        inter = FakeInteraction("Memories — page 1 of 2")
        await self._item(view, "keepsake_help_next:comma").callback(inter)
        self.assertEqual(len(inter.response.edits), 1)
        edit = inter.response.edits[0]
        self.assertEqual(edit["embed"].footer.text, "Memories — page 2 of 3")
        self.assertEqual(edit["embed"].title, "Keepsake — Memories")
        self.assertIsInstance(edit["view"], bot.HelpView)

    async def test_next_wraps_within_category(self):
        view = bot.HelpView("comma", with_nav=True)
        inter = FakeInteraction("Memories — page 3 of 3")
        await self._item(view, "keepsake_help_next:comma").callback(inter)
        self.assertEqual(inter.response.edits[0]["embed"].footer.text, "Memories — page 1 of 3")

    async def test_prev_wraps_within_category(self):
        view = bot.HelpView("comma", with_nav=True)
        inter = FakeInteraction("Memories — page 1 of 2")
        await self._item(view, "keepsake_help_prev:comma").callback(inter)
        self.assertEqual(inter.response.edits[0]["embed"].footer.text, "Memories — page 3 of 3")

    async def test_next_on_index_does_nothing(self):
        # The index has no Prev / Next; a stray nav tap on it is
        # ignored instead of jumping somewhere unexpected.
        view = bot.HelpView("comma", with_nav=True)
        inter = FakeInteraction("All categories")
        await view.go_next(inter)
        self.assertEqual(inter.response.edits, [])

    async def test_jump_menu_goes_to_the_right_category(self):
        view = bot.HelpView("comma", with_nav=False)
        inter = FakeInteraction("All categories", values=["quran"])
        await self._item(view, "keepsake_help_jump:comma").callback(inter)
        edit = inter.response.edits[0]
        self.assertEqual(edit["embed"].footer.text, "Quran — page 1 of 3")
        self.assertEqual(edit["embed"].title, "Keepsake — Quran")
        # The category view that replaces it has Prev / Next.
        new_view = edit["view"]
        self.assertEqual(
            {c.custom_id for c in new_view.children if isinstance(c, discord.ui.Button)},
            {"keepsake_help_prev:comma", "keepsake_help_next:comma"},
        )

    async def test_jump_back_to_index(self):
        view = bot.HelpView("comma", with_nav=True)
        inter = FakeInteraction("Memories — page 2 of 3", values=["index"])
        await self._item(view, "keepsake_help_jump:comma").callback(inter)
        edit = inter.response.edits[0]
        self.assertEqual(edit["embed"].footer.text, "All categories")
        # Back on the index: no Prev / Next again.
        new_view = edit["view"]
        self.assertEqual(
            [c for c in new_view.children if isinstance(c, discord.ui.Button)], []
        )

    async def test_missing_footer_starts_from_the_index(self):
        view = bot.HelpView("comma", with_nav=False)
        inter = FakeInteraction(None, values=["memories"])
        await self._item(view, "keepsake_help_jump:comma").callback(inter)
        self.assertEqual(inter.response.edits[0]["embed"].footer.text, "Memories — page 1 of 3")

    async def test_setup_jump_refused_for_non_owner_in_comma_help(self):
        view = bot.HelpView("comma", with_nav=False)
        inter = FakeInteraction("All categories", values=["setup"], user_id=111, owner_id=999)
        await self._item(view, "keepsake_help_jump:comma").callback(inter)
        self.assertEqual(inter.response.edits, [])
        self.assertEqual(len(inter.response.sent), 1)
        self.assertTrue(inter.response.sent[0]["ephemeral"])
        self.assertIn(
            "Setup is only shown to the server owner.",
            inter.response.sent[0]["embed"].description,
        )

    async def test_setup_jump_allowed_for_owner_in_comma_help(self):
        view = bot.HelpView("comma", with_nav=False)
        inter = FakeInteraction("All categories", values=["setup"], user_id=999, owner_id=999)
        await self._item(view, "keepsake_help_jump:comma").callback(inter)
        edit = inter.response.edits[0]
        self.assertEqual(edit["embed"].footer.text, "Setup & help — page 1 of 1")
        self.assertIn(",setup", edit["embed"].description)

    async def test_comma_pager_shows_only_comma_commands(self):
        view = bot.HelpView("comma", with_nav=True)
        inter = FakeInteraction("Memories — page 1 of 2")
        await self._item(view, "keepsake_help_next:comma").callback(inter)
        embed = inter.response.edits[0]["embed"]
        text = embed.title + embed.description + embed.footer.text
        self.assertNotIn("/", text)
        self.assertNotIn("!", text)

    async def test_letter_open_button_works_with_one_argument(self):
        # The old two-argument callback raised TypeError when
        # discord.py dispatched it. With the fix, a tap on Open for
        # a letter that is gone answers with a message, not an error.
        view = bot.LetterView("no-such-letter")
        inter = FakeInteraction("All categories")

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
