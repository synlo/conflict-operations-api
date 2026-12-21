"""Opt-in support dashboard and private delivery queue."""
from html import escape
from .funding import report, display_totals, shared_amounts

def page(db, month):
    totals = report(db, month)
    amounts = shared_amounts(db)
    def line(alias):
        cents = amounts.get(alias)
        detail = f" · USD {cents//100:,}.{cents%100:02d}" if cents else ""
        return "<li>" + escape(alias) + detail + "</li>"
    names = "".join(map(line, totals["recognition"])) or "<li>No public names yet</li>"
    current = " · ".join(map(escape, totals["monthlyNames"])) or "No names shared"
    amount, lifetime = display_totals(totals)
    goal = totals["goalCents"] / 100
    progress = "" if amount is None else (
        f'<strong>At least USD {amount:,} of {goal:,.0f} this month</strong>'
        f'<progress value="{min(amount,goal)}" max="{goal}" aria-label="Monthly funding goal"></progress>')
    raised = "" if lifetime is None else f"<br>At least USD {lifetime:,} raised since launch"
    return f"""<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Community support · Conflict Operations</title>
<style>
body{{margin:auto;padding:6vw;max-width:44rem;background:#151918;color:#f1e5c8;font:1rem/1.5 system-ui}}
h1{{font-size:1.8rem}} p{{max-width:37rem}} strong{{color:#e5ad48}}
progress{{width:100%;height:1.25rem;accent-color:#adb171}} li{{padding:.15rem 0}}
</style><main>
<p>Conflict Operations &nbsp; / &nbsp; {escape(month)} UTC</p>
<h1>Community support</h1>
{progress}
<p>{totals['monthlySupporters']} supporters this month · {totals['supporters']} overall{raised}</p>
<p>Totals are rounded down and shown only for groups of five or more.</p>
<p>Voluntary contributions help cover hosting, maintenance and development. Everyone gets the same gameplay access.</p>
<h2>This month</h2><p>{current}</p>
<h2>By months supported</h2><ol>{names}</ol>
<p>Only supporters who opt in appear here. Sharing an amount is optional and covers public contributions only.</p>
</main></html>"""


def queue(db, now):
    """Reserve one batch. A failed send needs reconciliation before another attempt."""
    db.execute("CREATE TABLE IF NOT EXISTS batches(id INTEGER PRIMARY KEY,refs TEXT UNIQUE,state TEXT)")
    with db:
        db.execute("BEGIN IMMEDIATE")
        rows = db.execute("SELECT t.ref,CASE WHEN v.mentions=1 AND p.ref IS NOT NULL THEN r.alias END "
                          "FROM thanks t JOIN credits c ON c.ref=t.ref LEFT JOIN public_support p ON p.ref=t.ref "
                          "LEFT JOIN recognition r ON r.member=c.member LEFT JOIN recognition_choices v "
                          "ON v.member=r.member AND v.alias=r.alias COLLATE BINARY "
                          "WHERE c.refunded=0 AND t.due<=? ORDER BY t.due,t.ref LIMIT 20", (now,)).fetchall()
        if not rows:
            return None
        key = db.execute("INSERT INTO batches(refs,state) VALUES(?,'reserved')",
                         (" ".join(row[0] for row in rows),)).lastrowid
        db.executemany("DELETE FROM thanks WHERE ref=?", [(r[0],) for r in rows])
        names = sorted({row[1] for row in rows if row[1]}, key=str.casefold)
        greeting = "Thank you" + (", " + ", ".join(names) if names else "") + "!"
        return key, f"**{greeting}** Your support helps keep Conflict Operations running."
