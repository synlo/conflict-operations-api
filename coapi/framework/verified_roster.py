"""Read an identity map without creating tables or granting privileges."""


def verified_roster(db, server, now):
    """Read the current links whose proof matches this account, game and server.

    Some stores create the verification table only on first redemption.
    Existing links require readable evidence. A database error must invalidate
    any cached permissions in the caller.
    """
    if db.execute("SELECT 1 FROM links LIMIT 1").fetchone() is None:
        return {}
    return dict(db.execute("""
        SELECT l.member, l.game FROM links l
        JOIN link_verified v ON l.member=v.member AND l.game=v.game
        WHERE v.server=? AND v.verified<=? ORDER BY l.member
        """, (server, now)))
