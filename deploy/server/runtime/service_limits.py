"""One durable permit per incoming session, including at most one report."""

import json
import sqlite3
import time
import uuid


class Ledger:
    def __init__(self, path, daily, monthly):
        if not 1 <= daily <= monthly <= 100000:
            raise ValueError("invalid limits")
        self.daily = daily
        self.monthly = monthly
        self.db = sqlite3.connect(path, timeout=1)
        self.db.execute("pragma synchronous=FULL")
        self.db.execute("""create table if not exists attempts (
           id integer primary key, call text not null, role text not null,
           issued integer not null, receipt text, unique(call,role))""")
        self.db.execute("create index if not exists period on attempts(role,issued)")

    def available(self, now=None):
        now = int(time.time()) if now is None else now
        day, month = self.db.execute(
            """select count(*) filter(where issued>=?), count(*)
        from attempts where role='live' and issued>=?""",
            (now - 86400, now - 30 * 86400),
        ).fetchone()
        return day < self.daily and month < self.monthly

    def claim(self, role, call, now=None):
        now = int(time.time()) if now is None else now
        if str(uuid.UUID(call)) != call or role not in ("report", "live"):
            raise ValueError("invalid claim")
        with self.db:
            self.db.execute("begin immediate")
            if role == "live":
                if not self.available(now):
                    raise ValueError("budget exhausted")
            elif not self.db.execute(
                """select 1 from attempts where call=? and role='live'
                    and issued between ? and ?""",
                (call, now - 86400, now),
            ).fetchone():
                raise ValueError("no matching live claim")
            try:
                return self.db.execute(
                    "insert into attempts(call,role,issued) values(?,?,?)",
                    (call, role, now),
                ).lastrowid
            except sqlite3.IntegrityError:
                raise ValueError("duplicate claim") from None

    def finish(self, claim, usage):
        with self.db:
            if (
                self.db.execute(
                    "update attempts set receipt=? where id=? and receipt is null",
                    (json.dumps(usage, allow_nan=False), claim),
                ).rowcount
                != 1
            ):
                raise ValueError("invalid receipt")

    def pending(self):
        return [
            r[0]
            for r in self.db.execute(
                "select id from attempts where receipt is null order by id"
            )
        ]
