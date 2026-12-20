-- Restore missing Golden Lotus quest relations without overwriting existing rows.
-- The audit table records only rows absent at migration time. Run migrations
-- while world data is quiescent; see contrib/diagnostics/world_quest_audit.
CREATE TABLE IF NOT EXISTS `golden_lotus_20261128_inserted_archive` (
  `kind` ENUM('starter','ender') NOT NULL,
  `id` MEDIUMINT UNSIGNED NOT NULL,
  `quest` MEDIUMINT UNSIGNED NOT NULL,
  `recorded_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`kind`,`id`,`quest`)
) ENGINE=InnoDB;

-- Refuse every write unless both relation tables and the audit table are transactional.
SET @loa_golden_lotus_engines_ok = (SELECT COUNT(*) = 3 FROM information_schema.tables
  WHERE table_schema = DATABASE() AND table_name IN
    ('creature_queststarter','creature_questender','golden_lotus_20261128_inserted_archive') AND engine = 'InnoDB');
-- A failed precondition must be an SQL error, so an updater cannot mark a skipped migration applied.
DROP TEMPORARY TABLE IF EXISTS `loa_golden_lotus_engine_check`;
CREATE TEMPORARY TABLE `loa_golden_lotus_engine_check` (`engine_ok` TINYINT NOT NULL);
INSERT INTO `loa_golden_lotus_engine_check` VALUES (IF(@loa_golden_lotus_engines_ok, 1, NULL));
DROP TEMPORARY TABLE `loa_golden_lotus_engine_check`;
START TRANSACTION;

INSERT IGNORE INTO `golden_lotus_20261128_inserted_archive` (`kind`,`id`,`quest`)
SELECT 'starter', candidate.`id`, candidate.`quest`
FROM (
  SELECT 58819 AS `id`, 30191 AS `quest`
  UNION ALL SELECT 59338 AS `id`, 30194 AS `quest`
  UNION ALL SELECT 58820 AS `id`, 30195 AS `quest`
  UNION ALL SELECT 58818 AS `id`, 30231 AS `quest`
  UNION ALL SELECT 59338 AS `id`, 30263 AS `quest`
  UNION ALL SELECT 58911 AS `id`, 30296 AS `quest`
  UNION ALL SELECT 58911 AS `id`, 30297 AS `quest`
  UNION ALL SELECT 58919 AS `id`, 30444 AS `quest`
) candidate
JOIN `creature_template` ct ON ct.`entry` = candidate.`id` AND (ct.`npcflag` & 2) <> 0
JOIN `quest_template` qt ON qt.`ID` = candidate.`quest`
LEFT JOIN `creature_queststarter` live ON live.`id` = candidate.`id` AND live.`quest` = candidate.`quest`
WHERE live.`id` IS NULL
  AND @loa_golden_lotus_engines_ok
  AND EXISTS (SELECT 1 FROM `creature` c WHERE c.`id` = candidate.`id` AND c.`map` = 870);

INSERT IGNORE INTO `creature_queststarter` (`id`,`quest`)
SELECT `id`,`quest` FROM `golden_lotus_20261128_inserted_archive` WHERE @loa_golden_lotus_engines_ok AND `kind` = 'starter' AND (`id`,`quest`) IN ((58819,30191),(59338,30194),(58820,30195),(58818,30231),(59338,30263),(58911,30296),(58911,30297),(58919,30444));

INSERT IGNORE INTO `golden_lotus_20261128_inserted_archive` (`kind`,`id`,`quest`)
SELECT 'ender', candidate.`id`, candidate.`quest`
FROM (
  SELECT 58819 AS `id`, 30191 AS `quest`
  UNION ALL SELECT 58820 AS `id`, 30195 AS `quest`
  UNION ALL SELECT 58818 AS `id`, 30231 AS `quest`
  UNION ALL SELECT 58911 AS `id`, 30297 AS `quest`
  UNION ALL SELECT 58919 AS `id`, 30444 AS `quest`
) candidate
JOIN `creature_template` ct ON ct.`entry` = candidate.`id` AND (ct.`npcflag` & 2) <> 0
JOIN `quest_template` qt ON qt.`ID` = candidate.`quest`
LEFT JOIN `creature_questender` live ON live.`id` = candidate.`id` AND live.`quest` = candidate.`quest`
WHERE live.`id` IS NULL
  AND @loa_golden_lotus_engines_ok
  AND EXISTS (SELECT 1 FROM `creature` c WHERE c.`id` = candidate.`id` AND c.`map` = 870);

INSERT IGNORE INTO `creature_questender` (`id`,`quest`)
SELECT `id`,`quest` FROM `golden_lotus_20261128_inserted_archive` WHERE @loa_golden_lotus_engines_ok AND `kind` = 'ender' AND (`id`,`quest`) IN ((58819,30191),(58820,30195),(58818,30231),(58911,30297),(58919,30444));

COMMIT;
SELECT @loa_golden_lotus_engines_ok AS `transactional_engines_ok`;
