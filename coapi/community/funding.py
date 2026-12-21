"""Private USD ledger. Discord identity must come from a verified provider binding."""
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import hashlib
import hmac
import json
import re

TIERS = {"Bronze": 300, "Silver": 700, "Gold": 1500, "Angel": 3000}


def install(db):
    db.executescript("""
    CREATE TABLE IF NOT EXISTS credits(ref TEXT PRIMARY KEY, member TEXT, cents INTEGER, month TEXT,
        tier TEXT, refunded INTEGER DEFAULT 0, paid_until INTEGER DEFAULT 0);
    CREATE TABLE IF NOT EXISTS recognition(member TEXT PRIMARY KEY, alias TEXT UNIQUE COLLATE NOCASE);
    CREATE TABLE IF NOT EXISTS public_support(ref TEXT PRIMARY KEY);
    CREATE TABLE IF NOT EXISTS recognition_choices(member TEXT PRIMARY KEY, alias TEXT NOT NULL,
        amounts INTEGER NOT NULL, mentions INTEGER NOT NULL);
    CREATE TABLE IF NOT EXISTS thanks(ref TEXT PRIMARY KEY, due INTEGER);
    """)


def ref(value):
    return hashlib.sha256(value.encode()).hexdigest()


def receive(db, data, verification, member, now):
    """Pass the decoded 'data' form field. Store no emails, notes or provider names."""
    if len(data) > 65536 or len(verification) < 24:
        raise ValueError("VERIFICATION")
    event = json.loads(data)
    if not hmac.compare_digest(event["verification_token"], verification):
        raise ValueError("VERIFICATION")
    if event["currency"] != "USD" or event["type"] not in ("Donation", "Subscription"):
        raise ValueError("PAYMENT_KIND")
    if event.get("is_test") or event.get("test") or not member:
        raise ValueError("UNVERIFIED")
    price = str(event["amount"])
    if not re.fullmatch(r"[0-9]{1,7}(\.[0-9]{1,2})?", price):
        raise ValueError("AMOUNT")
    cents = int(Decimal(price) * 100)
    if cents < 1:
        raise ValueError("AMOUNT")
    tier = event.get("tier_name") if event["type"] == "Subscription" else ""
    if event["type"] == "Subscription" and (tier not in TIERS or cents < TIERS[tier]):
        raise ValueError("TIER")
    when = datetime.fromisoformat(event["timestamp"].replace("Z", "+00:00"))
    if when.tzinfo is None or when.timestamp() > now + 300:
        raise ValueError("TIMESTAMP")
    month = when.astimezone(timezone.utc).strftime("%Y-%m")
    transaction = event["kofi_transaction_id"]
    if not transaction or not isinstance(transaction, str):
        raise ValueError("RECEIPT")
    key = ref(transaction)
    with db:
        added = db.execute("INSERT OR IGNORE INTO credits(ref,member,cents,month,tier) VALUES(?,?,?,?,?)",
                           (key, member, cents, month, tier)).rowcount
        if added:
            db.execute("INSERT INTO thanks VALUES(?,?)", (key, now + 300))
            if event.get("is_public") is True:
                db.execute("INSERT INTO public_support VALUES(?)", (key,))
        elif db.execute("SELECT member,cents,month,tier FROM credits WHERE ref=?", (key,)).fetchone() != (
                member, cents, month, tier):
            raise ValueError("CONFLICTING_RECEIPT")
        elif event.get("is_public") is not True:
            db.execute("DELETE FROM public_support WHERE ref=?", (key,))
        return bool(added)


def settle(db, transaction, paid_until=0, refunded=False):
    """Apply the provider's confirmed paid-through time or a refund."""
    with db:
        key = ref(transaction)
        if not db.execute("UPDATE credits SET paid_until=?,refunded=max(refunded,?) WHERE ref=?",
                          (int(paid_until), int(refunded), key)).rowcount:
            raise ValueError("UNKNOWN_RECEIPT")
        if refunded:
            db.execute("DELETE FROM thanks WHERE ref=?", (key,))


def recognize(db, member, alias=None):
    if alias and not re.fullmatch(r"[A-Za-z0-9][ A-Za-z0-9-]{0,27}", alias):
        raise ValueError("ALIAS")
    with db:
        db.execute("DELETE FROM recognition_choices WHERE member=?", (member,))
        db.execute("DELETE FROM recognition WHERE member=?", (member,))
        if alias:
            db.execute("INSERT INTO recognition VALUES(?,?)", (member, alias))


def visibility(db, member, alias, *, amounts=False, mentions=False):
    """Apply a verified member's choice only to the alias they saw."""
    if type(amounts) is not bool or type(mentions) is not bool:
        raise ValueError("CHOICE")
    with db:
        updated = db.execute(
            "INSERT OR REPLACE INTO recognition_choices SELECT member,alias,?,? "
            "FROM recognition WHERE member=? AND alias=? COLLATE BINARY",
            (amounts, mentions, member, alias))
        if updated.rowcount != 1:
            raise ValueError("ALIAS_CHANGED")


def shared_amounts(db):
    return dict(db.execute(
        "SELECT r.alias,sum(c.cents) FROM credits c JOIN public_support p ON c.ref=p.ref "
        "JOIN recognition r ON r.member=c.member JOIN recognition_choices v "
        "ON v.member=r.member AND v.alias=r.alias COLLATE BINARY "
        "WHERE v.amounts=1 AND c.refunded=0 GROUP BY r.member,r.alias HAVING sum(c.cents)>0"))


def roles(db, member, now):
    rows = db.execute("SELECT tier,paid_until FROM credits WHERE member=? AND refunded=0", (member,)).fetchall()
    active = [tier for tier, until in rows if tier and until > now]
    result = {"Supporter"} if any(not tier for tier, _ in rows) else set()
    if active:
        result.add(max(active, key=TIERS.get) + " Supporter")
    return result


def report(db, month):
    total, current, people, monthly = db.execute(
        "SELECT coalesce(sum(cents),0),coalesce(sum(CASE WHEN month=? THEN cents END),0),"
        "count(distinct member),count(distinct CASE WHEN month=? THEN member END) FROM credits WHERE refunded=0",
        (month, month)).fetchone()
    names = db.execute("SELECT alias FROM credits JOIN recognition USING(member) WHERE refunded=0 AND month=? "
                       "GROUP BY alias ORDER BY alias COLLATE NOCASE", (month,)).fetchall()
    lifetime = db.execute("SELECT alias FROM credits JOIN recognition USING(member) WHERE refunded=0 "
                          "GROUP BY alias ORDER BY count(distinct month) DESC,min(month),alias COLLATE NOCASE").fetchall()
    return dict(month=month, goalCents=10000, lifetimeCents=total, monthlyCents=current,
                supporters=people, monthlySupporters=monthly, monthlyNames=[x[0] for x in names],
                recognition=[x[0] for x in lifetime])


def display_totals(row):
    """Do not publish receipts or amounts that describe a small cohort."""
    def amount(key, count):
        if row[count] < 5:
            return None
        return row[key] // 1000 * 10

    return amount("monthlyCents", "monthlySupporters"), amount("lifetimeCents", "supporters")


def summary(report):
    current, total = display_totals(report)
    lines = ["**Community support**", f"{report['monthlySupporters']} supporters this month"]
    if current is not None:
        lines.append(f"At least USD {current:,} toward the monthly goal of USD {report['goalCents']/100:,.0f}")
    if total is not None:
        lines.append(f"At least USD {total:,} raised overall")
    lines.append("Totals are rounded down and shown only for groups of five or more.")
    return "\n".join(lines)
