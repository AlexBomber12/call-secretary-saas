# SERVER · API and voice upgrade to 2da0c6a

Only for the operator installation with the existing invitation web release and
domain login. Keep the line off. Do not combine with another release, a line
test, or a full Compose restart. Confirm your recovery point independently.
This procedure creates no database backup.

* Stage a verified copy of `backend_release.py` as root at
  `/opt/cs-operator/backend-028/job.py` in a new private directory (0700).
  Use a detached systemd service named `hello-backend-028` with that working
  directory and `/usr/bin/python3 -IB /opt/cs-operator/backend-028/job.py install`.
  Preserve that directory and the preceding releases.
* The source is the locally retained, pinned GitHub archive for the web release.
  Image builds may download build dependencies. The release checks metadata
  for the expected 027 schema and an inactive controller, preserves the
  existing two images, then stops only API and voice. Expect a brief login
  and API outage. PostgreSQL stays running. Migration 028 and both SQL guards
  run in one transaction. The database server image stays unchanged.
* Success requires the READY line, a fresh voice heartbeat, line off, matching
  schema, preserved service IDs, and origin and public access checks.
  After disconnect inspect `journalctl -u hello-backend-028 --no-pager -o cat`.
  Never blindly replay. A stopped service with no READY or RESTORED line needs
  investigation before another action.
* During a failed switch the installer attempts to recreate both previous
  binaries. After a host crash or an unsuccessful recovery, first confirm the
  unit is no longer running, the original dependencies are intact, the line
  is off and the receipt exists. From the release directory run
  `/usr/bin/python3 -IB /opt/cs-operator/backend-028/job.py rollback` as root
  to restore the saved pair, subject to the same deployment guards.
  Committed schema additions remain. No down migration is provided.
* Keep `new.json` (or `old.json` after recovery) as the **last** Compose
  overlay on future maintenance commands using this release's full file list.
  Older installation scripts reference earlier images. Avoid unscoped
  `compose up`. Do not prune saved images or volumes.
