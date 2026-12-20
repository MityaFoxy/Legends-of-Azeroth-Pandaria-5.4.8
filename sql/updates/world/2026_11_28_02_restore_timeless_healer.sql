-- Timeless Isle graveyard 4635, adapted from 1LineAtaTime PR #69.
-- This is a guarded candidate, not a production deployment instruction.
-- Run on a quiescent DB; review DBC, phases, nearby spawns and postflight first.
CREATE TABLE IF NOT EXISTS `timeless_healer_20261128_inserted_archive` LIKE `creature`;
SET @loa_timeless_engine_ok = (SELECT COUNT(*) = 2 FROM information_schema.tables
  WHERE table_schema=DATABASE() AND table_name IN ('creature','timeless_healer_20261128_inserted_archive') AND engine='InnoDB');
SET @loa_timeless_schema_ok = ((SELECT COUNT(*) FROM information_schema.columns WHERE table_schema=DATABASE() AND table_name='creature')=30
  AND (SELECT COUNT(*) FROM information_schema.columns WHERE table_schema=DATABASE() AND table_name='creature'
    AND column_name IN ('guid','id','map','zoneId','areaId','spawnMask','phaseMask','phaseId','phaseGroup','modelid','equipment_id','position_x','position_y','position_z','orientation','spawntimesecs','spawntimesecs_max','wander_distance','currentwaypoint','curhealth','curmana','MovementType','npcflag','npcflag2','unit_flags','unit_flags2','dynamicflags','ScriptName','walk_mode','VerifiedBuild'))=30);
SET @loa_timeless_write_ok = @loa_timeless_engine_ok AND @loa_timeless_schema_ok;
DROP TEMPORARY TABLE IF EXISTS `loa_timeless_engine_check`;
CREATE TEMPORARY TABLE `loa_timeless_engine_check` (`engine_ok` TINYINT NOT NULL);
INSERT INTO `loa_timeless_engine_check` VALUES (IF(@loa_timeless_write_ok, 1, NULL));
DROP TEMPORARY TABLE `loa_timeless_engine_check`;
START TRANSACTION;
INSERT INTO `creature`
 (`guid`,`id`,`map`,`zoneId`,`areaId`,`spawnMask`,`phaseMask`,`phaseId`,`phaseGroup`,
  `position_x`,`position_y`,`position_z`,`orientation`,`spawntimesecs`,`wander_distance`,`MovementType`)
SELECT 5310650,72676,870,6757,0,1,1,0,0,-448.03,-5550.97,91.51,1.927,120,0,0
WHERE @loa_timeless_write_ok AND EXISTS (SELECT 1 FROM `creature_template` WHERE `entry`=72676)
  AND EXISTS (SELECT 1 FROM `game_graveyard_zone` WHERE `id`=4635 AND `ghost_zone`=6757)
  AND NOT EXISTS (SELECT 1 FROM `creature` WHERE `guid`=5310650)
  AND NOT EXISTS (SELECT 1 FROM `timeless_healer_20261128_inserted_archive` WHERE `guid`=5310650)
  AND NOT EXISTS (SELECT 1 FROM `creature` c WHERE c.`id`=72676 AND c.`map`=870
      AND POW(c.`position_x` - (-448.03),2) + POW(c.`position_y` - (-5550.97),2)
          + POW(c.`position_z` - 91.51,2) <= POW(160,2))
  AND (SELECT COUNT(*) FROM `information_schema`.`tables` WHERE `table_schema`=DATABASE()
       AND `table_name` IN ('creature','timeless_healer_20261128_inserted_archive') AND `engine`='InnoDB')=2
  AND (SELECT COUNT(*) FROM `information_schema`.`columns` WHERE `table_schema`=DATABASE()
       AND `table_name`='creature')=30
  AND (SELECT COUNT(*) FROM `information_schema`.`columns` WHERE `table_schema`=DATABASE()
       AND `table_name`='creature' AND `column_name` IN ('guid','id','map','zoneId','areaId','spawnMask','phaseMask','phaseId','phaseGroup','modelid','equipment_id','position_x','position_y','position_z','orientation','spawntimesecs','spawntimesecs_max','wander_distance','currentwaypoint','curhealth','curmana','MovementType','npcflag','npcflag2','unit_flags','unit_flags2','dynamicflags','ScriptName','walk_mode','VerifiedBuild'))=30;
SET @loa_timeless_healer_inserted = ROW_COUNT();
INSERT INTO `timeless_healer_20261128_inserted_archive`
SELECT * FROM `creature` WHERE @loa_timeless_write_ok AND `guid`=5310650 AND @loa_timeless_healer_inserted=1;
COMMIT;
