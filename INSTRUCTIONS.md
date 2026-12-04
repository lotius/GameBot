# GameBot setup instructions

## 1. Prepare Discord

1. Open [Discord Developer Portal](https://discord.com/developers/applications)
   and select your bot application.
2. Under **Bot**, enable **Message Content Intent**. The bot uses default
   gateway intents plus message content; Server Members and Presence intents
   are not required.
3. Obtain the bot token and save it as `DISCORD_TOKEN` in the host environment.
4. Invite the bot to each server using the `bot` and `applications.commands`
   scopes. Grant **View Channel**, **Send Messages**, and **Attach Files** in
   the channels you intend to use. The bot itself does not need Administrator.
5. Moderators configuring it need **Manage Server** permission or the configured
   bot administrator role. Assigning that role requires Manage Server.

See the [discord.py intent documentation](https://discordpy.readthedocs.io/en/stable/intents.html).

## 2. Prepare MariaDB and the environment

The current database already has all eight tables. For a new deployment:

1. In SparkedHost Apollo, open **Databases**, create/select the database, and
   copy its endpoint, port, username, password, and full database name.
2. Ensure **Connections From** allows the bot host. SparkedHost documents `%`
   as allowing connections from anywhere.
3. Put the following entries in `.env` in the GameBot directory. Use actual
   values instead of the placeholders; never paste secrets into Discord.

```dotenv
DISCORD_TOKEN=your-discord-bot-token
DB_HOST=your-database-hostname
DB_PORT=your-database-port
DB_NAME=your-full-database-name
DB_USER=your-database-user
DB_PASSWORD="your-database-password"
INTEGRATION_ENCRYPTION_KEY=your-existing-encryption-key
```

Use the hostname alone for `DB_HOST`; specify the port separately. A properly
quoted password is supported. Copy credentials directly from the panel to
avoid confusing similar characters. Restart after environment changes.

An encryption key has already been generated in this project's `.env`.
Preserve that same key across deployments: it decrypts the dddice credentials
in MariaDB. Keep a private backup of it alongside database backups. Do not
regenerate it when restarting or moving the bot. If it is lost, stored API
keys need to be entered again.

For an entirely fresh installation without encrypted credentials, generate
an encryption key after installing dependencies:

```text
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Save that output privately as `INTEGRATION_ENCRYPTION_KEY`.

[Official SparkedHost database setup guide](https://help.sparkedhost.com/en/article/how-to-create-a-mysql-database-1yf1ruk/).

## 3. Install and run locally on Windows

Open PowerShell in the GameBot directory:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe init_database.py
.\.venv\Scripts\python.exe gamebot.py
```

If `.venv` already exists, skip its creation. `init_database.py` is safe to
rerun: it creates missing tables and preserves existing records. If an
existing instruction table has an incompatible schema, review it rather
than deleting it.

Select `.venv\Scripts\python.exe` as the VS Code Python interpreter.
Keep the terminal running. Press **Ctrl+C** to stop the bot.

## 4. Deploy on SparkedHost

1. Stop any local or old hosted instance using the same Discord token.
2. Upload the current Python files, `requirements.txt`, `dice.json`,
   `schema.sql`, and the complete `images/` directory.
3. Set the host environment or upload the private `.env`, including the
   **same encryption key** used locally. Do not publish this file.
4. Use a compatible Python runtime. The local setup has been tested with
   Python 3.14; dependency installation must succeed for the host runtime.
5. Install dependencies in the deployment's interpreter:

   ```text
   python -m pip install -r requirements.txt
   python init_database.py
   ```

6. Configure the Python startup file/command as `gamebot.py` or
   `python gamebot.py`, according to the selected hosting template.
7. Start it from the GameBot directory and check for the connected message.

Do not upload the Windows `.venv` to a Linux host. Install dependencies on
that host instead. Run one active instance per Discord token; two instances
can both respond to the same message.

## 5. First setup for each Discord server

These settings belong to the server where the command is run. Repeat the
setup in each server; no server IDs or channel IDs belong in `.env`.

```text
/setup instructions action:set channel:#announcements
/setup instructions action:status
/setup logging action:on
/setup rolls action:off channel:#general
/setup rolls action:on channel:#games
```

Rolls default to enabled in every channel, so disable every channel where
you do not want rolling. Enabling `#games` does not create an allowlist or
turn off other channels. Help, setup, and statistics remain available when
rolling is disabled.

Instructions default to off. The shared catalog suppresses every already-known
entry, including for newly configured channels. Only new global discoveries
are announced to all currently subscribed servers. An empty catalog is seeded
silently on its first scan. Checks run every 15 minutes. Set up the destination
before expecting announcements.

Test in an enabled dice channel:

```text
!help
!help hqroll
!roll 2d6 + 3
!hqroll 3
!hqroll 1 boss 2 pink
!hqmove 2 fl
!stats roll
!stats hqroll
```

## 6. Configure dddice for a server

1. Obtain an API key from your dddice account and identify a room slug that
   the key can access.
2. Run `/dddice-key` in the Discord server. Enter the key in the private
   modal; do not enter it as a public prefix command.
3. Choose a default room and enable the integration:

   ```text
   /setup dddice action:"default your-room-slug"
   /setup dddice action:on
   ```

4. Enable forwarding in each chosen Discord channel:

   ```text
   /setup dddice action:on channel:#campaign
   ```

   Or specify a room for that channel:

   ```text
   /setup dddice action:another-room-slug channel:#campaign
   ```

5. Run `/setup status` in that channel, then test a mapped roll such as
   `!hqroll 2 white`.

Both the server integration and channel forwarding must be on. A
channel-specific room takes priority over the server default. Use the room
slug rather than its URL. Save a replacement key through `/dddice-key` if
credentials change.

HeroQuest combat and movement dice have mappings. Standard `!roll` forwards
d4, d6, d8, d10, d12, and d20 (white theme by default; start the label with
`black` for the black theme). Rolls with other sizes, and games without
mappings, still work in Discord and log statistics but are not forwarded. Every requested dice type in a forwarded roll needs a
matching dddice theme. A missing mapping reports a forwarding failure.

The integration sends the already selected outcomes rather than generating
a second roll. See the [dddice API documentation](https://docs.dddice.com/api/).

## 7. Customize dice and aliases

Edit `dice.json` and put the referenced images in the game's configured
`imageDirectory` under `images/`. HeroQuest uses `images/hqdice/transparent/`.
The bot checks for changed definitions every 30 seconds; no restart is needed
for valid metadata edits. Invalid edits keep the last working definitions
and log the reason. Startup requires valid metadata and existing images.

Add aliases beside a dice type's existing faces and limit, for example:

```json
"aliases": ["p", "rose"]
```

This lets `!hqroll 3 rose` select pink if those aliases are added to pink.
Use lowercase names starting with a letter, followed by letters/numbers.
Keep aliases unique within a game. Aliases normalize to the same type;
`!hqroll 1 pink 1 rose` is rejected as specifying it twice.

Game-level aliases choose the command, such as `hqroll` for `hqdice`.
`defaultDiceType.typeToUse` chooses the type for a count-only request.
`numOfFaces` is a face's probability weight. Per-type limits and the overall
limit are enforced; excess counts are rejected rather than reduced.
Generated help includes aliases, defaults, limits, and randomized examples.

Add numeric `values` to a face to include damage, shields, range, or other
quantities in statistics. Add `dddice` to a type and `dddiceValue` to each
face to map a custom 3D theme, as described below.

## Complete moderator command reference

Ordinary slash setup commands require **Manage Server** or the configured bot administrator role and is scoped to the
server where it is issued. Setup remains available in channels with rolls
disabled and is intentionally omitted from public help. Channel parameters
accept a channel mention or numeric ID from that same server. The bot must
have View Channel and Send Messages there. Settings persist in MariaDB and
changes are audited without storing API keys in the audit log.

Changes normally take effect immediately in the running instance; cached
roll policies can last 15 seconds. Database outages prevent setup changes,
but do not prevent ordinary rolling. `/setup status` is a read-only check.
There is no automatic allowlist: channels allow rolls until explicitly off.

### `/setup instructions action:set channel:#announcements`

**What it does:** Selects this server's HeroQuest instruction announcement destination.

**How and why to use it:** Run `/setup instructions action:set channel:#announcements` to subscribe this server. Use a channel appropriate for news. Checks run every 15 minutes; already-known entries stay silent, including on a newly configured destination.

### `/setup instructions action:off`

**What it does:** Disables instruction announcements for this server.

**How and why to use it:** Use when the server does not want instruction news. Existing catalog and delivery history remain; no other server is affected.

### `/setup instructions action:status`

**What it does:** Shows the selected instruction channel or reports that announcements are off.

**How and why to use it:** Use to verify your destination before waiting for the next poll. It changes nothing.

### `/setup rolls action:on channel:#channel`

**What it does:** Allows standard and board-game rolls in the selected channel.

**How and why to use it:** Example: `/setup rolls action:on channel:#games`. This enables that channel only; it does not disable any others. Attach Files is needed for image dice.

### `/setup rolls action:off channel:#channel`

**What it does:** Silently ignores dice rolls in the selected channel.

**How and why to use it:** Example: `/setup rolls action:off channel:#general`. Use to keep rolling out of conversation channels. Help, statistics, and moderator setup remain available.

### `/setup logging action:on`

**What it does:** Records successful dice rolls and their individual results for this server.

**How and why to use it:** Logging defaults to on. Enable it to collect command counts, face frequencies, and numeric statistics. Failed commands/sends are not recorded.

### `/setup logging action:off`

**What it does:** Stops saving new dice statistics for this server.

**How and why to use it:** Use when history is unwanted. Existing records remain; rolls still work and dddice can still forward them. This does not disable configuration auditing.

### `/setup spam action:"<count> <seconds>"`

**What it does:** Sets a per-user, per-server command allowance.

**How and why to use it:** Example: `/setup spam action:"5 10"` allows five accepted commands per user in a rolling ten-second window across all channels. Count must be 1-100 and seconds 1-3600. This changes limits but does not turn protection on if it is off.

### `/setup spam action:on`

**What it does:** Enables the configured command rate limit for this server.

**How and why to use it:** Defaults to on, at five commands per ten seconds. Use after configuring stricter limits. Excess commands are silently ignored so cooldown responses cannot themselves flood chat. Invalid arguments to a recognized command also consume allowance.

### `/setup spam action:off`

**What it does:** Disables the configurable per-user rate limit for this server.

**How and why to use it:** Use for controlled testing or a trusted server. The limit applies to supported prefix commands except moderator `/setup`; private `/dddice-key` is also outside this limiter. Counters are in memory and reset when the bot restarts.

### `/setup retention action:<days>`

**What it does:** Sets the age threshold for statistics deletion without enabling it.

**How and why to use it:** Example: `/setup retention action:90` keeps ninety days when retention is on. Valid range: 1-36500 days. Set the intended threshold before enabling. Lowering it while retention is already on affects the next purge.

### `/setup retention action:on`

**What it does:** Enables automatic deletion of older roll statistics in this server.

**How and why to use it:** Default is off. The configured default threshold is 90 days. Enabling permanently deletes old roll rows and their individual results when the next maintenance task runs; it does not archive them. Use to bound storage and keep statistics focused on recent activity.

### `/setup retention action:off`

**What it does:** Stops future automatic purges for this server.

**How and why to use it:** Use to preserve all remaining history. Already purged records cannot be recovered without a backup. Instruction delivery history, integration settings, and audit logs are never purged by this feature.

### `/setup dddice action:"default <room-slug>"`

**What it does:** Sets the default dddice destination for this server.

**How and why to use it:** Example: `/setup dddice action:"default my-campaign"`. Use a room slug, not a URL. The key must have access to that room. This does not itself enable forwarding, and a channel override takes precedence.

### `/setup dddice action:<room-slug> channel:#channel`

**What it does:** Sets a channel-specific dddice destination and enables forwarding for that channel.

**How and why to use it:** Example: `/setup dddice action:my-room channel:#campaign`. Use when different Discord channels belong to different campaigns. The server integration must also be on.

### `/setup dddice action:on channel:#channel`

**What it does:** Enables dddice forwarding for the selected channel using its existing override or server default.

**How and why to use it:** Example: `/setup dddice action:on channel:#campaign`. Use after choosing a room and configuring an API key. If no room is configured, a forwarded roll will fail rather than guessing a destination.

### `/setup dddice action:off channel:#channel`

**What it does:** Disables forwarding in the selected channel while preserving its room override.

**How and why to use it:** Example: `/setup dddice action:off channel:#campaign`. Discord rolls and statistics continue normally. Turning it on later reuses the saved override.

### `/setup dddice action:on`

**What it does:** Enables the server-level dddice integration.

**How and why to use it:** Use after configuring a private per-server key using `/dddice-key`. Only channels with forwarding enabled are affected. Supported dice also need theme mappings.

### `/setup dddice action:off`

**What it does:** Disables dddice forwarding for the entire server.

**How and why to use it:** Use to pause integration without deleting keys, room choices, or individual channel settings. Discord rolls and statistics continue.

### `/dddice-key`

**What it does:** Opens a private modal to save or replace this server's dddice API key.

**How and why to use it:** Requires Manage Server. The key is encrypted before storage and the confirmation is private. It does not enable forwarding or verify room access. Never enter a key in a public prefix message.

### `/setup status`

**What it does:** Displays this channel's roll and dddice settings plus server logging, integration, spam, and retention settings.

**How and why to use it:** Run it in the channel you want to inspect. Saved server keys appear only as configured or unset; their values are never shown. Use `/setup instructions action:status` separately for the news destination.

### Retention schedule and scope

Maintenance runs on bot startup and then hourly, deleting up to 1,000 expired
rolls per opted-in server on each run. Large backlogs drain over multiple runs.
A roll expires when its timestamp is older than the configured number of days.
The delete of parent rolls and child results is transactional and scoped to
one server. Purging changes that server's displayed statistics permanently.
Retention remains disabled until a moderator explicitly enables it.

### Database outage behavior

When settings cannot be loaded, the bot uses its last cached channel and spam
policy. If that channel has no cached policy, rolls are allowed with the
default spam protection; a restriction cannot be recovered from an unavailable
database. Logging and dddice forwarding are disabled for outage-mode rolls.
The response states that the roll was not recorded. No retrospective replay
or durable queue is implemented. Connection retries resume after 30 seconds.
If a cached policy was still fresh when a statistics write fails, the bot
reports that the displayed roll could not be saved. Stats/setup commands need
MariaDB and report an unavailable database rather than fabricating results.

### Instruction delivery guarantees

Announcements require both a successful delivery-history lookup and a
committed unique pending delivery reservation before sending to Discord.
If the database is unavailable, nothing is sent. Existing sent or pending
entries are skipped, including after a failed final database update. Definite
Discord rejection (missing channel or permission) releases the reservation if
the database is still available. An uncertain failure or process interruption
leaves the entry pending rather than risking a repeat. This favors preventing
duplicates; a pending message may never have been delivered.

An administrator can inspect pending rows through phpMyAdmin:

```sql
SELECT channel_id, instruction_id, sent_at
FROM gamebot_instruction_deliveries
WHERE delivery_state = 'pending';
```

Check Discord before resolving an entry. If it was delivered, update only
that row to `delivery_state = 'sent'`. If it was not delivered, an administrator can announce it manually. Deleting a
pending row does not trigger replay because the shared catalog suppresses it. Do not reset all delivery
history. Changing channels does not replay catalog entries. The next discovery
scan announces only newly registered global products.

## Dice metadata and dddice

HeroQuest combat and movement themes use the mappings from the supplied
MentorBot reference. Other game types can opt in by adding to each dice type:

```json
"dddice": {"type": "d6", "theme": "your-theme-slug"}
```

Each face can include `dddiceValue` matching the first physical face in its
consecutive run in the custom 3D theme and `values` containing numeric outcomes, for example:

```json
{"face": "skull.png", "numOfFaces": 3, "dddiceValue": 1,
 "values": {"skulls": 1}}
```

The theme's physical face order must match those values. Each roll selects a
physical slot, preserving repeated symbols as distinct faces. `dddiceValue`
plus the offset within that symbol's run is sent; without an explicit value,
the selected weighted slot (starting at 1) is sent. For example, skulls use
1, 2, or 3, and white shields use 4 or 5. `rollcolor` keeps its existing
color selection and does not forward to dddice. All results in a roll
must have theme mappings; otherwise forwarding reports a failure rather
than sending incorrect dice. Standard `!roll` dice (d4, d6, d8, d10, d12,
d20) forward using the white theme by default, or the black theme when the
label starts with `black`; rolls including any other size (such as d9 or d100)
roll normally but are not sent to dddice. The original local outcome is sent to
DDDICE, so it does not reroll the dice. Modifiers appear in the roll label.

Metadata is reloaded every 30 seconds. Numeric `values` currently populate
HeroQuest combat and movement results; other games still provide face counts
and average dice per command, and can add numeric values in `dice.json`.

## History and statistics

```text
!stats roll
!stats hqroll
!stats hqmove
!stats descentdice
```

Statistics are scoped to the current Discord server. They show roll and dice
counts, face percentages against expected odds, symbol totals and averages,
player ranks, recent rolls, and daily activity. See the statistics section below.
Regular dice include each die's numeric value. Board game aliases resolve to
the same canonical game. Definition snapshots preserve historical weights
and result values when metadata changes.

Successful Discord sends are recorded as one roll with individual die
results in a single transaction. Invalid requests and failed Discord sends
are not recorded. Discord message IDs prevent duplicate history. Turning
logging off leaves existing history intact. Database or dddice failures
produce an explanatory message; statistics writes are not durably queued,
so an outage can leave a displayed roll unrecorded. This does not suppress
an older duplicate bot running elsewhere: deploy one active instance.

## Database tables

- `found_instructions`: global instruction catalog.
- `gamebot_instruction_deliveries`: announcement history per destination.
- `gamebot_guild_settings`: instruction channel and roll logging preference.
- `gamebot_channel_settings`: per-channel dice permission and dddice room.
- `gamebot_guild_integrations`: encrypted per-server dddice credentials.
- `gamebot_configuration_audit`: moderator changes; key changes record only
  whether a key was configured, never plaintext or ciphertext.
- `gamebot_rolls`: per-command history, identity, and definition snapshot.
- `gamebot_roll_results`: exact individual faces and numeric outcomes.

Instruction checks run every 15 minutes. Product-ID/title marker files in
`found_instructions/` are imported without resending. Changing channels or
adding a server never replays products already in the shared catalog.
Pending reservations prevent automatic resends after an uncertain delivery; review them manually if necessary. No live Discord announcements or dddice rolls were sent during testing.

## Troubleshooting

| Symptom | Check |
|---|---|
| `ModuleNotFoundError` | Install requirements with the same interpreter used to start the bot. On Windows use `.venv\Scripts\python.exe`. |
| Duplicate replies or a successful roll followed by an obsolete error | Stop the old/local/hosted duplicate instance. |
| Database connection timeout | Verify endpoint, port, host availability, and allowed connection sources. |
| MariaDB error 1045 | Copy credentials directly into `.env` and test via the database's built-in phpMyAdmin. Local phpMyAdmin access does not establish remote access. |
| Missing tables | Run `python init_database.py` using the deployment interpreter and environment. |
| Bot connects but ignores prefix commands | Check Message Content Intent, channel permissions, and `/setup status`; the channel may have rolls disabled. |
| `/dddice-key` does not appear | Check startup logs for slash command sync errors and that the bot installation includes application command support. Commands may take time to appear. |
| dddice forwarding fails | Check server/channel enablement, room access, theme mappings, and the original encryption key on this host. |
| No instruction announcements | Check `/setup instructions action:status`, destination permissions, polling errors, and existing delivery history. |
| Dice edits do not apply | Wait 30 seconds and check logs for invalid JSON, duplicate aliases, bad limits, or missing images. |
| `bash: sed: command not found` but Discord connects | This is a Git Bash shell issue; use PowerShell to launch the bot. |

After code, dependency, or environment changes, restart the single active
bot instance. Database-backed settings take effect without restart; valid
dice metadata updates take effect on the next reload.

Before upgrading a deployment, stop its bot, install requirements and run
`python init_database.py` to add the new settings/delivery-state columns, then
restart. These migrations preserve existing history and keep retention off
for previously unconfigured servers.

Run the local regression tests with:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -q
```

Messages from bots, webhooks, DMs, system events, or messages with attachments
are ignored. Unknown commands and malformed prefixes are ignored. Prefix
commands must start directly with `!` followed by the command name. Supported
commands with malformed arguments receive usage feedback. Commands longer
than 1,000 characters are rejected. Outgoing bot messages cannot ping users
or roles. Unexpected command failures are logged and contained.

Instruction discovery runs once per poll, even without subscribed servers.
The 14 currently visible Hasbro entries were registered silently as the
baseline. Newly discovered products are distributed to the destinations from
that poll; they are not replayed automatically after outages or a restart.


## Private setup interface

All setup now uses slash commands. Public prefix setup messages are ignored and
are no longer supported. Select `/setup` in Discord and choose a subcommand;
Discord will present named fields. The required `action` field accepts the
setting value, and the optional `channel` field chooses a Discord text
channel. Both command responses and status output are ephemeral, visible only
to the moderator running them. Runtime checks require Manage Server or the configured bot administrator
role. Command names may be visible to others; execution and responses remain
protected. Discord Integration permissions can further restrict visibility. Discord administrators
can still see command names; names are not secrets.

Examples using the named Discord fields:

| Command | Fields | Purpose |
|---|---|---|
| `/setup instructions` | `action: set`, `channel: #announcements` | Select announcement channel |
| `/setup instructions` | `action: off` or `action: status` | Disable or inspect announcements |
| `/setup rolls` | `action: on` or `off`, `channel: #games` | Configure dice access |
| `/setup logging` | `action: on` or `off` | Configure roll statistics |
| `/setup spam` | `action: 5 10` | Five commands per ten seconds |
| `/setup spam` | `action: on` or `off` | Enable/disable spam protection |
| `/setup retention` | `action: 90` | Set retention days |
| `/setup retention` | `action: on` or `off` | Enable/disable purging |
| `/setup dddice` | `action: default my-room` | Set default room |
| `/setup dddice` | `action: my-room`, `channel: #campaign` | Set room override and enable channel |
| `/setup dddice` | `action: on` or `off`, `channel: #campaign` | Enable/disable channel forwarding |
| `/setup dddice` | `action: on` or `off`, no channel | Enable/disable server integration |
| `/setup status` | No fields | Inspect current channel/server settings |
| `/dddice-key` | Private modal | Save a per-server key |

Values with spaces are entered as one action field (without surrounding
quotes in the Discord field). Restart the bot to register these commands in
its connected servers. Refresh Discord if its picker shows stale entries.


## Per-server bot administrator role

Use a normal Discord role to delegate bot management without granting Manage
Server. A member may configure the bot if they have **Manage Server OR the
configured bot administrator role** in that server. No role is configured by
default. The role ID is saved in MariaDB; changing a role name does not affect
access. Removing the role from a member revokes their delegated access.

Only Manage Server users can use these private commands:

| Command | How to use it | Why |
|---|---|---|
| `/setup admin-role` | `action: set`, `role: @Bot Admin` | Delegate bot configuration to members of that regular role |
| `/setup admin-role` | `action: status` | Inspect the saved role |
| `/setup admin-role` | `action: clear` | Remove delegation; Manage Server access remains |

`@everyone`, managed integration roles, and roles from another server cannot
be assigned. Changes are audited. Delegated administrators cannot replace,
clear, or inspect the delegation setting through this command, so they cannot
expand their own authority.

Delegated administrators can change channel settings, statistics retention,
spam controls, announcements, dddice destinations, and dddice API keys. They
can therefore enable destructive statistics purging and replace integration
credentials. Key permission is checked again when the private modal is
submitted. A database outage denies role-based configuration until permissions
can be verified; Manage Server access does not depend on that role lookup.

Discord's fixed default Manage Server restriction has been removed from the
setup group and key command so role-only administrators can invoke them.
Runtime permission checks protect every operation. To also hide command names
from ordinary members, use **Server Settings > Integrations > the bot** and
allow `/setup` and `/dddice-key` for the delegated role and administrators,
while denying other roles. Keep the delegated role allowance current if you
change the configured role. Inputs, replies, and denials remain ephemeral.

Restart the bot to register `/setup admin-role` and updated command permissions.
The database migration has already been applied locally; run
`python init_database.py` when deploying this code elsewhere.


## Private dddice connection test

Use `/setup dddice-test` to check the key and room configured for the current
channel, or select the optional `channel` field to test another channel in
this server. Manage Server or the bot administrator role is required.
Responses are private. The test uses the saved per-server key and checks authenticated room-list
and selected-room reads.
It does not send a roll, change settings, or expose the API key.

Errors distinguish missing/decryption-failed keys, rejected keys, inaccessible
rooms, rate limits, timeouts, and database problems. A successful result proves
authentication and room readability, not roll-write permission or 3D theme
compatibility. Test an ordinary mapped roll separately when ready. Restart
the bot to register the new slash subcommand.

API reference: https://docs.dddice.com/api/


## Dice-channel defaults and voice text chats

Rolls are enabled in all channels by default, including newly created
channels. This is an explicit-disable policy, not an allowlist. Configure
exceptions privately with:

```text
/setup rolls action:off channel:#general
/setup rolls action:off channel:<voice channel>
/setup rolls action:on channel:<voice channel>
```

The channel picker accepts text channels, voice-channel text chats, stage
channels, and threads. Settings apply to the selected channel ID. A thread
has its own channel ID; disabling its parent does not automatically disable
that thread. To disable a channel, the bot does not need permission to post
there; enabling requires the appropriate view/send permissions. Attachment
permission is additionally needed when rolling image dice. Thread replies
use Send Messages in Threads permission.

Public prefix setup is no longer supported. Use the private `/setup rolls`
command, with Manage Server or the configured bot administrator role.
Restart to refresh the expanded slash-command channel picker.

## Comprehensive statistics commands and reports

Statistics are available to ordinary server members and never read another
server's history. Run `!stats` for an overview, `!stats help` for a short
reference, or `/stats` for Discord's guided fields.

### Quick start

```text
!stats
!stats hq
!stats hq white month
!stats me
!stats top week
!stats recent here
!stats activity
```

### Reports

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

### Filters: combine them in any order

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

### Guided slash command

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

### Reading the reports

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

### CSV exports and limits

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

### Deployment

Restart the bot after updating to re-register `/stats` and its autocomplete.
No database migration is needed. The bot needs Embed Links for report cards
(without it, reports fall back to plain text) and Attach Files for exports.

### Troubleshooting statistics

| Symptom | What to do |
|---|---|
| No rolls found | Drop player/channel/type filters, try `all`, and check that logging was on when the rolls happened |
| "I don't know ..." | Use the suggested word, or check `!stats help`; mention players with @ and channels with # |
| A dice type is rejected | Choose a game first, then one of its dice types or aliases |
| Invalid or conflicting dates | Use `2026-10`, `2026-10-05`, or `2026-10-01..2026-10-31`, and choose only one date range |
| A face has no symbol totals | Older metadata may lack values; add values for future rolls |
| Totals shrank | A moderator may have enabled retention or shortened its age threshold |
| CSV export fails | Give the bot Attach Files permission in the response channel |
| Reports are plain text | Give the bot Embed Links |
| Buttons no longer respond | They expire after three minutes; run the report again |
| Database is unavailable | Reports need the database; regular rolling continues |
| Too many historical definition variations | Choose a shorter date range |
| `/stats` is missing or autocomplete is stale | Restart the updated bot and refresh Discord |

## Standard roll options

`!dice` is an alias for `!roll`. Use `!help roll` for in-bot help.

| Feature | Example | Result |
| --- | --- | --- |
| Mixed dice and modifiers | `!roll 2d6 + d8 + 3` | Sum dice and modifier; subtraction also works |
| Advantage / disadvantage | `!roll d20+5 adv` / `!roll d20 dis` | Roll two d20 and keep higher / lower |
| Keep highest / lowest | `!roll 4d6kh3` / `!roll 4d6kl2` | Keep three highest / two lowest |
| Labels | `!roll d20+5 Stealth` | Add a label, up to 80 characters, starting with a letter |
| dddice theme | `!roll 2d6 black Attack` | Start the label with `white` (default) or `black` to pick the dddice dice; the word is not shown in the label |
| Count successes | `!roll 6d6>=5` | Count kept dice showing at least five |
| Exploding dice | `!roll 3d6!` | Roll again on a maximum; at most 20 extra dice per command |

Limits: 10 starting dice total, 1?100 sides each. Exploding d1 is rejected.
Keep rules apply to whole explosion chains, ranked by their sums. Success counting
counts individual kept dice, including explosions, and cannot use modifiers or
subtraction. Put `adv`/`dis` after the full expression, then `>=target` if used,
then a label. Example: `!roll d20+5 adv Stealth`.
Discarded dice are crossed out; natural d20 ones and twenties are bold.
History records kept dice and stores discarded dice and roll options in the
roll definition. Statistical face comparisons for keep rules and explosions
reflect these selection rules and should not be interpreted as fairness tests.
