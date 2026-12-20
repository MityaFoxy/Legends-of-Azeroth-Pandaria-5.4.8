-- Quiescent DB only. Restore only the exact values written by this migration.
-- Retained state archive rows indicate a mismatch that needs manual review.
SET @loa_zino_engines_ok = (SELECT COUNT(*) = 6 FROM information_schema.tables
  WHERE table_schema = DATABASE() AND table_name IN ('creature_template','creature',
    'creature_queststarter','creature_questender','zino_20261128_state_archive','zino_20261128_links_archive')
    AND engine = 'InnoDB');
DROP TEMPORARY TABLE IF EXISTS `loa_zino_engine_check`;
CREATE TEMPORARY TABLE `loa_zino_engine_check` (`engine_ok` TINYINT NOT NULL);
INSERT INTO `loa_zino_engine_check` VALUES (IF(@loa_zino_engines_ok, 1, NULL));
DROP TEMPORARY TABLE `loa_zino_engine_check`;
START TRANSACTION;
DELETE live FROM `creature_queststarter` live JOIN `zino_20261128_links_archive` a
  ON a.`kind`='starter' AND a.`id`=live.`id` AND a.`quest`=live.`quest`
WHERE @loa_zino_engines_ok AND a.`id`=67534 AND a.`quest`=32139;
DELETE live FROM `creature_questender` live JOIN `zino_20261128_links_archive` a
  ON a.`kind`='ender' AND a.`id`=live.`id` AND a.`quest`=live.`quest`
WHERE @loa_zino_engines_ok AND a.`id`=67534 AND a.`quest` IN (32138,32139);
DELETE FROM `zino_20261128_links_archive`
WHERE @loa_zino_engines_ok AND `id`=67534 AND ((`kind`='starter' AND `quest`=32139) OR (`kind`='ender' AND `quest` IN (32138,32139)));
UPDATE `creature_template` ct JOIN `zino_20261128_state_archive` a ON a.`entry`=ct.`entry` AND a.`entry`=67534 AND a.`guid`=520234
SET ct.`faction`=a.`faction`,ct.`npcflag`=a.`npcflag`,ct.`unit_flags`=a.`unit_flags`
WHERE @loa_zino_engines_ok AND ct.`faction`=83 AND ct.`npcflag`=(a.`npcflag` | 2) AND ct.`unit_flags`=(a.`unit_flags` | 33536);
UPDATE `creature` c JOIN `zino_20261128_state_archive` a ON a.`guid`=c.`guid` AND a.`entry`=c.`id` AND a.`entry`=67534 AND a.`guid`=520234
SET c.`phaseMask`=a.`phaseMask`
WHERE @loa_zino_engines_ok AND c.`phaseMask`=4 AND c.`phaseId`=a.`phaseId` AND c.`phaseGroup`=a.`phaseGroup`;
DELETE a FROM `zino_20261128_state_archive` a
JOIN `creature_template` ct ON ct.`entry`=a.`entry` AND ct.`faction`=a.`faction` AND ct.`npcflag`=a.`npcflag` AND ct.`unit_flags`=a.`unit_flags`
JOIN `creature` c ON c.`guid`=a.`guid` AND c.`id`=a.`entry` AND c.`phaseMask`=a.`phaseMask` AND c.`phaseId`=a.`phaseId` AND c.`phaseGroup`=a.`phaseGroup`
WHERE @loa_zino_engines_ok AND a.`entry`=67534 AND a.`guid`=520234;
COMMIT;
SELECT * FROM `zino_20261128_state_archive`;
