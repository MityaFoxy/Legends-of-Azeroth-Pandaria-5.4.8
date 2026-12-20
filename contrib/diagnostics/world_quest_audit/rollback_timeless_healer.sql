-- Quiescent DB only. Delete only the complete unchanged row we inserted.
-- A retained archive row means the live row changed and needs manual review.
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
DELETE live FROM `creature` live
JOIN `timeless_healer_20261128_inserted_archive` archived ON archived.`guid`=live.`guid`
WHERE @loa_timeless_write_ok AND archived.`guid`=5310650
  AND live.`guid` <=> archived.`guid`
  AND live.`id` <=> archived.`id`
  AND live.`map` <=> archived.`map`
  AND live.`zoneId` <=> archived.`zoneId`
  AND live.`areaId` <=> archived.`areaId`
  AND live.`spawnMask` <=> archived.`spawnMask`
  AND live.`phaseMask` <=> archived.`phaseMask`
  AND live.`phaseId` <=> archived.`phaseId`
  AND live.`phaseGroup` <=> archived.`phaseGroup`
  AND live.`modelid` <=> archived.`modelid`
  AND live.`equipment_id` <=> archived.`equipment_id`
  AND live.`position_x` <=> archived.`position_x`
  AND live.`position_y` <=> archived.`position_y`
  AND live.`position_z` <=> archived.`position_z`
  AND live.`orientation` <=> archived.`orientation`
  AND live.`spawntimesecs` <=> archived.`spawntimesecs`
  AND live.`spawntimesecs_max` <=> archived.`spawntimesecs_max`
  AND live.`wander_distance` <=> archived.`wander_distance`
  AND live.`currentwaypoint` <=> archived.`currentwaypoint`
  AND live.`curhealth` <=> archived.`curhealth`
  AND live.`curmana` <=> archived.`curmana`
  AND live.`MovementType` <=> archived.`MovementType`
  AND live.`npcflag` <=> archived.`npcflag`
  AND live.`npcflag2` <=> archived.`npcflag2`
  AND live.`unit_flags` <=> archived.`unit_flags`
  AND live.`unit_flags2` <=> archived.`unit_flags2`
  AND live.`dynamicflags` <=> archived.`dynamicflags`
  AND live.`ScriptName` <=> archived.`ScriptName`
  AND live.`walk_mode` <=> archived.`walk_mode`
  AND live.`VerifiedBuild` <=> archived.`VerifiedBuild`
  AND (SELECT COUNT(*) FROM `information_schema`.`tables` WHERE `table_schema`=DATABASE()
       AND `table_name` IN ('creature','timeless_healer_20261128_inserted_archive') AND `engine`='InnoDB')=2
  AND (SELECT COUNT(*) FROM `information_schema`.`columns` WHERE `table_schema`=DATABASE()
       AND `table_name`='creature')=30
  AND (SELECT COUNT(*) FROM `information_schema`.`columns` WHERE `table_schema`=DATABASE()
       AND `table_name`='creature' AND `column_name` IN ('guid','id','map','zoneId','areaId','spawnMask','phaseMask','phaseId','phaseGroup','modelid','equipment_id','position_x','position_y','position_z','orientation','spawntimesecs','spawntimesecs_max','wander_distance','currentwaypoint','curhealth','curmana','MovementType','npcflag','npcflag2','unit_flags','unit_flags2','dynamicflags','ScriptName','walk_mode','VerifiedBuild'))=30;
DELETE archived FROM `timeless_healer_20261128_inserted_archive` archived
LEFT JOIN `creature` live ON live.`guid`=archived.`guid`
WHERE @loa_timeless_write_ok AND archived.`guid`=5310650 AND live.`guid` IS NULL;
COMMIT;
SELECT * FROM `timeless_healer_20261128_inserted_archive`;
