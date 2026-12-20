-- Read-only inspection; select the world database explicitly before use.
-- Results are evidence about that database only, not another deployment.
SELECT * FROM version;
SHOW CREATE TABLE creature_queststarter;
SHOW CREATE TABLE creature_questender;
SHOW CREATE TABLE creature;
SHOW CREATE TABLE creature_template;
SELECT ID, LogTitle FROM quest_template
 WHERE ID IN (30191,30194,30195,30231,30263,30296,30297,30444,32138,32139) ORDER BY ID;
SELECT entry,name,npcflag,faction,unit_flags FROM creature_template
 WHERE entry IN (58819,59338,58820,58818,58911,58919,67534,67535,72676) ORDER BY entry;
SELECT 'starter' AS kind,id,quest FROM creature_queststarter
 WHERE quest IN (30191,30194,30195,30231,30263,30296,30297,30444,32138,32139)
UNION ALL
SELECT 'ender',id,quest FROM creature_questender
 WHERE quest IN (30191,30194,30195,30231,30263,30296,30297,30444,32138,32139)
ORDER BY quest,kind,id;
SELECT guid,id,map,zoneId,areaId,spawnMask,phaseMask,phaseId,phaseGroup,position_x,position_y,position_z
 FROM creature WHERE id IN (58819,59338,58820,58818,58911,58919,67534,67535) ORDER BY id,guid;
SELECT * FROM game_graveyard_zone WHERE id=4635;
SELECT guid,id,map,zoneId,areaId,spawnMask,phaseMask,phaseId,phaseGroup,position_x,position_y,position_z
 FROM creature WHERE guid=5310650 OR (map=870 AND position_x BETWEEN -648.03 AND -248.03
 AND position_y BETWEEN -5750.97 AND -5350.97) ORDER BY id,guid;
SELECT ID,PrevQuestID,NextQuestID,ExclusiveGroup FROM quest_template_addon WHERE ID IN (32138,32139);
SELECT guid,eventEntry FROM game_event_creature WHERE guid=520234;
SELECT * FROM pool_creature WHERE guid=520234;
