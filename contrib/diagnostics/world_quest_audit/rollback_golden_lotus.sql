-- Run only against the same quiescent DB after reviewing the archive.
-- Preserve unrelated/pre-existing pairs and leave the empty audit table.
SET @loa_golden_lotus_engines_ok = (SELECT COUNT(*) = 3 FROM information_schema.tables
  WHERE table_schema = DATABASE() AND table_name IN
    ('creature_queststarter','creature_questender','golden_lotus_20261128_inserted_archive') AND engine = 'InnoDB');
DROP TEMPORARY TABLE IF EXISTS `loa_golden_lotus_engine_check`;
CREATE TEMPORARY TABLE `loa_golden_lotus_engine_check` (`engine_ok` TINYINT NOT NULL);
INSERT INTO `loa_golden_lotus_engine_check` VALUES (IF(@loa_golden_lotus_engines_ok, 1, NULL));
DROP TEMPORARY TABLE `loa_golden_lotus_engine_check`;
START TRANSACTION;
DELETE live FROM `creature_queststarter` live
JOIN `golden_lotus_20261128_inserted_archive` a
  ON a.`kind`='starter' AND a.`id`=live.`id` AND a.`quest`=live.`quest`
WHERE @loa_golden_lotus_engines_ok AND (a.`id`,a.`quest`) IN ((58819,30191),(59338,30194),(58820,30195),(58818,30231),(59338,30263),(58911,30296),(58911,30297),(58919,30444));
DELETE live FROM `creature_questender` live
JOIN `golden_lotus_20261128_inserted_archive` a
  ON a.`kind`='ender' AND a.`id`=live.`id` AND a.`quest`=live.`quest`
WHERE @loa_golden_lotus_engines_ok AND (a.`id`,a.`quest`) IN ((58819,30191),(58820,30195),(58818,30231),(58911,30297),(58919,30444));
DELETE FROM `golden_lotus_20261128_inserted_archive`
WHERE @loa_golden_lotus_engines_ok AND
  ((`kind`='starter' AND (`id`,`quest`) IN ((58819,30191),(59338,30194),(58820,30195),(58818,30231),(59338,30263),(58911,30296),(58911,30297),(58919,30444)))
   OR (`kind`='ender' AND (`id`,`quest`) IN ((58819,30191),(58820,30195),(58818,30231),(58911,30297),(58919,30444))));
COMMIT;
SELECT @loa_golden_lotus_engines_ok AS `transactional_engines_ok`;
