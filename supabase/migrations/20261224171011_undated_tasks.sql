-- Some syllabi leave dates for later ("announced in class", "see Canvas")
alter table tasks alter column due_date drop not null;
