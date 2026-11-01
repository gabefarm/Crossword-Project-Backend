--This checks to make sure the tables meet the requirements and rules made for them.
-- totals
select count(*) from word;
select count(*) from sub_word;
select count(*) from clue;

-- CARPET should show CAR (0-3) and PET (3-6), if both are in your list
select s.start_offset, s.end_offset, sub.text
from sub_word s
join word p   on p.id   = s.parent_word_id
join word sub on sub.id = s.sub_word_id
where p.text = 'CARPET';

-- rule check: parents of length 4-5 should only show sub_len 3
select p.length as parent_len, sub.length as sub_len, count(*)
from sub_word s
join word p   on p.id   = s.parent_word_id
join word sub on sub.id = s.sub_word_id
group by 1, 2 order by 1, 2;

-- cap check: max subwords per parent length (expect 1, 1, 2, 2, 2, 3...)
select p.length, max(c.n) as max_subwords
from word p join (select parent_word_id, count(*) n from sub_word group by 1) c
  on c.parent_word_id = p.id
group by p.length order by p.length;

-- Easy pool size by length
select length, count(*) from word
where commonness = 1 and hint_count > 0 and length <= 8
group by length order by length;