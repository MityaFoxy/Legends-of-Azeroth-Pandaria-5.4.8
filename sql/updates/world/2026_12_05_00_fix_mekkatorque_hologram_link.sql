-- The trogg hologram's despawn is the last action in its scene.
UPDATE `smart_scripts` AS `corpse`
LEFT JOIN `smart_scripts` AS `next_event`
    ON `next_event`.`entryorguid` = `corpse`.`entryorguid`
    AND `next_event`.`source_type` = `corpse`.`source_type`
    AND `next_event`.`id` = `corpse`.`link`
SET `corpse`.`link` = 0
WHERE `corpse`.`entryorguid` = 42441 AND `corpse`.`source_type` = 0
    AND `corpse`.`id` = 0 AND `corpse`.`link` = 1 AND `next_event`.`id` IS NULL
    AND `corpse`.`event_type` = 38 AND `corpse`.`event_param1` = 0 AND `corpse`.`event_param2` = 1
    AND `corpse`.`action_type` = 41 AND `corpse`.`action_param1` = 0 AND `corpse`.`target_type` = 1;
