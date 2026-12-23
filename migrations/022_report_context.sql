-- The caller transcript stays unchanged. Context follows its RLS and deletion.
alter table utterances add column assistant_before text
 check (octet_length(assistant_before) between 1 and 4096);
