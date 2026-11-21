"""Server-scoped statistics queries with shared filters and bounded output."""
import json


class StatisticsStore:
    def __init__(self, connection_factory):
        self.connection_factory = connection_factory

    @staticmethod
    def where(guild_id, options, by_user=True):
        clauses, args = ['r.guild_id=%s'], [guild_id]
        filters = [('game', 'game_key'), ('channel', 'channel_id')] + ([('user', 'user_id')] if by_user else [])
        for option, column in filters:
            if options.get(option) is not None:
                clauses.append(f'r.{column}=%s')
                args.append(options[option])
        for option, operator in [('since', '>='), ('until', '<')]:
            if options.get(option) is not None:
                clauses.append(f'r.rolled_at {operator} %s')
                args.append(options[option])
        if options.get('dice_type'):
            clauses.append('d.dice_type=%s')
            args.append(options['dice_type'])
        return ' FROM gamebot_rolls r JOIN gamebot_roll_results d ON d.roll_id=r.id WHERE ' + ' AND '.join(clauses), args

    def rank(self, q, guild_id, options, user_id):
        """Return (rank, rolls, dice, players) for a player among everyone matching the other filters."""
        base, args = self.where(guild_id, options, by_user=False)
        q.execute('SELECT COUNT(DISTINCT r.user_id)' + base, args)
        players = q.fetchone()[0]
        if user_id is None:
            return None, 0, 0, players
        q.execute('SELECT COUNT(DISTINCT r.id),COUNT(*)' + base + ' AND r.user_id=%s', args + [user_id])
        rolls, dice = q.fetchone()
        if not rolls:
            return None, 0, 0, players
        q.execute('SELECT COUNT(*) FROM (SELECT r.user_id' + base + ' GROUP BY r.user_id HAVING COUNT(DISTINCT r.id)>%s) ahead', args + [rolls])
        return q.fetchone()[0] + 1, rolls, dice, players

    def query(self, guild_id, options):
        base, args = self.where(guild_id, options)
        view = options['view']
        with self.connection_factory() as c:
            with c.cursor() as q:
                q.execute('SELECT COUNT(DISTINCT r.id),COUNT(*),COUNT(DISTINCT r.user_id),MIN(r.rolled_at),MAX(r.rolled_at)' + base, args)
                summary = q.fetchone()
                if view == 'top':
                    q.execute('SELECT r.user_id,COUNT(DISTINCT r.id),COUNT(*)' + base + ' GROUP BY r.user_id ORDER BY COUNT(DISTINCT r.id) DESC,r.user_id LIMIT 25', args)
                    return summary, (q.fetchall(), self.rank(q, guild_id, options, options.get('viewer')))
                if view in ('overview', 'player'):
                    q.execute('SELECT r.game_key,COUNT(DISTINCT r.id),COUNT(*)' + base + ' GROUP BY r.game_key ORDER BY COUNT(DISTINCT r.id) DESC,r.game_key', args)
                    games = q.fetchall()
                    if view == 'overview':
                        return summary, games
                    return summary, (games, self.rank(q, guild_id, options, options['user']))
                if view == 'activity':
                    q.execute('SELECT DATE(r.rolled_at),COUNT(DISTINCT r.id),COUNT(*)' + base + ' GROUP BY DATE(r.rolled_at) ORDER BY DATE(r.rolled_at) DESC LIMIT 90', args)
                    return summary, q.fetchall()
                columns = 'SELECT r.id,r.rolled_at,r.user_id,r.channel_id,r.game_key,r.modifier,d.die_index,d.dice_type,d.face_id,d.face_values'
                order = ' ORDER BY r.rolled_at DESC,r.id DESC,d.die_index'
                if view == 'recent':
                    # Pick whole rolls first so a large roll never pushes others off the list.
                    q.execute('SELECT r.id' + base + ' GROUP BY r.id ORDER BY MAX(r.rolled_at) DESC,r.id DESC LIMIT 10', args)
                    ids = [row[0] for row in q.fetchall()]
                    if not ids:
                        return summary, []
                    q.execute(columns + base + ' AND r.id IN (' + ','.join(['%s'] * len(ids)) + ')' + order, args + ids)
                    return summary, q.fetchall()
                if view == 'export':
                    q.execute(columns + base + order + ' LIMIT 1000', args)
                    return summary, q.fetchall()
                # Group numeric values in SQL rather than loading every historical die.
                q.execute('SELECT r.game_key,d.dice_type,d.face_id,d.face_values,COUNT(*)' + base + ' GROUP BY r.game_key,d.dice_type,d.face_id,d.face_values ORDER BY r.game_key,d.dice_type,d.face_id LIMIT 5001', args)
                groups = q.fetchall()
                if len(groups) > 5000:
                    raise ValueError('Too many distinct result definitions. Choose a shorter date range.')
                q.execute('SELECT r.game_key,d.dice_type,r.definition_snapshot,COUNT(*)' + base + ' GROUP BY r.game_key,d.dice_type,r.definition_snapshot LIMIT 5001', args)
                definitions = q.fetchall()
                if len(definitions) > 5000:
                    raise ValueError('Too many historical definitions. Choose a shorter date range.')
                expected = {}
                for game, kind, snapshot, count in definitions:
                    data = json.loads(snapshot)
                    if game == 'standard':
                        faces = [{'id': str(value), 'numOfFaces': 1} for value in range(1, int(kind[1:]) + 1)]
                    else:
                        faces = data['diceTypes'][kind]['faces']
                    total = sum(face['numOfFaces'] for face in faces)
                    for face in faces:
                        key = (game, kind, face.get('id', face.get('face')))
                        expected[key] = expected.get(key, 0) + count * face['numOfFaces'] / total
                return summary, (groups, expected)
