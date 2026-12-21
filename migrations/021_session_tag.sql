-- Match a provider closure record without retaining a raw session identifier.
-- Absence means unknown, never permission to release a blocked session.
alter table slots add column session_tag text
    check (session_tag is null or session_tag ~ '^[0-9a-f]{64}$');
