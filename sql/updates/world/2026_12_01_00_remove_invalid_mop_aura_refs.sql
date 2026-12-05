-- 421177 and 421175 are Retail spell IDs and are absent from the MoP 5.4.8 DBC.
-- Remove only these exact tokens; preserve any other addon auras on the same row.
UPDATE `creature_addon`
SET `auras` = TRIM(REPLACE(REPLACE(CONCAT(' ', COALESCE(`auras`, ''), ' '), ' 421177 ', ' '), ' 421175 ', ' '))
WHERE CONCAT(' ', COALESCE(`auras`, ''), ' ') LIKE '% 421177 %'
   OR CONCAT(' ', COALESCE(`auras`, ''), ' ') LIKE '% 421175 %';

UPDATE `creature_template_addon`
SET `auras` = TRIM(REPLACE(REPLACE(CONCAT(' ', COALESCE(`auras`, ''), ' '), ' 421177 ', ' '), ' 421175 ', ' '))
WHERE CONCAT(' ', COALESCE(`auras`, ''), ' ') LIKE '% 421177 %'
   OR CONCAT(' ', COALESCE(`auras`, ''), ' ') LIKE '% 421175 %';
