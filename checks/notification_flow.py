"""Synthetic-only Telegram boundary. Never contact an external bot."""

import base64
import hashlib
import json
import re
import secrets
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class Notifications:
    def __init__(self, project, docker, sql, node, uid, admin, until, subject='member'):
        assert subject in ('member','operator-lab','m2')
        self.name = project + "-bot"
        self.model = project + "-relay"
        self.docker, self.sql, self.node, self.uid, self.admin, self.until = (
            docker,
            sql,
            node,
            uid,
            admin,
            until,
        )
        self.other = secrets.token_urlsafe(32)
        digest = (
            base64.urlsafe_b64encode(hashlib.sha256(self.other.encode()).digest())
            .decode()
            .rstrip("=")
        )
        sql(
            f"insert into sessions(token,uid) select '{digest}',id from accounts where sub='{subject}'"
        )
        docker(
            "run",
            "-d",
            "--name",
            self.name,
            "--network",
            "none",
            "--read-only",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges",
            "--pids-limit=32",
            "--memory=128m",
            "--tmpfs",
            "/fixture:rw,noexec,nosuid,nodev,size=2m",
            "-v",
            project + "_telegram_ipc:/bot",
            "--entrypoint",
            "python3",
            project + "-models",
            "-IuB",
            "/offline/bot_peer.py",
        )
        until(
            lambda: (
                docker(
                    "exec", self.name, "test", "-S", "/bot/bot.sock", check=False
                ).returncode
                == 0
            ),
            12,
        )

        import runpy
        probe=runpy.run_path(str(ROOT/"deploy/server/telegram_release.py"))["RELAY_CHECK"]
        assert docker("exec","-i",self.name,"python3","-IB","-c",probe,stdin="123456:"+"x"*35).stdout.strip()=="DemoSaaSBot"

    def ui(self, action, code="", full=False):
        result = self.node(
            (ROOT / "checks/server_telegram.mjs").read_text(),
            json.dumps(
                {
                    "cookie": self.other if action == "foreign" else self.uid,
                    "action": action,
                    "code": code,
                    "full": full,
                }
            ),
        )
        token = None
        for row in result.splitlines():
            label, raw = row.split()
            if label == "start":
                assert re.fullmatch(r"[\w-]{43}", raw)
                token = raw
            else:
                assert re.fullmatch(r"(begin|finish|unknown)(390|1366)", label)
                (ROOT / ("telegram-" + label + ".png")).write_bytes(
                    base64.b64decode(raw, validate=True)
                )
        return token

    def read(self, name):
        return self.docker(
            "exec", self.name, "cat", "/fixture/" + name, check=False
        ).stdout.strip()

    def link(self, full):
        token = self.ui("begin")
        chat = 4002 if full else 4001

        def entry(i, n, sender, kind="private"):
            return {
                "update_id": (100 if full else 0) + i,
                "message": {
                    "chat": {"type": kind, "id": n},
                    "from": {"id": sender, "is_bot": False},
                    "text": "/start " + token,
                },
            }

        updates = [
            entry(1, 4100, 4100, "group"),
            entry(2, 4100, 4101),
            entry(3, chat, chat),
            entry(4, 4100, 4100),
        ]
        self.docker(
            "exec",
            "-i",
            self.name,
            "sh",
            "-c",
            "cat >/fixture/temp && mv /fixture/temp /fixture/input",
            stdin=json.dumps(updates),
        )
        self.until(lambda: bool(self.read(str(chat))), 12)
        code = self.read(str(chat))
        assert re.fullmatch("[0-9]{6}", code) and not self.read("4100")
        self.ui("foreign", code)
        self.ui("finish", code, full)
        assert (
            self.sql(
                f"select count(*) from bindings where chat={chat} and confirmed and full_text={str(full).lower()} and revoked is null"
            )
            == "1"
        )
        print(
            "PASS private pairing, group, foreign sender, replay, different session and bad code rejected; full=",
            full,
            flush=True,
        )

    def first(self):
        self.until(
            lambda: (
                self.sql("select count(*) from jobs where state='sent' and attempts=2")
                == "1"
            )
        )
        assert self.read("received").splitlines() == [
            "4001 code",
            "4001 test",
            "4001 generic",
            "4001 generic",
        ]
        self.ui("disconnect")
        assert self.sql("select count(*) from bindings where revoked is null") == "0"
        print(
            "PASS test, throttle, generic only, 429 bounded retry, disconnect",
            flush=True,
        )

    def second(self):
        self.until(
            lambda: (
                self.sql(
                    "select count(*) from jobs where state='unknown' and attempts=1"
                )
                == "1"
            )
        )
        assert self.sql("select count(*) from outbox") == "2"
        assert self.sql("select count(*) from jobs") == "2"
        assert (
            self.sql("select count(*) from jobs where state='sent' and attempts=2")
            == "1"
        )
        assert (
            self.docker(
                "exec",
                self.model,
                "python3",
                "-c",
                "import sqlite3;print(sqlite3.connect('/report/fixture.sqlite').execute('select count(*),count(receipt),count(distinct call) from attempts').fetchone())",
            ).stdout.strip()
            == "(4, 4, 2)"
        )

    def restart(self, hold=90000):
        # A restarted provider must preserve the exhausted allowance.
        self.docker("restart", self.model)
        self.until(
            lambda: (
                self.docker(
                    "exec",
                    self.model,
                    "python3",
                    "-c",
                    "import socket;s=socket.socket(socket.AF_UNIX);s.connect('/live/live.sock');s.sendall(b'GET /admit HTTP/1.0\\r\\n\\r\\n');assert b' 503 ' in s.recv(64)",
                    check=False,
                ).returncode
                == 0
            ),
            15,
        )
        self.ui("unknown")
        self.node(
            (ROOT / "checks/server_telegram.mjs").read_text(),
            json.dumps({"cookie": self.admin, "action": "settle", "hold":hold}),
        )
        assert (
            self.sql("select count(*) from slots where hold=0 and spent=20000") == "1"
        )
        assert (
            self.sql(f"select count(*) from slots where hold={hold} and spent=0") == "1"
        )
        print(
            "PASS scoped settlement, preview, changed amount and replay rejected",
            flush=True,
        )
        assert (
            self.sql("select count(*) from jobs where state='unknown' and attempts=1")
            == "1"
        )
        self.ui("disconnect")
        assert self.read("received").splitlines() == [
            "4001 code",
            "4001 test",
            "4001 generic",
            "4001 generic",
            "4002 code",
            "4002 full",
        ]
        assert self.sql("select count(*) from bindings where revoked is null") == "0"
        print(
            "PASS explicit report, lost acknowledgement visible after restart, no duplicate, two model pairs accounted",
            flush=True,
        )
