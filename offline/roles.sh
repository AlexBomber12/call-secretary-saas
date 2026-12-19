#!/bin/sh
set -eu
psql --username postgres -v ON_ERROR_STOP=1 --dbname family_test <<'SQL'
\getenv api API_PASSWORD
\getenv voice VOICE_PASSWORD
alter role cs_api password :'api';
alter role cs_voice password :'voice';
SQL
