-- Expansion of normal outdoor farm destinations for levels 60-84.
-- Applied manually to production mop_playerbots with backup/postflight.

DELETE FROM `playerbot_farming_spot` WHERE `ZoneId` IN (3483,3521,3519,3518,3522,3523,3537,495,65,394,66,3711,67,210,616,5042,5034,4922);

-- HellfirePeninsula: map 530, zone 3483, levels 60-66
INSERT INTO `playerbot_farming_zone` (`ZoneId`,`ZoneTyp`,`MinLevel`,`MaxLevel`,`TeamsDisabled`,`MapId`,`MinPlayers`,`MaxPlayers`) VALUES (3483,0,60,66,0,530,10,50) ON DUPLICATE KEY UPDATE `ZoneTyp`=VALUES(`ZoneTyp`),`MinLevel`=VALUES(`MinLevel`),`MaxLevel`=VALUES(`MaxLevel`),`TeamsDisabled`=VALUES(`TeamsDisabled`),`MapId`=VALUES(`MapId`),`MinPlayers`=VALUES(`MinPlayers`),`MaxPlayers`=VALUES(`MaxPlayers`);
INSERT INTO `playerbot_farming_spot` (`ZoneId`,`MinLevel`,`MaxLevel`,`TeamsDisabled`,`X`,`Y`,`Z`,`Radius`) SELECT 3483,60,66,0,-211.237,4278.54,86.5678,50 FROM DUAL WHERE NOT EXISTS (SELECT 1 FROM `playerbot_farming_spot` WHERE `ZoneId`=3483 AND `X`=-211.237 AND `Y`=4278.54 AND `Z`=86.5678);

-- Zangarmarsh: map 530, zone 3521, levels 60-66
INSERT INTO `playerbot_farming_zone` (`ZoneId`,`ZoneTyp`,`MinLevel`,`MaxLevel`,`TeamsDisabled`,`MapId`,`MinPlayers`,`MaxPlayers`) VALUES (3521,0,60,66,0,530,10,50) ON DUPLICATE KEY UPDATE `ZoneTyp`=VALUES(`ZoneTyp`),`MinLevel`=VALUES(`MinLevel`),`MaxLevel`=VALUES(`MaxLevel`),`TeamsDisabled`=VALUES(`TeamsDisabled`),`MapId`=VALUES(`MapId`),`MinPlayers`=VALUES(`MinPlayers`),`MaxPlayers`=VALUES(`MaxPlayers`);
INSERT INTO `playerbot_farming_spot` (`ZoneId`,`MinLevel`,`MaxLevel`,`TeamsDisabled`,`X`,`Y`,`Z`,`Radius`) SELECT 3521,60,66,0,-54.8621,5813.44,20.9764,50 FROM DUAL WHERE NOT EXISTS (SELECT 1 FROM `playerbot_farming_spot` WHERE `ZoneId`=3521 AND `X`=-54.8621 AND `Y`=5813.44 AND `Z`=20.9764);

-- TerokkarForest: map 530, zone 3519, levels 60-66
INSERT INTO `playerbot_farming_zone` (`ZoneId`,`ZoneTyp`,`MinLevel`,`MaxLevel`,`TeamsDisabled`,`MapId`,`MinPlayers`,`MaxPlayers`) VALUES (3519,0,60,66,0,530,10,50) ON DUPLICATE KEY UPDATE `ZoneTyp`=VALUES(`ZoneTyp`),`MinLevel`=VALUES(`MinLevel`),`MaxLevel`=VALUES(`MaxLevel`),`TeamsDisabled`=VALUES(`TeamsDisabled`),`MapId`=VALUES(`MapId`),`MinPlayers`=VALUES(`MinPlayers`),`MaxPlayers`=VALUES(`MaxPlayers`);
INSERT INTO `playerbot_farming_spot` (`ZoneId`,`MinLevel`,`MaxLevel`,`TeamsDisabled`,`X`,`Y`,`Z`,`Radius`) SELECT 3519,60,66,0,-2000.47,4451.54,8.37917,50 FROM DUAL WHERE NOT EXISTS (SELECT 1 FROM `playerbot_farming_spot` WHERE `ZoneId`=3519 AND `X`=-2000.47 AND `Y`=4451.54 AND `Z`=8.37917);

-- Nagrand: map 530, zone 3518, levels 62-67
INSERT INTO `playerbot_farming_zone` (`ZoneId`,`ZoneTyp`,`MinLevel`,`MaxLevel`,`TeamsDisabled`,`MapId`,`MinPlayers`,`MaxPlayers`) VALUES (3518,0,62,67,0,530,10,50) ON DUPLICATE KEY UPDATE `ZoneTyp`=VALUES(`ZoneTyp`),`MinLevel`=VALUES(`MinLevel`),`MaxLevel`=VALUES(`MaxLevel`),`TeamsDisabled`=VALUES(`TeamsDisabled`),`MapId`=VALUES(`MapId`),`MinPlayers`=VALUES(`MinPlayers`),`MaxPlayers`=VALUES(`MaxPlayers`);
INSERT INTO `playerbot_farming_spot` (`ZoneId`,`MinLevel`,`MaxLevel`,`TeamsDisabled`,`X`,`Y`,`Z`,`Radius`) SELECT 3518,62,67,0,-1145.95,8182.35,3.60249,50 FROM DUAL WHERE NOT EXISTS (SELECT 1 FROM `playerbot_farming_spot` WHERE `ZoneId`=3518 AND `X`=-1145.95 AND `Y`=8182.35 AND `Z`=3.60249);

-- BladesEdgeMountains: map 530, zone 3522, levels 65-70
INSERT INTO `playerbot_farming_zone` (`ZoneId`,`ZoneTyp`,`MinLevel`,`MaxLevel`,`TeamsDisabled`,`MapId`,`MinPlayers`,`MaxPlayers`) VALUES (3522,0,65,70,0,530,10,50) ON DUPLICATE KEY UPDATE `ZoneTyp`=VALUES(`ZoneTyp`),`MinLevel`=VALUES(`MinLevel`),`MaxLevel`=VALUES(`MaxLevel`),`TeamsDisabled`=VALUES(`TeamsDisabled`),`MapId`=VALUES(`MapId`),`MinPlayers`=VALUES(`MinPlayers`),`MaxPlayers`=VALUES(`MaxPlayers`);
INSERT INTO `playerbot_farming_spot` (`ZoneId`,`MinLevel`,`MaxLevel`,`TeamsDisabled`,`X`,`Y`,`Z`,`Radius`) SELECT 3522,65,70,0,3037.67,5962.86,130.774,50 FROM DUAL WHERE NOT EXISTS (SELECT 1 FROM `playerbot_farming_spot` WHERE `ZoneId`=3522 AND `X`=3037.67 AND `Y`=5962.86 AND `Z`=130.774);

-- Netherstorm: map 530, zone 3523, levels 67-70
INSERT INTO `playerbot_farming_zone` (`ZoneId`,`ZoneTyp`,`MinLevel`,`MaxLevel`,`TeamsDisabled`,`MapId`,`MinPlayers`,`MaxPlayers`) VALUES (3523,0,67,70,0,530,10,50) ON DUPLICATE KEY UPDATE `ZoneTyp`=VALUES(`ZoneTyp`),`MinLevel`=VALUES(`MinLevel`),`MaxLevel`=VALUES(`MaxLevel`),`TeamsDisabled`=VALUES(`TeamsDisabled`),`MapId`=VALUES(`MapId`),`MinPlayers`=VALUES(`MinPlayers`),`MaxPlayers`=VALUES(`MaxPlayers`);
INSERT INTO `playerbot_farming_spot` (`ZoneId`,`MinLevel`,`MaxLevel`,`TeamsDisabled`,`X`,`Y`,`Z`,`Radius`) SELECT 3523,67,70,0,3830.23,3426.5,88.6145,50 FROM DUAL WHERE NOT EXISTS (SELECT 1 FROM `playerbot_farming_spot` WHERE `ZoneId`=3523 AND `X`=3830.23 AND `Y`=3426.5 AND `Z`=88.6145);

-- BoreanTundra: map 571, zone 3537, levels 70-73
INSERT INTO `playerbot_farming_zone` (`ZoneId`,`ZoneTyp`,`MinLevel`,`MaxLevel`,`TeamsDisabled`,`MapId`,`MinPlayers`,`MaxPlayers`) VALUES (3537,0,70,73,0,571,10,50) ON DUPLICATE KEY UPDATE `ZoneTyp`=VALUES(`ZoneTyp`),`MinLevel`=VALUES(`MinLevel`),`MaxLevel`=VALUES(`MaxLevel`),`TeamsDisabled`=VALUES(`TeamsDisabled`),`MapId`=VALUES(`MapId`),`MinPlayers`=VALUES(`MinPlayers`),`MaxPlayers`=VALUES(`MaxPlayers`);
INSERT INTO `playerbot_farming_spot` (`ZoneId`,`MinLevel`,`MaxLevel`,`TeamsDisabled`,`X`,`Y`,`Z`,`Radius`) SELECT 3537,70,73,0,3256.57,5278.23,40.8046,50 FROM DUAL WHERE NOT EXISTS (SELECT 1 FROM `playerbot_farming_spot` WHERE `ZoneId`=3537 AND `X`=3256.57 AND `Y`=5278.23 AND `Z`=40.8046);

-- HowlingFjord: map 571, zone 495, levels 70-73
INSERT INTO `playerbot_farming_zone` (`ZoneId`,`ZoneTyp`,`MinLevel`,`MaxLevel`,`TeamsDisabled`,`MapId`,`MinPlayers`,`MaxPlayers`) VALUES (495,0,70,73,0,571,10,50) ON DUPLICATE KEY UPDATE `ZoneTyp`=VALUES(`ZoneTyp`),`MinLevel`=VALUES(`MinLevel`),`MaxLevel`=VALUES(`MaxLevel`),`TeamsDisabled`=VALUES(`TeamsDisabled`),`MapId`=VALUES(`MapId`),`MinPlayers`=VALUES(`MinPlayers`),`MaxPlayers`=VALUES(`MaxPlayers`);
INSERT INTO `playerbot_farming_spot` (`ZoneId`,`MinLevel`,`MaxLevel`,`TeamsDisabled`,`X`,`Y`,`Z`,`Radius`) SELECT 495,70,73,0,1902.15,-4883.91,171.363,50 FROM DUAL WHERE NOT EXISTS (SELECT 1 FROM `playerbot_farming_spot` WHERE `ZoneId`=495 AND `X`=1902.15 AND `Y`=-4883.91 AND `Z`=171.363);

-- Dragonblight: map 571, zone 65, levels 73-76
INSERT INTO `playerbot_farming_zone` (`ZoneId`,`ZoneTyp`,`MinLevel`,`MaxLevel`,`TeamsDisabled`,`MapId`,`MinPlayers`,`MaxPlayers`) VALUES (65,0,73,76,0,571,10,50) ON DUPLICATE KEY UPDATE `ZoneTyp`=VALUES(`ZoneTyp`),`MinLevel`=VALUES(`MinLevel`),`MaxLevel`=VALUES(`MaxLevel`),`TeamsDisabled`=VALUES(`TeamsDisabled`),`MapId`=VALUES(`MapId`),`MinPlayers`=VALUES(`MinPlayers`),`MaxPlayers`=VALUES(`MaxPlayers`);
INSERT INTO `playerbot_farming_spot` (`ZoneId`,`MinLevel`,`MaxLevel`,`TeamsDisabled`,`X`,`Y`,`Z`,`Radius`) SELECT 65,73,76,0,4103.36,264.478,50.5019,50 FROM DUAL WHERE NOT EXISTS (SELECT 1 FROM `playerbot_farming_spot` WHERE `ZoneId`=65 AND `X`=4103.36 AND `Y`=264.478 AND `Z`=50.5019);

-- GrizzlyHills: map 571, zone 394, levels 74-77
INSERT INTO `playerbot_farming_zone` (`ZoneId`,`ZoneTyp`,`MinLevel`,`MaxLevel`,`TeamsDisabled`,`MapId`,`MinPlayers`,`MaxPlayers`) VALUES (394,0,74,77,0,571,10,50) ON DUPLICATE KEY UPDATE `ZoneTyp`=VALUES(`ZoneTyp`),`MinLevel`=VALUES(`MinLevel`),`MaxLevel`=VALUES(`MaxLevel`),`TeamsDisabled`=VALUES(`TeamsDisabled`),`MapId`=VALUES(`MapId`),`MinPlayers`=VALUES(`MinPlayers`),`MaxPlayers`=VALUES(`MaxPlayers`);
INSERT INTO `playerbot_farming_spot` (`ZoneId`,`MinLevel`,`MaxLevel`,`TeamsDisabled`,`X`,`Y`,`Z`,`Radius`) SELECT 394,74,77,0,4391.73,-3587.92,238.531,50 FROM DUAL WHERE NOT EXISTS (SELECT 1 FROM `playerbot_farming_spot` WHERE `ZoneId`=394 AND `X`=4391.73 AND `Y`=-3587.92 AND `Z`=238.531);

-- ZulDrak: map 571, zone 66, levels 75-78
INSERT INTO `playerbot_farming_zone` (`ZoneId`,`ZoneTyp`,`MinLevel`,`MaxLevel`,`TeamsDisabled`,`MapId`,`MinPlayers`,`MaxPlayers`) VALUES (66,0,75,78,0,571,10,50) ON DUPLICATE KEY UPDATE `ZoneTyp`=VALUES(`ZoneTyp`),`MinLevel`=VALUES(`MinLevel`),`MaxLevel`=VALUES(`MaxLevel`),`TeamsDisabled`=VALUES(`TeamsDisabled`),`MapId`=VALUES(`MapId`),`MinPlayers`=VALUES(`MinPlayers`),`MaxPlayers`=VALUES(`MaxPlayers`);
INSERT INTO `playerbot_farming_spot` (`ZoneId`,`MinLevel`,`MaxLevel`,`TeamsDisabled`,`X`,`Y`,`Z`,`Radius`) SELECT 66,75,78,0,5560.23,-3211.66,371.709,50 FROM DUAL WHERE NOT EXISTS (SELECT 1 FROM `playerbot_farming_spot` WHERE `ZoneId`=66 AND `X`=5560.23 AND `Y`=-3211.66 AND `Z`=371.709);

-- SholazarBasin: map 571, zone 3711, levels 77-80
INSERT INTO `playerbot_farming_zone` (`ZoneId`,`ZoneTyp`,`MinLevel`,`MaxLevel`,`TeamsDisabled`,`MapId`,`MinPlayers`,`MaxPlayers`) VALUES (3711,0,77,80,0,571,10,50) ON DUPLICATE KEY UPDATE `ZoneTyp`=VALUES(`ZoneTyp`),`MinLevel`=VALUES(`MinLevel`),`MaxLevel`=VALUES(`MaxLevel`),`TeamsDisabled`=VALUES(`TeamsDisabled`),`MapId`=VALUES(`MapId`),`MinPlayers`=VALUES(`MinPlayers`),`MaxPlayers`=VALUES(`MaxPlayers`);
INSERT INTO `playerbot_farming_spot` (`ZoneId`,`MinLevel`,`MaxLevel`,`TeamsDisabled`,`X`,`Y`,`Z`,`Radius`) SELECT 3711,77,80,0,5323.0,4942.0,-133.5,50 FROM DUAL WHERE NOT EXISTS (SELECT 1 FROM `playerbot_farming_spot` WHERE `ZoneId`=3711 AND `X`=5323.0 AND `Y`=4942.0 AND `Z`=-133.5);

-- StormPeaks: map 571, zone 67, levels 78-80
INSERT INTO `playerbot_farming_zone` (`ZoneId`,`ZoneTyp`,`MinLevel`,`MaxLevel`,`TeamsDisabled`,`MapId`,`MinPlayers`,`MaxPlayers`) VALUES (67,0,78,80,0,571,10,50) ON DUPLICATE KEY UPDATE `ZoneTyp`=VALUES(`ZoneTyp`),`MinLevel`=VALUES(`MinLevel`),`MaxLevel`=VALUES(`MaxLevel`),`TeamsDisabled`=VALUES(`TeamsDisabled`),`MapId`=VALUES(`MapId`),`MinPlayers`=VALUES(`MinPlayers`),`MaxPlayers`=VALUES(`MaxPlayers`);
INSERT INTO `playerbot_farming_spot` (`ZoneId`,`MinLevel`,`MaxLevel`,`TeamsDisabled`,`X`,`Y`,`Z`,`Radius`) SELECT 67,78,80,0,7527.14,-1260.89,919.049,50 FROM DUAL WHERE NOT EXISTS (SELECT 1 FROM `playerbot_farming_spot` WHERE `ZoneId`=67 AND `X`=7527.14 AND `Y`=-1260.89 AND `Z`=919.049);

-- Icecrown: map 571, zone 210, levels 78-80
INSERT INTO `playerbot_farming_zone` (`ZoneId`,`ZoneTyp`,`MinLevel`,`MaxLevel`,`TeamsDisabled`,`MapId`,`MinPlayers`,`MaxPlayers`) VALUES (210,0,78,80,0,571,10,50) ON DUPLICATE KEY UPDATE `ZoneTyp`=VALUES(`ZoneTyp`),`MinLevel`=VALUES(`MinLevel`),`MaxLevel`=VALUES(`MaxLevel`),`TeamsDisabled`=VALUES(`TeamsDisabled`),`MapId`=VALUES(`MapId`),`MinPlayers`=VALUES(`MinPlayers`),`MaxPlayers`=VALUES(`MaxPlayers`);
INSERT INTO `playerbot_farming_spot` (`ZoneId`,`MinLevel`,`MaxLevel`,`TeamsDisabled`,`X`,`Y`,`Z`,`Radius`) SELECT 210,78,80,0,7253.64,1644.78,433.68,50 FROM DUAL WHERE NOT EXISTS (SELECT 1 FROM `playerbot_farming_spot` WHERE `ZoneId`=210 AND `X`=7253.64 AND `Y`=1644.78 AND `Z`=433.68);

-- MountHyjal: map 1, zone 616, levels 80-82
INSERT INTO `playerbot_farming_zone` (`ZoneId`,`ZoneTyp`,`MinLevel`,`MaxLevel`,`TeamsDisabled`,`MapId`,`MinPlayers`,`MaxPlayers`) VALUES (616,0,80,82,0,1,10,50) ON DUPLICATE KEY UPDATE `ZoneTyp`=VALUES(`ZoneTyp`),`MinLevel`=VALUES(`MinLevel`),`MaxLevel`=VALUES(`MaxLevel`),`TeamsDisabled`=VALUES(`TeamsDisabled`),`MapId`=VALUES(`MapId`),`MinPlayers`=VALUES(`MinPlayers`),`MaxPlayers`=VALUES(`MaxPlayers`);
INSERT INTO `playerbot_farming_spot` (`ZoneId`,`MinLevel`,`MaxLevel`,`TeamsDisabled`,`X`,`Y`,`Z`,`Radius`) SELECT 616,80,82,0,5534.08,-3624.69,1567.04,50 FROM DUAL WHERE NOT EXISTS (SELECT 1 FROM `playerbot_farming_spot` WHERE `ZoneId`=616 AND `X`=5534.08 AND `Y`=-3624.69 AND `Z`=1567.04);

-- Deepholm: map 646, zone 5042, levels 82-83
INSERT INTO `playerbot_farming_zone` (`ZoneId`,`ZoneTyp`,`MinLevel`,`MaxLevel`,`TeamsDisabled`,`MapId`,`MinPlayers`,`MaxPlayers`) VALUES (5042,0,82,83,0,646,10,50) ON DUPLICATE KEY UPDATE `ZoneTyp`=VALUES(`ZoneTyp`),`MinLevel`=VALUES(`MinLevel`),`MaxLevel`=VALUES(`MaxLevel`),`TeamsDisabled`=VALUES(`TeamsDisabled`),`MapId`=VALUES(`MapId`),`MinPlayers`=VALUES(`MinPlayers`),`MaxPlayers`=VALUES(`MaxPlayers`);
INSERT INTO `playerbot_farming_spot` (`ZoneId`,`MinLevel`,`MaxLevel`,`TeamsDisabled`,`X`,`Y`,`Z`,`Radius`) SELECT 5042,82,83,0,915.004,503.842,-49.23,50 FROM DUAL WHERE NOT EXISTS (SELECT 1 FROM `playerbot_farming_spot` WHERE `ZoneId`=5042 AND `X`=915.004 AND `Y`=503.842 AND `Z`=-49.23);

-- Uldum: map 1, zone 5034, levels 83-84
INSERT INTO `playerbot_farming_zone` (`ZoneId`,`ZoneTyp`,`MinLevel`,`MaxLevel`,`TeamsDisabled`,`MapId`,`MinPlayers`,`MaxPlayers`) VALUES (5034,0,83,84,0,1,10,50) ON DUPLICATE KEY UPDATE `ZoneTyp`=VALUES(`ZoneTyp`),`MinLevel`=VALUES(`MinLevel`),`MaxLevel`=VALUES(`MaxLevel`),`TeamsDisabled`=VALUES(`TeamsDisabled`),`MapId`=VALUES(`MapId`),`MinPlayers`=VALUES(`MinPlayers`),`MaxPlayers`=VALUES(`MaxPlayers`);
INSERT INTO `playerbot_farming_spot` (`ZoneId`,`MinLevel`,`MaxLevel`,`TeamsDisabled`,`X`,`Y`,`Z`,`Radius`) SELECT 5034,83,84,0,-9574.83,-924.954,100.272,50 FROM DUAL WHERE NOT EXISTS (SELECT 1 FROM `playerbot_farming_spot` WHERE `ZoneId`=5034 AND `X`=-9574.83 AND `Y`=-924.954 AND `Z`=100.272);

-- TwilightHighlands: map 0, zone 4922, levels 84-85
INSERT INTO `playerbot_farming_zone` (`ZoneId`,`ZoneTyp`,`MinLevel`,`MaxLevel`,`TeamsDisabled`,`MapId`,`MinPlayers`,`MaxPlayers`) VALUES (4922,0,84,85,0,0,10,50) ON DUPLICATE KEY UPDATE `ZoneTyp`=VALUES(`ZoneTyp`),`MinLevel`=VALUES(`MinLevel`),`MaxLevel`=VALUES(`MaxLevel`),`TeamsDisabled`=VALUES(`TeamsDisabled`),`MapId`=VALUES(`MapId`),`MinPlayers`=VALUES(`MinPlayers`),`MaxPlayers`=VALUES(`MaxPlayers`);
INSERT INTO `playerbot_farming_spot` (`ZoneId`,`MinLevel`,`MaxLevel`,`TeamsDisabled`,`X`,`Y`,`Z`,`Radius`) SELECT 4922,84,85,0,-3493.13,-4912.95,77.1887,50 FROM DUAL WHERE NOT EXISTS (SELECT 1 FROM `playerbot_farming_spot` WHERE `ZoneId`=4922 AND `X`=-3493.13 AND `Y`=-4912.95 AND `Z`=77.1887);
