-- Existing installations keep seed rows on re-seed. Update only the original
-- project-supplied wording, preserving editorial changes to each field.

UPDATE grants AS g
SET stipend_amount = regexp_replace(original.value, '(?<=[0-9]),(?=[0-9])', ' ', 'g')
FROM (VALUES
    ('seed-daad-research', '€1,300/oy'),
    ('seed-erasmus-mundus', '€1,400/oy'),
    ('seed-turkiye-burslari', 'Magistr ₺9,000 / PhD ₺12,000 oyiga'),
    ('seed-mext', '¥144,000–145,000/oy'),
    ('seed-gks-korea', '₩1,000,000–1,100,000/oy'),
    ('seed-csc-china', '¥3,000–3,500/oy'),
    ('seed-stipendium-hungaricum', 'HUF 43,700–140,000/oy'),
    ('seed-swiss-excellence', 'CHF 1,920/oy')
) AS original(source_id, value)
WHERE g.source_id = original.source_id AND g.stipend_amount = original.value;

UPDATE grants AS g
SET benefits = regexp_replace(original.value, '(?<=[0-9]),(?=[0-9])', ' ', 'g')
FROM (VALUES
    ('seed-daad-research', '€1,300/oy stipendiya, sug''urta, yo''l puli, til kursi, oilaviy nafaqa.'),
    ('seed-erasmus-mundus', 'To''liq o''qish puli, €1,400/oy, yo''l va viza xarajatlari, sug''urta.'),
    ('seed-mext', 'O''qish bepul, ¥144,000+/oy, aviachipta, viza yordami.'),
    ('seed-csc-china', 'O''qish bepul, yotoqxona, ¥3,000+/oy, sug''urta.'),
    ('seed-swiss-excellence', 'CHF 1,920/oy, o''qish puli, sug''urta, uy-joy nafaqasi, aviachipta.')
) AS original(source_id, value)
WHERE g.source_id = original.source_id AND g.benefits = original.value;

UPDATE grants AS g
SET requirements = regexp_replace(original.value, '(?<=[0-9]),(?=[0-9])', ' ', 'g')
FROM (VALUES
    ('seed-chevening', 'Bakalavr diplomi, 2 yil ish tajribasi (2,800 soat), 3 ta UK dasturiga ariza.')
) AS original(source_id, value)
WHERE g.source_id = original.source_id AND g.requirements = original.value;
