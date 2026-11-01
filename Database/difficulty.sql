-- This is the sql for updating difficulty of words once in the database. Can be run in supabase sql editor.
with ranked as (
  select id, ntile(3) over (order by frequency desc nulls last) as t from word
)
update word w set commonness = r.t from ranked r where r.id = w.id;

update word set hint_count = 0;
update word w set hint_count = h.c
from (
  select s.parent_word_id as id, count(*) as c
  from sub_word s join clue c on c.word_id = s.sub_word_id
  group by s.parent_word_id
) h where h.id = w.id;