-- Read-only. Requires all three migration archive tables to exist in the selected DB.
-- Inspect skipped candidates and retained rollback rows; no automatic changes.
SELECT 'golden_archive' AS source, `kind`,`id`,`quest`,`recorded_at`
FROM `golden_lotus_20261128_inserted_archive` ORDER BY `kind`,`id`,`quest`;
SELECT 'starter' AS kind,`id`,`quest` FROM `creature_queststarter`
WHERE (`id`,`quest`) IN ((58819,30191),(59338,30194),(58820,30195),(58818,30231),
                         (59338,30263),(58911,30296),(58911,30297),(58919,30444),(67534,32139))
UNION ALL
SELECT 'ender',`id`,`quest` FROM `creature_questender`
WHERE (`id`,`quest`) IN ((58819,30191),(58820,30195),(58818,30231),(58911,30297),
                         (58919,30444),(67534,32138),(67534,32139)) ORDER BY kind,id,quest;
SELECT * FROM `zino_20261128_state_archive`;
SELECT * FROM `zino_20261128_links_archive` ORDER BY `kind`,`id`,`quest`;
SELECT `entry`,`faction`,`npcflag`,`unit_flags` FROM `creature_template` WHERE `entry`=67534;
SELECT `guid`,`id`,`map`,`phaseMask`,`phaseId`,`phaseGroup` FROM `creature` WHERE `guid`=520234;
SELECT * FROM `timeless_healer_20261128_inserted_archive` WHERE `guid`=5310650;
SELECT * FROM `creature` WHERE `guid`=5310650;
