"""The marina's newsletter: subscribers, issues and sending lists."""

from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date

from marina import storage

BATCH = 50
TOPICS = ("news", "events", "works")

SCHEMA = """
CREATE TABLE IF NOT EXISTS newsletter_subscribers (
    email TEXT PRIMARY KEY, topics TEXT, consented_on TEXT, consent_source TEXT,
    withdrawn_on TEXT);
CREATE TABLE IF NOT EXISTS newsletter_issues (
    id INTEGER PRIMARY KEY, topic TEXT, subject TEXT, body TEXT, written_on TEXT, sent_on TEXT);
"""

FOOTER = "To stop these letters, reply with the word STOP."


class NewsletterError(ValueError):
    """A subscription or an issue that has to be refused."""


@dataclass(frozen=True)
class Subscriber:
    email: str
    topics: tuple[str, ...]
    consented_on: date
    consent_source: str


@dataclass(frozen=True)
class Issue:
    id: int
    topic: str
    subject: str
    body: str
    sent_on: date | None


@contextmanager
def _connect():
    """A connection with the newsletter's tables.

    Side effects: database
    """
    with storage.connect() as db:
        db.executescript(SCHEMA)
        yield db


def clean_email(email: str) -> str:
    """An address in lower case without surrounding space.

    Side effects: none
    """
    cleaned = email.strip().lower()
    name, at, domain = cleaned.partition("@")

    if not (name and at and "." in domain):
        raise NewsletterError(f"{email!r} is not an e-mail address")

    return cleaned


def subscribe(email: str, topics: list[str], source: str, day: date) -> None:
    """Add a subscriber, or renew their consent.

    The anti-spam law puts the burden of proof on the sender: for every address the marina must
    show when and how its owner agreed. A subscription without a stated source is refused.

    Side effects: database
    """
    chosen = sorted(set(topics))

    if not source.strip():
        raise NewsletterError("say where the consent was given")

    if not chosen or not set(chosen) <= set(TOPICS):
        raise NewsletterError(f"topics are {', '.join(TOPICS)}")

    with _connect() as db:
        db.execute("INSERT OR REPLACE INTO newsletter_subscribers VALUES (?, ?, ?, ?, NULL)",
                   (clean_email(email), ",".join(chosen), day.isoformat(), source))


def unsubscribe(email: str, day: date) -> None:
    """Withdraw an address's consent.

    Side effects: database
    """
    with _connect() as db:
        changed = db.execute("UPDATE newsletter_subscribers SET withdrawn_on = ? "
                             "WHERE email = ? AND withdrawn_on IS NULL",
                             (day.isoformat(), clean_email(email))).rowcount

    if not changed:
        raise NewsletterError(f"{email} is not subscribed")


def subscribers(topic: str) -> list[Subscriber]:
    """Those who currently want a topic, by address.

    Side effects: database
    """
    with _connect() as db:
        rows = db.execute("SELECT * FROM newsletter_subscribers WHERE withdrawn_on IS NULL "
                          "ORDER BY email").fetchall()

    return [Subscriber(row["email"], tuple(row["topics"].split(",")),
                       date.fromisoformat(row["consented_on"]), row["consent_source"])
            for row in rows if topic in row["topics"].split(",")]


def batches(addresses: list[str]) -> list[list[str]]:
    """Addresses cut into sendable groups.

    The mail provider silently drops a message with more than 50 recipients and marks the sender
    as a spammer for a week. A list is always cut into groups of at most 50.

    Side effects: none
    Ensures: all(len(group) <= BATCH for group in result)
    Ensures: sum(len(group) for group in result) == len(addresses)
    """
    return [addresses[start:start + BATCH] for start in range(0, len(addresses), BATCH)]


def draft(topic: str, subject: str, body: str, day: date) -> int:
    """Save a letter to be sent later.

    Side effects: database
    """
    if topic not in TOPICS:
        raise NewsletterError(f"no topic {topic}")

    if not subject.strip() or not body.strip():
        raise NewsletterError("a letter needs a subject and a text")

    with _connect() as db:
        return db.execute("INSERT INTO newsletter_issues (topic, subject, body, written_on) "
                          "VALUES (?, ?, ?, ?)",
                          (topic, subject, body, day.isoformat())).lastrowid


def issue(issue_id: int) -> Issue:
    """Look up a letter.

    Side effects: database
    """
    with _connect() as db:
        row = db.execute("SELECT * FROM newsletter_issues WHERE id = ?", (issue_id,)).fetchone()

    if row is None:
        raise NewsletterError(f"no letter {issue_id}")

    sent_on = date.fromisoformat(row["sent_on"]) if row["sent_on"] else None

    return Issue(row["id"], row["topic"], row["subject"], row["body"], sent_on)


def with_footer(body: str) -> str:
    """A letter's text with the way out at the end.

    Side effects: none
    Ensures: result.endswith(FOOTER)
    """
    return f"{body.rstrip()}\n\n{FOOTER}"


def send(issue_id: int, day: date) -> list[list[str]]:
    """Mark a letter as sent and return the groups to send it to.

    Side effects: database
    """
    letter = issue(issue_id)

    if letter.sent_on:
        raise NewsletterError(f"letter {issue_id} went out on {letter.sent_on}")

    groups = batches([s.email for s in subscribers(letter.topic)])

    with _connect() as db:
        db.execute("UPDATE newsletter_issues SET sent_on = ? WHERE id = ?",
                   (day.isoformat(), issue_id))

    return groups
