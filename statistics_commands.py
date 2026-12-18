"""Friendly statistics views, filters, pagination, and CSV export."""
import asyncio
from collections import Counter, defaultdict
import csv
from datetime import datetime, timedelta, timezone
import difflib
import io
import json
import logging
import re
import shlex

import discord

from boardgamedice import dice_sets, normalize_dice_type, resolve_game
from statistics_store import StatisticsStore

# Older view names stay as aliases so existing habits keep working.
VIEWS = {'overview': 'overview', 'game': 'game', 'summary': 'game', 'faces': 'game',
         'values': 'game', 'compare': 'game', 'player': 'player', 'top': 'top',
         'leaderboard': 'top', 'recent': 'recent', 'log': 'recent', 'activity': 'activity',
         'daily': 'activity', 'export': 'export'}
STANDARD = ('roll', 'dice', 'standard')
STANDARD_TYPES = ['d4', 'd6', 'd8', 'd10', 'd12', 'd20', 'd100']
DURATIONS = ('today', 'week', 'month', 'all')
TITLES = {'overview': 'Server dice stats', 'top': 'Top rollers', 'recent': 'Recent rolls',
          'activity': 'Activity'}
MEDALS = ['\N{FIRST PLACE MEDAL}', '\N{SECOND PLACE MEDAL}', '\N{THIRD PLACE MEDAL}']
# Words peeled off run-together face names, so whiteshield reads as White shield.
FACE_WORDS = ('double', 'triple', 'white', 'black', 'red', 'blue', 'green', 'grey', 'gray',
              'yellow', 'orange', 'purple', 'pink', 'brown', 'gold', 'clear')
PAGE_SIZE = 3300


def short_command(game):
    if game == 'standard':
        return 'roll'
    return game[:-4] if game.endswith('dice') and find_game(game[:-4]) == game else game


def find_game(word):
    if word in STANDARD:
        return 'standard'
    return resolve_game(word) or resolve_game(word + 'dice')


def help_text():
    games = ', '.join(short_command(game) for game in dice_sets)
    return f"""**Reports**
```
!stats             server overview
!stats hq          one game: faces, odds, totals
!stats me / @name  one player
!stats top         most active players
!stats recent      latest rolls
!stats activity    rolls per day
!stats export hq   CSV download
```
**Narrow any report**
```
me  @name  #channel  here
today  week  month  30d  all
2026-10  2026-10-01..2026-10-31
white, black, ...  (dice type)
```
**Examples**
`!stats hq white me week`  `!stats top month`  `!stats recent here`

Games: {games}, roll (standard dice). Full commands like hqroll work too.
Older names still work: summary, faces, values, compare, leaderboard, daily, type:white, since: and until:.
Dates are UTC. Only rolls recorded in this server appear. Expected odds come from each roll's dice definition, and small samples vary a lot."""


def safe(text):
    return discord.utils.escape_markdown(discord.utils.escape_mentions(text))[:40]


def unknown(word, game):
    words = set(VIEWS) | set(STANDARD) | set(DURATIONS) | {'me', 'here', 'help'}
    for key, data in dice_sets.items():
        words |= {key, short_command(key), *data.get('aliases', [])}
    if game == 'standard':
        words |= set(STANDARD_TYPES)
    elif game:
        for kind, die in dice_sets[game]['diceTypes'].items():
            words |= {kind, *die.get('aliases', [])}
    match = difflib.get_close_matches(word, sorted(words), n=1, cutoff=0.75)
    if match:
        return f'I don\'t know "{safe(word)}". Did you mean `{match[0]}`?'
    return f'I don\'t know "{safe(word)}". Mention players with @ and channels with #, or see `!stats help`.'


def is_type(game, word):
    if game == 'standard':
        return re.fullmatch('d(?:[1-9][0-9]?|100)', word) is not None
    return normalize_dice_type(game, word) is not None


def day_label(day):
    return f'{day:%b} {day.day}, {day.year}'


def duration(word, now):
    if word == 'all':
        return None, None, 'All time'
    if word == 'today':
        return now.replace(hour=0, minute=0, second=0, microsecond=0), None, 'Today'
    days = {'week': 7, 'month': 30}.get(word) or int(word[:-1])
    if days < 1:
        raise ValueError('Use a positive number of days, such as `7d`.')
    return now - timedelta(days=days), None, 'Last 24 hours' if days == 1 else f'Last {days} days'


def date_range(word):
    def day(text):
        try:
            return datetime.strptime(text, '%Y-%m-%d').replace(tzinfo=timezone.utc)
        except ValueError:
            raise ValueError('Use real dates like `2026-10-01`.') from None
    if re.fullmatch(r'\d{4}-\d{2}', word):
        try:
            start = datetime.strptime(word, '%Y-%m').replace(tzinfo=timezone.utc)
        except ValueError:
            raise ValueError('Use a real month like `2026-10`.') from None
        end = (start + timedelta(days=32)).replace(day=1)
        return start, end, f'{start:%B %Y}'
    if '..' in word:
        first, last = word.split('..')
        start, end = day(first), day(last)
        if start > end:
            raise ValueError('The start date must be on or before the end date.')
        label = (f'{start:%b} {start.day} – {day_label(end)}' if start.year == end.year
                 else f'{day_label(start)} – {day_label(end)}')
        return start, end + timedelta(days=1), label
    start = day(word)
    return start, start + timedelta(days=1), day_label(start)


def parse_options(param, message, now=None):
    now = now or datetime.now(timezone.utc)
    options = dict(view=None, game=None, user=None, channel=None, dice_type=None,
                   since=None, until=None, period=None, viewer=message.author.id)
    try:
        tokens = shlex.split(param)
    except ValueError:
        raise ValueError('Close the quotation marks in that command.') from None
    pending, bounds = [], {}

    def set_once(key, value, error):
        if options[key] is not None:
            raise ValueError(error)
        options[key] = value

    def set_period(since, until, label):
        if options['period'] is not None or bounds:
            raise ValueError('Choose one date range, such as `week` or `2026-10`.')
        options.update(since=since, until=until, period=label)

    for token in tokens:
        word = token.lower()
        if word in VIEWS:
            set_once('view', VIEWS[word], 'Choose one report, such as `top` or `recent`.')
        elif find_game(word):
            set_once('game', find_game(word), 'Choose one game per report.')
        elif word == 'me' or re.fullmatch(r'<@!?[0-9]+>', word):
            set_once('user', message.author.id if word == 'me' else int(re.sub(r'[^0-9]', '', word)),
                     'Choose one player per report.')
        elif word == 'here' or re.fullmatch(r'<#[0-9]+>', word):
            channel_id = message.channel.id if word == 'here' else int(word[2:-1])
            if word != 'here' and message.guild.get_channel_or_thread(channel_id) is None:
                raise ValueError('Choose a channel in this server.')
            set_once('channel', channel_id, 'Choose one channel per report.')
        elif word in DURATIONS or re.fullmatch('[0-9]{1,4}d', word):
            set_period(*duration(word, now))
        elif re.fullmatch(r'\d{4}-\d{2}(?:-\d{2}(?:\.\.\d{4}-\d{2}-\d{2})?)?', word):
            set_period(*date_range(word))
        elif word.startswith(('since:', 'until:')):
            key, value = word.split(':', 1)
            if options['period'] is not None or key in bounds:
                raise ValueError('Choose one date range, such as `week` or `2026-10`.')
            bounds[key] = date_range(value)[0 if key == 'since' else 1] if re.fullmatch(r'\d{4}-\d{2}-\d{2}', value) else None
            if bounds[key] is None:
                raise ValueError('Use dates like `since:2026-10-01`.')
        elif word.startswith('type:'):
            if not re.fullmatch('[a-z][a-z0-9]{0,63}', word[5:]):
                raise ValueError('Choose one dice type, such as `type:white`.')
            pending.append(word[5:])
        elif re.fullmatch('[a-z][a-z0-9]{0,63}', word):
            pending.append(word)
        else:
            raise ValueError(unknown(token, options['game']))
    if bounds:
        since, until = bounds.get('since'), bounds.get('until')
        if since and until and since >= until:
            raise ValueError('The start date must be on or before the end date.')
        if since and until:
            label = date_range(f'{since:%Y-%m-%d}..{until - timedelta(days=1):%Y-%m-%d}')[2]
        else:
            label = f'Since {day_label(since)}' if since else f'Through {day_label(until - timedelta(days=1))}'
        options.update(since=since, until=until, period=label)
    game = options['game']
    for word in pending:
        if game and is_type(game, word):
            normalized = word if game == 'standard' else normalize_dice_type(game, word)
            set_once('dice_type', normalized, 'Choose one dice type per report.')
        elif not game and (is_type('standard', word) or any(is_type(key, word) for key in dice_sets)):
            raise ValueError(f'Add a game for dice type `{word}`, such as `!stats hq {word}`.')
        elif game and word in [kind for key in dice_sets for kind in dice_sets[key]['diceTypes']] + STANDARD_TYPES:
            raise ValueError(f'`{word}` is not a dice type for {game_name(game)}.')
        else:
            raise ValueError(unknown(word, game))
    view = options['view']
    if view is None:
        view = 'game' if game else 'player' if options['user'] else 'overview'
    if view == 'game' and not game:
        raise ValueError('Pick a game for this report, such as `!stats hq`.')
    if view == 'player' and options['user'] is None:
        options['user'] = message.author.id
    if view == 'activity' and options['period'] is None:
        midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
        options.update(since=midnight - timedelta(days=13), period='Last 14 days')
    options['view'], options['period'] = view, options['period'] or 'All time'
    # MariaDB stores UTC DATETIME/TIMESTAMP; pass naive UTC boundaries.
    for key in ('since', 'until'):
        if options[key] is not None:
            options[key] = options[key].astimezone(timezone.utc).replace(tzinfo=None)
    return options


def game_name(key):
    return 'Standard dice' if key == 'standard' else dice_sets.get(key, {}).get('name', key)


async def current_player_name(message, user_id, escape=True):
    member = message.guild.get_member(user_id)
    if member is None:
        try:
            member = await message.guild.fetch_member(user_id)
        except discord.NotFound:
            return 'Former member'
        except discord.HTTPException:
            return 'Unavailable member'
    return discord.utils.escape_markdown(member.display_name) if escape else member.display_name


def pretty(value):
    return str(value).removesuffix('.png').replace('_', ' ').replace('-', ' ')


def label(value):
    """Turn face IDs and value keys such as doublewhiteshield into readable words."""
    words = []
    for part in re.split(r'[-_ ]+', str(value).removesuffix('.png')):
        for piece in re.sub(r'(?<=[0-9])(?=[a-z])|(?<=[a-z])(?=[0-9])', ' ', part).split():
            peeled = True
            while peeled:
                peeled = False
                for word in FACE_WORDS:
                    if piece.startswith(word) and len(piece) > len(word):
                        words.append(word)
                        piece, peeled = piece[len(word):], True
                        break
            words.append(piece)
    text = ' '.join(words)
    return text[:1].upper() + text[1:]


def type_label(game, kind):
    return kind if game == 'standard' else f'{label(kind)} dice'


def plural(count, word, many=None):
    return f'{count:,} {word if count == 1 else many or word + "s"}'


def number(value):
    return f'{value:,.0f}' if float(value).is_integer() else f'{value:,.2f}'


def stamp(moment):
    return int(moment.replace(tzinfo=timezone.utc).timestamp())


def result_face(kind, face):
    """Remove the variant suffix from a face without changing its outcome."""
    face = str(face).removesuffix('.png')
    for separator in ('-', '_', ' '):
        suffix = separator + kind
        if face.endswith(suffix):
            return face[:-len(suffix)]
    return face


def face_group(game, kind, face, by_type):
    # Numeric dice of different sizes have different outcome distributions.
    return (game, kind if by_type or game == 'standard' else '', result_face(kind, face))


def bar(value, largest, width):
    return '█' * max(1, round(width * value / largest)) if value else ''


class Table(list):
    """Code-block rows; a table split across pages repeats its heading row."""
    def __init__(self, rows, heading=None):
        super().__init__(rows)
        self.heading = heading


def table(rows, heading=None, aligns='<'):
    """Align cells into a narrow code block that still fits phone screens."""
    cells = ([heading] if heading else []) + rows
    columns = len(cells[0]) if cells else 0
    aligns = aligns + '>' * columns
    widths = [min(18, max(len(str(row[i])) for row in cells)) for i in range(columns)]

    def line(row):
        out = []
        for cell, width, align in zip(row, widths, aligns):
            cell = str(cell)
            cell = cell if len(cell) <= width else cell[:width - 1] + '…'
            out.append(cell.ljust(width) if align == '<' else cell.rjust(width))
        return '  '.join(out).rstrip()
    return Table([line(row) for row in rows], line(heading) if heading else None)


class StatPages(discord.ui.View):
    def __init__(self, user_id, pages):
        super().__init__(timeout=180)
        self.user_id, self.pages, self.index = user_id, pages, 0
        self.previous.disabled = True
        self.next.disabled = len(pages) <= 1

    async def interaction_check(self, interaction):
        if interaction.user.id != self.user_id:
            await interaction.response.send_message('Run !stats to browse your own report.', ephemeral=True)
            return False
        return True

    async def turn(self, interaction, step):
        self.index = max(0, min(len(self.pages) - 1, self.index + step))
        self.previous.disabled = self.index == 0
        self.next.disabled = self.index == len(self.pages) - 1
        await interaction.response.edit_message(embed=self.pages[self.index], view=self)

    @discord.ui.button(label='Previous', style=discord.ButtonStyle.secondary)
    async def previous(self, interaction, button):
        await self.turn(interaction, -1)

    @discord.ui.button(label='Next', style=discord.ButtonStyle.secondary)
    async def next(self, interaction, button):
        await self.turn(interaction, 1)


def paginate(items, limit):
    """Split text lines and tables into pages without breaking a code block."""
    pages, text, block = [], [], None

    def size():
        return sum(len(line) + 1 for line in text) + (sum(len(row) + 1 for row in block) + 8 if block is not None else 0)

    def close():
        nonlocal block
        if block:
            text.append('```\n' + '\n'.join(block) + '\n```')
        block = None

    def new_page():
        close()
        if text:
            pages.append('\n'.join(text).strip())
            text.clear()

    for item in items:
        if isinstance(item, Table):
            heading = [item.heading] if item.heading else []
            for row in item:
                if size() + len(row) + 20 > limit:
                    new_page()
                if block is None:
                    block = list(heading)
                block.append(row[:200])
            close()
        else:
            line = item[:1000]
            if size() + len(line) > limit:
                new_page()
            text.append(line)
    new_page()
    return pages or ['No records yet.']


async def send_pages(message, title, items):
    if not getattr(message.channel.permissions_for(message.guild.me), 'embed_links', True):
        for text in paginate(items, 1800):
            await message.channel.send(f'**{title}**\n{text}')
        return
    chunks = paginate(items, PAGE_SIZE)
    pages = []
    for index, text in enumerate(chunks):
        embed = discord.Embed(title=title[:250], description=text, color=0x4C9BD6)
        footer = f'Page {index + 1}/{len(chunks)} · !stats help' if len(chunks) > 1 else '!stats help'
        embed.set_footer(text=footer)
        pages.append(embed)
    view = StatPages(message.author.id, pages) if len(pages) > 1 else None
    await message.channel.send(embed=pages[0], view=view)


def csv_cell(value):
    text = str(value)
    return "'" + text if text.startswith(('=', '+', '-', '@', '\t', '\r')) else text


def game_card(options, summary, rows):
    count, dice, players, first, last = summary
    groups, expected = rows
    by_type = bool(options['dice_type'])
    observed, totals, section_totals, odds = defaultdict(int), defaultdict(float), defaultdict(int), defaultdict(float)
    for (game, kind, face), amount in expected.items():
        odds[face_group(game, kind, face, by_type)] += amount
    for game, kind, face, values, amount in groups:
        key = face_group(game, kind, face, by_type)
        observed[key] += amount
        section_totals[key[:2]] += amount
        for name, value in json.loads(values).items():
            if type(value) in (int, float):
                totals[name] += value * amount
    items = [f'**{plural(count, "roll")}** · {plural(dice, "die", "dice")} · {plural(players, "player")}', '']

    def order(key):
        face = key[2]
        return (-round(odds.get(key, 0) / section_totals[key[:2]], 6), (0, int(face), '') if face.isdigit() else (1, 0, face))
    sections = sorted(section_totals, key=lambda section: (section[0], int(section[1][1:]) if section[0] == 'standard' else 0, section[1]))
    for section in sections:
        total = section_totals[section]
        if len(sections) > 1:
            items.append(f'**{type_label(section[0], section[1])}**')
        keys = sorted((key for key in set(observed) | set(odds) if key[:2] == section), key=order)
        lines = []
        for key in keys:
            chance = odds.get(key, 0) / total
            lines.append((label(key[2]), f'{observed[key]:,}', f'{observed[key] / total:.1%}',
                          f'{chance:.1%}' if chance else '—'))
        items.append(table(lines, ('Face', 'Count', 'Rolled', 'Expected')))
    if totals:
        lines = [('Dice total' if name == 'value' else label(name), number(value), f'{value / count:.2f}')
                 for name, value in sorted(totals.items(), key=lambda item: (-item[1], item[0]))]
        items.append(table(lines, ('Symbols', 'Total', 'Per roll')))
    return items


def describe_roll(roll, partial):
    dice = roll['dice']
    kinds = Counter(kind for kind, _, _ in dice)
    if roll['game'] == 'standard':
        notation = ' + '.join(f'{amount}{kind}' for kind, amount in kinds.items())
        if roll['modifier']:
            notation += f'{roll["modifier"]:+d}'
        faces = ', '.join(str(face) for _, face, _ in dice)
        total = sum(json.loads(values).get('value', 0) for _, _, values in dice) + roll['modifier']
        return f'Standard dice · {notation} → **{faces}**' + ('' if partial else f' = **{total:,}**')
    faces = Counter(label(result_face(kind, face)) for kind, face, _ in dice)
    shown = ', '.join(face if amount == 1 else f'{face} ×{amount}' for face, amount in faces.items())
    rolled = ' + '.join(f'{amount} {pretty(kind)}' for kind, amount in kinds.items())
    return f'{game_name(roll["game"])} · {rolled} → **{shown}**'


async def show_statistics(message, param, store):
    if param.strip().lower() in ('help', '?'):
        await send_pages(message, 'Dice stats help', help_text().splitlines())
        return
    try:
        options = parse_options(param, message)
    except ValueError as error:
        await message.channel.send(str(error))
        return
    try:
        summary, rows = await asyncio.to_thread(StatisticsStore(store.connection_factory).query, message.guild.id, options)
    except ValueError as error:
        await message.channel.send(str(error))
        return
    except Exception:
        logging.exception('Statistics query failed.')
        await message.channel.send('Statistics are temporarily unavailable. Your regular rolls can still continue.')
        return
    count, dice, players, first, last = summary
    view = options['view']
    names = {}

    async def name_for(user_id, escape=True):
        if user_id not in names:
            names[user_id] = await current_player_name(message, user_id, escape=False)
        return discord.utils.escape_markdown(names[user_id]) if escape else names[user_id]

    if view == 'game':
        title = game_name(options['game'])
    elif view == 'player':
        title = await name_for(options['user'], escape=False)
    else:
        title = TITLES.get(view, 'Dice stats')
    scope = []
    if options['game'] and view != 'game':
        scope.append(game_name(options['game']))
    if options['dice_type']:
        scope.append(type_label(options['game'], options['dice_type']))
    if options['user'] and view != 'player':
        scope.append(await name_for(options['user']))
    if options['channel']:
        scope.append(f'<#{options["channel"]}>')
    scope.append(options['period'] + (' (UTC)' if view == 'activity' else ''))
    items = ['*' + ' · '.join(scope) + '*']
    if not count:
        items += ['Nothing matches these filters yet.',
                  'Try a longer range such as `all`, drop a filter, or roll some dice first.']
        await send_pages(message, 'No rolls found', items)
        return
    if view == 'export':
        if not message.channel.permissions_for(message.guild.me).attach_files:
            await message.channel.send('I need Attach Files permission to export statistics.')
            return
        output = io.StringIO(newline='')
        writer = csv.writer(output)
        writer.writerow(['roll_id', 'time_utc', 'player_name', 'channel_id', 'game', 'modifier', 'die_index', 'dice_type', 'face', 'values_json'])
        for row in rows:
            exported = list(row)
            exported[2] = await name_for(row[2], escape=False)
            writer.writerow([csv_cell(cell) for cell in exported])
        stream = io.BytesIO(output.getvalue().encode('utf-8-sig'))
        attachment = discord.File(stream, filename='dice-statistics.csv')
        try:
            await message.channel.send(f'Exported {len(rows):,} individual dice results, newest first (maximum 1,000). Narrow filters for a smaller export.', file=attachment)
        finally:
            attachment.close()
            stream.close()
        return
    if view == 'overview':
        items.append(f'**{plural(count, "roll")}** · {plural(dice, "die", "dice")} · {plural(players, "player")}')
        if first and last:
            items.append(f'First roll <t:{stamp(first)}:D> · Last roll <t:{stamp(last)}:R>')
        largest = max(rolls for _, rolls, _ in rows)
        items.append(table([(game_name(game), bar(rolls, largest, 12), f'{rolls:,}') for game, rolls, _ in rows], aligns='<<'))
        items.append(f'Try: `!stats {short_command(rows[0][0])}` · `!stats me` · `!stats top`')
    elif view == 'player':
        games, (rank, _, _, everyone) = rows
        items.append(f'**#{rank} of {plural(everyone, "player")}** · {plural(count, "roll")} · {plural(dice, "die", "dice")}' if rank
                     else f'{plural(count, "roll")} · {plural(dice, "die", "dice")}')
        favorite, favorite_rolls, _ = games[0]
        items.append(f'Favorite: **{game_name(favorite)}** ({favorite_rolls / count:.0%}) · Last roll <t:{stamp(last)}:R>')
        items.append(table([(game_name(game), f'{rolls:,}', f'{amount:,}') for game, rolls, amount in games], ('Game', 'Rolls', 'Dice')))
        items.append(f'More: `!stats {short_command(favorite)} me` · `!stats recent me` · `!stats top`')
    elif view == 'top':
        leaders, (rank, rolls, _, everyone) = rows
        items.append(f'{plural(everyone, "player")} · {plural(count, "roll")}')
        items.append('')
        for index, (user, user_rolls, amount) in enumerate(leaders, 1):
            mark = MEDALS[index - 1] if index <= len(MEDALS) else f'`{index}.`'
            you = ' (you)' if user == options['viewer'] else ''
            items.append(f'{mark} **{await name_for(user)}**{you} — {plural(user_rolls, "roll")} · {plural(amount, "die", "dice")}')
        if rank and all(user != options['viewer'] for user, _, _ in leaders):
            items += ['', f'*You: #{rank} · {plural(rolls, "roll")}*']
    elif view == 'activity':
        days = {day: rolls for day, rolls, _ in rows}
        end = (options['until'] - timedelta(days=1)).date() if options['until'] else datetime.now(timezone.utc).date()
        start = options['since'].date() if options['since'] else min(days)
        span = [end - timedelta(days=offset) for offset in range(min(90, (end - start).days + 1))]
        busiest = max(days, key=lambda day: (days[day], day))
        items.append(f'**{plural(count, "roll")}** · busiest {busiest:%b} {busiest.day} ({plural(days[busiest], "roll")})')
        style = '%b %d' if start.year == end.year else '%Y-%m-%d'
        largest = days[busiest]
        items.append(table([(f'{day:{style}}', bar(days.get(day, 0), largest, 10), f'{days.get(day, 0):,}') for day in span], aligns='<<'))
        if (end - start).days >= 90:
            items.append('*Showing the latest 90 days.*')
    elif view == 'recent':
        rolls = {}
        for roll_id, when, user, channel, game, modifier, index, kind, face, values in rows:
            roll = rolls.setdefault(roll_id, dict(when=when, user=user, channel=channel, game=game, modifier=modifier, dice=[]))
            roll['dice'].append((kind, face, values))
        for roll in rolls.values():
            items.append('')
            items.append(f'**{await name_for(roll["user"])}** · <t:{stamp(roll["when"])}:R> · <#{roll["channel"]}>')
            items.append(describe_roll(roll, partial=bool(options['dice_type'])))
    else:
        items += game_card(options, summary, rows)
    await send_pages(message, title, items)


def register_statistics_command(tree, store, services=None):
    from discord import app_commands

    reports = [('Overview', 'overview'), ('Game card', 'game'), ('Player card', 'player'),
               ('Top rollers', 'top'), ('Recent rolls', 'recent'), ('Activity', 'activity'),
               ('Export CSV', 'export'), ('Help', 'help')]

    @tree.command(name='stats', description="Explore this server's dice statistics")
    @app_commands.guild_only()
    @app_commands.choices(view=[app_commands.Choice(name=name, value=value) for name, value in reports])
    @app_commands.describe(view='Which report to show',
                          game='Game, such as hq, or roll for standard dice',
                          player='Only this player',
                          channel='Only this channel',
                          days='Last N days; omit for all retained history',
                          dice_type='Dice type, such as white; pick a game first',
                          private='Show the report only to you')
    async def stats_command(interaction: discord.Interaction, view: str = 'overview',
                            game: str = None, player: discord.Member = None,
                            channel: discord.TextChannel | discord.VoiceChannel | discord.StageChannel | discord.Thread = None,
                            days: app_commands.Range[int, 1, 9999] = None,
                            dice_type: str = None, private: bool = False):
        await interaction.response.defer(ephemeral=private)
        class ResponseChannel:
            id = interaction.channel_id
            def permissions_for(self, member):
                return interaction.channel.permissions_for(member)
            async def send(self, content=None, **kwargs):
                # followup.send rejects view=None (TypeError); omit unset arguments instead.
                kwargs = {key: value for key, value in kwargs.items() if value is not None}
                return await interaction.followup.send(content, ephemeral=private,
                    allowed_mentions=discord.AllowedMentions.none(), **kwargs)
        from types import SimpleNamespace
        message = SimpleNamespace(author=interaction.user, guild=interaction.guild,
                                  channel=ResponseChannel())
        if services is not None:
            policy = await services.policy(message)
            if not services.admit(message, policy):
                await interaction.followup.send('You are requesting reports too quickly. Please wait before trying again.', ephemeral=True)
                return
        if view == 'help':
            await show_statistics(message, 'help', store)
            return
        if days is not None and not 1 <= days <= 9999:
            await message.channel.send('Choose a positive number of days up to 9999.')
            return
        if channel is not None and channel.guild.id != interaction.guild_id:
            await message.channel.send('Choose a channel in this server.')
            return
        # Overview lets the parser pick a game or player card from the other fields.
        parts = [] if view == 'overview' else [view]
        if game is not None:
            if len(game) > 64 or not re.fullmatch('[A-Za-z][A-Za-z0-9]*', game):
                await message.channel.send('Choose a game such as hq.')
                return
            parts.append(game)
        if player: parts.append(f'<@{player.id}>')
        if channel: parts.append(f'<#{channel.id}>')
        if days: parts.append(f'{days}d')
        if dice_type:
            if not re.fullmatch('[A-Za-z][A-Za-z0-9]{0,63}', dice_type):
                await message.channel.send('Choose one dice type, such as white.')
                return
            parts.append('type:' + dice_type)
        try:
            await show_statistics(message, ' '.join(parts), store)
        except Exception as error:
            logging.error('Slash statistics response failed (%s).', type(error).__name__)
            await message.channel.send('Statistics could not be displayed. Please try again later.')

    @stats_command.autocomplete('game')
    async def game_choices(interaction, current):
        current = current.lower()
        games = [('Standard dice', 'roll')] + [(data['name'], short_command(key)) for key, data in dice_sets.items()]
        return [app_commands.Choice(name=f'{name} ({command})', value=command)
                for name, command in games if current in name.lower() or current in command][:25]

    @stats_command.autocomplete('dice_type')
    async def dice_type_choices(interaction, current):
        game = find_game(str(getattr(interaction.namespace, 'game', None) or '').lower())
        if game is None:
            return []
        kinds = STANDARD_TYPES if game == 'standard' else list(dice_sets[game]['diceTypes'])
        return [app_commands.Choice(name=kind, value=kind) for kind in kinds if current.lower() in kind][:25]
