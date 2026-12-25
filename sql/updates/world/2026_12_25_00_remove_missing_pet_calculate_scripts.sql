-- Remove stale spell_script_names bindings for pet-scaling spell IDs that are not
-- present in the MoP 5.4.8 DBC. 19591/61013/61017 were inserted by
-- 2026_11_13_00_world.sql and produce startup "spell ... does not exist" warnings;
-- valid bindings for 35695 and 61697 remain.

DELETE FROM `spell_script_names`
WHERE `ScriptName` = 'spell_gen_pet_calculate'
  AND `spell_id` IN (19591, 61013, 61017);
