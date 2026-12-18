from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

import discord
from discord import app_commands

from statistics_commands import (parse_options, show_statistics, register_statistics_command, csv_cell,
                                 paginate, table)


class StatisticsTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.message = SimpleNamespace(author=SimpleNamespace(id=123),
            guild=SimpleNamespace(id=456, me=object(), get_member=Mock(return_value=SimpleNamespace(display_name='Tester')),
                                  get_channel_or_thread=Mock(return_value=object())),
            channel=SimpleNamespace(id=789, send=AsyncMock(), permissions_for=Mock(return_value=SimpleNamespace(attach_files=True))))
        self.store = Mock()

    def test_filters_and_aliases(self):
        options = parse_options('faces hqroll me week type:dew here', self.message,
                                now=datetime(2026, 10, 13, 12, tzinfo=timezone.utc))
        self.assertEqual(options['view'], 'game')
        self.assertEqual(options['game'], 'hqdice')
        self.assertEqual(options['dice_type'], 'gen24')
        self.assertEqual(options['user'], 123)
        self.assertEqual(options['channel'], 789)
        self.assertEqual(options['since'], datetime(2026, 10, 6, 12))
        self.assertEqual(options['period'], 'Last 7 days')
        self.assertEqual(parse_options('', self.message)['view'], 'overview')
        self.assertEqual(parse_options('hqroll', self.message)['view'], 'game')
        self.assertEqual(parse_options('me', self.message)['view'], 'player')
        self.assertEqual(parse_options('leaderboard', self.message)['view'], 'top')
        self.assertEqual(parse_options('daily', self.message)['view'], 'activity')

    def test_short_game_names_bare_types_and_dates(self):
        options = parse_options('white hq 2026-10', self.message)
        self.assertEqual((options['game'], options['dice_type']), ('hqdice', 'white'))
        self.assertEqual((options['since'], options['until']), (datetime(2026, 10, 1), datetime(2026, 11, 1)))
        self.assertEqual(options['period'], 'October 2026')
        options = parse_options('top 2026-10-01..2026-10-31', self.message)
        self.assertEqual(options['until'], datetime(2026, 11, 1))
        self.assertEqual(options['period'], 'Oct 1 – Oct 31, 2026')
        options = parse_options('roll d20 since:2026-10-01 until:2026-10-31', self.message)
        self.assertEqual((options['game'], options['dice_type']), ('standard', 'd20'))
        self.assertEqual(options['period'], 'Oct 1 – Oct 31, 2026')
        options = parse_options('activity', self.message, now=datetime(2026, 10, 13, 12, tzinfo=timezone.utc))
        self.assertEqual(options['since'], datetime(2026, 9, 30))

    def test_invalid_filters(self):
        for text in ['faces recent', 'hqroll doomroll', 'week month', '0d',
                     'since:bad', 'since:2026-10-13 until:2026-10-01', 'week 2026-10',
                     'type:white', 'white', 'roll type:purple', 'hqroll type:unknown', '"unterminated',
                     'hqroll me me', 'unknown-filter', 'game', '2026-13']:
            with self.subTest(text=text), self.assertRaises(ValueError):
                parse_options(text, self.message)

    def test_unknown_words_suggest_and_never_mention(self):
        with self.assertRaisesRegex(ValueError, 'Did you mean `hqroll`'):
            parse_options('hqrol', self.message)
        with self.assertRaises(ValueError) as caught:
            parse_options('@everyone', self.message)
        self.assertNotIn('@everyone', str(caught.exception))

    async def test_overview_and_help(self):
        with patch('statistics_commands.StatisticsStore.query', return_value=((3, 6, 1, None, None), [('hqdice', 3, 6)])):
            await show_statistics(self.message, '', self.store)
        embed = self.message.channel.send.call_args.kwargs['embed']
        self.assertIn('HeroQuest', embed.description)
        self.assertIn('3 rolls', embed.description)
        self.assertIn('`!stats hq`', embed.description)
        self.assertNotIn('?', embed.title + embed.description + embed.footer.text)
        await show_statistics(self.message, 'help', self.store)
        self.assertIn('help', self.message.channel.send.call_args.kwargs['embed'].title)
        self.assertNotIn('?', self.message.channel.send.call_args.kwargs['embed'].description)

    async def test_leaderboard_fetches_current_name_without_showing_user_id(self):
        user_id = 987654321012345678
        self.message.guild.get_member.return_value = None
        self.message.guild.fetch_member = AsyncMock(return_value=SimpleNamespace(display_name='Current Nickname'))
        with patch('statistics_commands.StatisticsStore.query', return_value=(
                (3, 6, 1, None, None), ([(user_id, 3, 6)], (4, 1, 2, 5)))):
            await show_statistics(self.message, 'leaderboard', self.store)
        self.message.guild.fetch_member.assert_awaited_once_with(user_id)
        text = self.message.channel.send.call_args.kwargs['embed'].description
        self.assertIn('Current Nickname', text)
        self.assertIn('You: #4', text)
        self.assertNotIn(str(user_id), text)

    async def test_player_card(self):
        last = datetime(2026, 10, 13)
        with patch('statistics_commands.StatisticsStore.query', return_value=(
                (4, 10, 1, last, last), ([('hqdice', 3, 8), ('standard', 1, 2)], (2, 4, 10, 7)))):
            await show_statistics(self.message, 'me', self.store)
        embed = self.message.channel.send.call_args.kwargs['embed']
        self.assertEqual(embed.title, 'Tester')
        self.assertIn('#2 of 7 players', embed.description)
        self.assertIn('Favorite: **HeroQuest** (75%)', embed.description)

    async def test_recent_groups_dice_and_export_use_names_instead_of_user_ids(self):
        user_id = 987654321012345678
        self.message.author.id = user_id
        self.message.guild.get_member.return_value = None
        self.message.guild.fetch_member = AsyncMock(return_value=SimpleNamespace(display_name='Current Name'))
        rows = [(1, datetime(2026, 10, 13), user_id, 789, 'standard', 2, 0, 'd6', '4', '{"value":4}'),
                (1, datetime(2026, 10, 13), user_id, 789, 'standard', 2, 1, 'd6', '5', '{"value":5}')]
        with patch('statistics_commands.StatisticsStore.query', return_value=((1, 2, 1, None, None), rows)):
            await show_statistics(self.message, 'recent me', self.store)
        embed = self.message.channel.send.call_args.kwargs['embed']
        self.assertIn('Current Name', embed.description)
        self.assertIn('2d6+2 → **4, 5** = **11**', embed.description)
        self.assertNotIn(str(user_id), embed.description + embed.footer.text)
        exports = []
        async def capture(*args, **kwargs):
            if 'file' in kwargs:
                exports.append(kwargs['file'].fp.read().decode('utf-8-sig'))
        self.message.channel.send.side_effect = capture
        with patch('statistics_commands.StatisticsStore.query', return_value=((1, 2, 1, None, None), rows)):
            await show_statistics(self.message, 'export me', self.store)
        self.assertIn('player_name', exports[0])
        self.assertIn('Current Name', exports[0])
        self.assertNotIn(str(user_id), exports[0])
        self.assertNotIn('user_id', exports[0])

    async def test_activity_fills_quiet_days(self):
        today = datetime.now(timezone.utc).date()
        with patch('statistics_commands.StatisticsStore.query', return_value=(
                (5, 9, 1, None, None), [(today, 4, 8), (today - timedelta(days=3), 1, 1)])):
            await show_statistics(self.message, 'activity', self.store)
        text = self.message.channel.send.call_args.kwargs['embed'].description
        self.assertIn('Last 14 days (UTC)', text)
        self.assertIn('busiest', text)
        chart = text[text.index('```') + 4:text.rindex('```')].strip().splitlines()
        self.assertEqual(len(chart), 14)
        self.assertTrue(chart[1].endswith(' 0'))

    async def test_game_card_combines_faces_odds_and_totals(self):
        groups = [('hqdice', 'white', 'skull.png', '{"skulls":1}', 3)]
        expected = {('hqdice', 'white', 'skull.png'): 1.5,
                    ('hqdice', 'white', 'whiteshield.png'): 1.0,
                    ('hqdice', 'white', 'blackshield.png'): 0.5}
        with patch('statistics_commands.StatisticsStore.query', return_value=((1, 3, 1, None, None), (groups, expected))):
            await show_statistics(self.message, 'hqroll', self.store)
        embed = self.message.channel.send.call_args.kwargs['embed']
        self.assertEqual(embed.title, 'HeroQuest')
        self.assertRegex(embed.description, r'Skull +3 +100.0% +50.0%')
        self.assertRegex(embed.description, r'White shield +0 +0.0% +33.3%')
        self.assertRegex(embed.description, r'Skulls +3 +3.00')

    async def test_variants_combine_faces_and_weight_expected_frequencies(self):
        groups = [('hqdice', 'white', 'skull.png', '{"skulls":1}', 3),
                  ('hqdice', 'black', 'skull-black.png', '{"skulls":1}', 5),
                  ('hqdice', 'black', 'blackshield-black.png', '{"black_shields":1}', 2),
                  ('hqdice', 'orange', 'doubleskull-orange.png', '{"skulls":2}', 2)]
        expected = {('hqdice', 'white', 'skull.png'): 1.5,
                    ('hqdice', 'black', 'skull-black.png'): 3.5,
                    ('hqdice', 'black', 'blackshield-black.png'): 3.5,
                    ('hqdice', 'orange', 'doubleskull-orange.png'): 3.5}
        with patch('statistics_commands.StatisticsStore.query', return_value=(
                (2, 12, 1, None, None), (groups, expected))):
            await show_statistics(self.message, 'compare hqroll', self.store)
        text = self.message.channel.send.call_args.kwargs['embed'].description
        self.assertRegex(text, r'Skull +8 +66.7% +41.7%')
        self.assertRegex(text, r'Double skull +2 +16.7%')
        self.assertNotIn('Skull black', text)
        with patch('statistics_commands.StatisticsStore.query', return_value=(
                (1, 7, 1, None, None), (groups[1:3], {}))):
            await show_statistics(self.message, 'hqroll black', self.store)
        text = self.message.channel.send.call_args.kwargs['embed'].description
        self.assertIn('Black dice', text)
        self.assertRegex(text, r'Skull +5 +71.4%')
        self.assertRegex(text, r'Black shield +2 +28.6%')

    async def test_no_data_and_database_outage_are_clear(self):
        with patch('statistics_commands.StatisticsStore.query', return_value=((0, 0, 0, None, None), [])):
            await show_statistics(self.message, 'hqroll', self.store)
        self.assertIn('No rolls found', self.message.channel.send.call_args.kwargs['embed'].title)
        with patch('statistics_commands.StatisticsStore.query', side_effect=RuntimeError('Offline')):
            with self.assertLogs(level='ERROR'):
                await show_statistics(self.message, 'hqroll', self.store)
        self.assertIn('temporarily unavailable', self.message.channel.send.call_args.args[0])

    def test_long_tables_split_without_breaking_code_blocks(self):
        rows = table([(f'row{i}', 'x' * 30, str(i)) for i in range(200)], ('A', 'B', 'C'))
        pages = paginate(['intro', rows, 'outro'], 1800)
        self.assertGreater(len(pages), 1)
        for page in pages:
            self.assertEqual(page.count('```') % 2, 0)
            self.assertLessEqual(len(page), 1800)
        self.assertTrue(pages[1].startswith('```\nA '))

    def test_csv_formula_protection(self):
        self.assertEqual(csv_cell('=SUM(A1)'), "'=SUM(A1)")
        self.assertEqual(csv_cell('skull.png'), 'skull.png')

    async def test_private_slash_statistics(self):
        client = discord.Client(intents=discord.Intents.default())
        tree = app_commands.CommandTree(client)
        register_statistics_command(tree, self.store)
        interaction = SimpleNamespace(guild=self.message.guild, guild_id=456, user=self.message.author,
            channel=self.message.channel, channel_id=789,
            response=SimpleNamespace(defer=AsyncMock()), followup=SimpleNamespace(send=AsyncMock()))
        with patch('statistics_commands.StatisticsStore.query', return_value=((0, 0, 0, None, None), [])):
            await tree.get_command('stats').callback(interaction, private=True)
        interaction.response.defer.assert_awaited_once_with(ephemeral=True)
        self.assertTrue(interaction.followup.send.call_args.kwargs['ephemeral'])
        # The real followup.send raises TypeError on view=None; single-page reports must omit it.
        self.assertNotIn(None, interaction.followup.send.call_args.kwargs.values())

    async def test_slash_autocomplete(self):
        client = discord.Client(intents=discord.Intents.default())
        tree = app_commands.CommandTree(client)
        register_statistics_command(tree, self.store)
        command = tree.get_command('stats')
        interaction = SimpleNamespace(namespace=SimpleNamespace(game='hq'))
        games = await command._params['game'].autocomplete(interaction, 'hero')
        self.assertIn('hq', [choice.value for choice in games])
        kinds = await command._params['dice_type'].autocomplete(interaction, 'wh')
        self.assertEqual([choice.value for choice in kinds], ['white'])
