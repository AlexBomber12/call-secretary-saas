-- The first call and two swapped controls precede the positives.
with runs as (
 select row_number() over(order by started)-4 n,started,ended,ws from calls
), triples as (
 select n/3 as batch from runs where n between 0 and 98 group by n/3
 having count(distinct ws)=3 and max(started)<min(ended)
)
select count(*) from triples;
