#!/bin/sh
set -eu
psql --username postgres -v ON_ERROR_STOP=1 --dbname checkpoint_test <<'SQL'
\getenv writer CHECKPOINT_PASSWORD
alter role cs_checkpoint password :'writer';
SQL
