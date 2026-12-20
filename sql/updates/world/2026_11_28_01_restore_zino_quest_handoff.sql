-- Zino Landfall handoff, adapted from 1LineAtaTime PR #70.
-- Apply only to the verified legacy state. Custom templates/phases are skipped.
-- The database must be quiescent; review the archive and postflight before use.
CREATE TABLE IF NOT EXISTS `zino_20261128_state_archive` (
  `entry` MEDIUMINT UNSIGNED NOT NULL,
  `guid` INT UNSIGNED NOT NULL,
  `faction` SMALLINT UNSIGNED NOT NULL,
  `npcflag` BIGINT UNSIGNED NOT NULL,
  `unit_flags` INT UNSIGNED NOT NULL,
  `phaseMask` INT UNSIGNED NOT NULL,
  `phaseId` INT UNSIGNED NOT NULL,
  `phaseGroup` INT UNSIGNED NOT NULL,
  `recorded_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`entry`,`guid`)
) ENGINE=InnoDB;
CREATE TABLE IF NOT EXISTS `zino_20261128_links_archive` (
  `kind` ENUM('starter','ender') NOT NULL,
  `id` MEDIUMINT UNSIGNED NOT NULL,
  `quest` MEDIUMINT UNSIGNED NOT NULL,
  `recorded_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`kind`,`id`,`quest`)
) ENGINE=InnoDB;
SET @loa_zino_engines_ok = (SELECT COUNT(*) = 6 FROM information_schema.tables
  WHERE table_schema = DATABASE() AND table_name IN ('creature_template','creature',
    'creature_queststarter','creature_questender','zino_20261128_state_archive','zino_20261128_links_archive')
    AND engine = 'InnoDB');
DROP TEMPORARY TABLE IF EXISTS `loa_zino_engine_check`;
CREATE TEMPORARY TABLE `loa_zino_engine_check` (`engine_ok` TINYINT NOT NULL);
INSERT INTO `loa_zino_engine_check` VALUES (IF(@loa_zino_engines_ok, 1, NULL));
DROP TEMPORARY TABLE `loa_zino_engine_check`;
START TRANSACTION;
INSERT IGNORE INTO `zino_20261128_state_archive`
  (`entry`,`guid`,`faction`,`npcflag`,`unit_flags`,`phaseMask`,`phaseId`,`phaseGroup`)
SELECT ct.`entry`, c.`guid`, ct.`faction`, ct.`npcflag`, ct.`unit_flags`, c.`phaseMask`, c.`phaseId`, c.`phaseGroup`
FROM `creature_template` ct JOIN `creature` c ON c.`id`=ct.`entry`
WHERE @loa_zino_engines_ok AND ct.`entry`=67534 AND ct.`faction`=14 AND ct.`npcflag`=0 AND ct.`unit_flags`=0
  AND c.`guid`=520234 AND c.`map`=870 AND c.`phaseMask`=1 AND c.`phaseId`=0 AND c.`phaseGroup`=0
  AND EXISTS (SELECT 1 FROM `quest_template` WHERE `ID`=32138)
  AND EXISTS (SELECT 1 FROM `quest_template` WHERE `ID`=32139)
  AND EXISTS (SELECT 1 FROM `creature_queststarter` WHERE `id`=67535 AND `quest`=32138)
  AND EXISTS (SELECT 1 FROM `quest_template_addon` WHERE `ID`=32138 AND `NextQuestID`=32139)
  AND EXISTS (SELECT 1 FROM `quest_template_addon` WHERE `ID`=32139 AND `PrevQuestID`=32138)
  AND EXISTS (SELECT 1 FROM `creature` t WHERE t.`id`=67535 AND t.`map`=870 AND (t.`phaseMask` & 4) <> 0)
  AND NOT EXISTS (SELECT 1 FROM `game_event_creature` WHERE `guid`=c.`guid`)
  AND NOT EXISTS (SELECT 1 FROM `pool_creature` WHERE `guid`=c.`guid`);

UPDATE `creature_template` ct
JOIN `zino_20261128_state_archive` a ON a.`entry`=ct.`entry` AND a.`entry`=67534 AND a.`guid`=520234
JOIN `creature` c ON c.`guid`=a.`guid` AND c.`id`=a.`entry`
SET ct.`faction`=83, ct.`npcflag`=ct.`npcflag` | 2, ct.`unit_flags`=ct.`unit_flags` | 33536
WHERE @loa_zino_engines_ok AND ct.`faction`=a.`faction` AND ct.`npcflag`=a.`npcflag` AND ct.`unit_flags`=a.`unit_flags`
  AND c.`phaseMask`=a.`phaseMask` AND c.`phaseId`=a.`phaseId` AND c.`phaseGroup`=a.`phaseGroup`;
UPDATE `creature` c
JOIN `zino_20261128_state_archive` a ON a.`guid`=c.`guid` AND a.`entry`=c.`id` AND a.`entry`=67534 AND a.`guid`=520234
JOIN `creature_template` ct ON ct.`entry`=a.`entry`
SET c.`phaseMask`=4
WHERE @loa_zino_engines_ok AND c.`phaseMask`=a.`phaseMask` AND c.`phaseId`=a.`phaseId` AND c.`phaseGroup`=a.`phaseGroup`
  AND ct.`faction`=83 AND ct.`npcflag`=(a.`npcflag` | 2) AND ct.`unit_flags`=(a.`unit_flags` | 33536);

INSERT IGNORE INTO `zino_20261128_links_archive` (`kind`,`id`,`quest`)
SELECT 'starter',67534,32139 FROM `zino_20261128_state_archive` a
JOIN `creature_template` ct ON ct.`entry`=a.`entry` AND ct.`faction`=83 AND ct.`npcflag`=(a.`npcflag` | 2) AND ct.`unit_flags`=(a.`unit_flags` | 33536)
JOIN `creature` c ON c.`guid`=a.`guid` AND c.`id`=a.`entry` AND c.`phaseMask`=4 AND c.`phaseId`=a.`phaseId` AND c.`phaseGroup`=a.`phaseGroup`
WHERE @loa_zino_engines_ok AND a.`entry`=67534 AND a.`guid`=520234
  AND NOT EXISTS (SELECT 1 FROM `creature_queststarter` WHERE `id`=67534 AND `quest`=32139);
INSERT IGNORE INTO `zino_20261128_links_archive` (`kind`,`id`,`quest`)
SELECT 'ender',67534, q.`quest` FROM (SELECT 32138 AS `quest` UNION ALL SELECT 32139) q
JOIN `zino_20261128_state_archive` a ON a.`entry`=67534 AND a.`guid`=520234
JOIN `creature_template` ct ON ct.`entry`=a.`entry` AND ct.`faction`=83 AND ct.`npcflag`=(a.`npcflag` | 2) AND ct.`unit_flags`=(a.`unit_flags` | 33536)
JOIN `creature` c ON c.`guid`=a.`guid` AND c.`id`=a.`entry` AND c.`phaseMask`=4 AND c.`phaseId`=a.`phaseId` AND c.`phaseGroup`=a.`phaseGroup`
WHERE @loa_zino_engines_ok AND NOT EXISTS (SELECT 1 FROM `creature_questender` WHERE `id`=67534 AND `quest`=q.`quest`);
INSERT IGNORE INTO `creature_queststarter` (`id`,`quest`)
SELECT l.`id`,l.`quest` FROM `zino_20261128_links_archive` l
JOIN `zino_20261128_state_archive` a ON a.`entry`=l.`id`
JOIN `creature_template` ct ON ct.`entry`=a.`entry` AND ct.`faction`=83 AND ct.`npcflag`=(a.`npcflag` | 2) AND ct.`unit_flags`=(a.`unit_flags` | 33536)
JOIN `creature` c ON c.`guid`=a.`guid` AND c.`id`=a.`entry` AND c.`phaseMask`=4 AND c.`phaseId`=a.`phaseId` AND c.`phaseGroup`=a.`phaseGroup`
WHERE @loa_zino_engines_ok AND l.`kind`='starter' AND l.`id`=67534 AND l.`quest`=32139 AND a.`guid`=520234;
INSERT IGNORE INTO `creature_questender` (`id`,`quest`)
SELECT l.`id`,l.`quest` FROM `zino_20261128_links_archive` l
JOIN `zino_20261128_state_archive` a ON a.`entry`=l.`id`
JOIN `creature_template` ct ON ct.`entry`=a.`entry` AND ct.`faction`=83 AND ct.`npcflag`=(a.`npcflag` | 2) AND ct.`unit_flags`=(a.`unit_flags` | 33536)
JOIN `creature` c ON c.`guid`=a.`guid` AND c.`id`=a.`entry` AND c.`phaseMask`=4 AND c.`phaseId`=a.`phaseId` AND c.`phaseGroup`=a.`phaseGroup`
WHERE @loa_zino_engines_ok AND l.`kind`='ender' AND l.`id`=67534 AND l.`quest` IN (32138,32139) AND a.`guid`=520234;
COMMIT;
