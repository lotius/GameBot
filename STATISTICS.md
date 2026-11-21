# Dice statistics guide

Statistics are available to ordinary server members and never read another
server's history. Run `!stats` for an overview, `!stats help` for a short
reference, or `/stats` for Discord's guided fields.

## Quick start

```text
!stats
!stats hq
!stats hq white month
!stats me
!stats top week
!stats recent here
!stats activity
```

## Reports

| Command | What it shows |
|---|---|
| `!stats` | Server totals, first/last roll, and games ranked with bars |
| `!stats hq` | Game card: each face's count, rolled % and expected %, then symbol totals and averages per roll |
| `!stats me` / `!stats @name` | Player card: rank among players, favorite game, last roll, rolls per game |
| `!stats top` | Top 25 players by rolls, with medals and your own rank if you are not listed |
| `!stats recent` | The latest 10 rolls, one line per roll, such as `3 white → Skull ×2, White shield` |
| `!stats activity` | Rolls per UTC day as a bar chart, quiet days included. Defaults to the last 14 days |
| `!stats export hq` | CSV with up to 1,000 newest individual die records |
| `!stats help` | The short reference |

The older names still work: `summary`, `faces`, `values` and `compare` open
the game card, `leaderboard` opens top, `daily` opens activity, and `log`
opens recent.

Games accept their short names (`hq`, `descent`, `doom`, `drg`, `oq`, `sc`),
full commands and aliases (`hqroll`, `hqr`, `drgroll`), and `roll`, `dice` or
`standard` for standard dice. `hqmove` is its own movement category.

## Filters: combine them in any order

| Filter | Meaning |
|---|---|
| `me`, `@player` | Only that player's rolls |
| `here`, `#channel` | Only that channel |
| `today` | Since midnight UTC |
| `week`, `month`, `30d` | Rolling last 7, 30, or N days (1-9999) |
| `all` | All retained history (the default, except activity) |
| `2026-10` | That calendar month |
| `2026-10-05` | That single day |
| `2026-10-01..2026-10-31` | Those dates, both included |
| `white`, `black`, `d20`, ... | One dice type of the chosen game; aliases such as `dew` work |

`since:YYYY-MM-DD`, `until:YYYY-MM-DD` and `type:white` still work. Use
real Discord mentions for players and channels, because plain names are
ambiguous. Choose one game, player, channel, dice type, and date range per
report. A typo gets a suggestion, such as `Did you mean hqroll`.

```text
!stats hq white me week
!stats roll d20 2026-10
!stats top #games month
!stats recent @player
!stats export descent 2026-10-01..2026-10-31
```

## Guided slash command

`/stats` offers these fields:

- `view`: Overview, Game card, Player card, Top rollers, Recent rolls,
  Activity, Export CSV, or Help.
- `game`: autocompletes from the installed games.
- `player` and `channel`: Discord pickers.
- `days`: a rolling number of days.
- `dice_type`: autocompletes from the selected game's dice types.
- `private`: shows the report only to you.

With the default Overview view, choosing a game opens its game card and
choosing a player opens their player card. Use prefix commands for calendar
months and exact date ranges. Slash reports respect the configured spam
protection.

## Reading the reports

Each report shows its title (game, player, or report name) and an italic
scope line, such as `White dice · #dungeon · Last 7 days`. Timestamps use
Discord's format, so viewers see their own local time. Long reports have
Previous/Next buttons for the requester; they expire after three minutes.

A roll is one dice command. One roll of five dice adds one roll and five
dice. With a dice type filter, rolls count commands containing that type and
dice count only matching dice.

**Game card.** On the game-wide card, matching faces from all variants are
combined. For example, HeroQuest skulls from white, black and green dice share
one row. Double faces stay separate. Percentages use all selected dice of the
game, and standard dice get one table per die size. Add a dice type to see one
variant. Expected percentages use the dice definition saved with each roll,
weighted by the dice actually rolled. Small samples vary widely, so this is
not a fairness or luck test. Symbol totals count every symbol on a face, so a
double skull adds two skulls. For standard dice, `Dice total` is the sum of
the dice before modifiers.

**Top and player cards** measure activity, never luck or skill. Players with
equal roll counts share a rank.

**Recent** lists the dice in each roll and its faces. Standard rolls show the
total including the modifier, unless a dice type filter hides some of the
dice.

## CSV exports and limits

Exports need the bot's Attach Files permission. Columns are roll ID, UTC
timestamp, current player name, channel ID, game, modifier, die index, dice
type, face ID, and values JSON. Each row is one die, and exports stop at
1,000 rows, so a capped export may include only part of its oldest roll.
Cells that look like formulas are escaped. A private slash export is visible
only to its requester.

All output uses current server display names, never user IDs. Departed or
unavailable members show a placeholder. Reports cover only this server, only
retained history, and only rolls saved successfully, so disabled logging and
database outages leave gaps. Statistics are read-only.

## Deployment

Restart the bot after updating to re-register `/stats` and its autocomplete.
No database migration is needed. The bot needs Embed Links for report cards
(without it, reports fall back to plain text) and Attach Files for exports.
