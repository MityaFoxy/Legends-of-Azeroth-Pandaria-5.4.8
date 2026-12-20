-- Restore the missing Property group for Native Vest (14096) / Native Robe (14109).
-- Source: local world_ref_skyfire_20261105, item_enchantment_template entry 456.
-- Type 1 is the independent MoP suffix group; preserve it unchanged.
-- Reference weights total 102.42: normalize to 100 to avoid truncating late entries.
-- Do not merge this reference distribution into a custom existing Property group.
START TRANSACTION;
SET @restore_property_456 := NOT EXISTS (
    SELECT 1 FROM item_enchantment_template WHERE entry = 456 AND type = 0
);
INSERT INTO item_enchantment_template (entry, ench, chance, type)
SELECT 456, source.ench, source.chance * 100.0 / 102.42, 0 FROM (
    SELECT 15 AS ench, 1.48 AS chance UNION ALL
    SELECT 19,1.48 UNION ALL SELECT 22,1.48 UNION ALL
    SELECT 94,4.35 UNION ALL SELECT 95,4.72 UNION ALL SELECT 96,2.41 UNION ALL
    SELECT 112,4.35 UNION ALL SELECT 113,4.72 UNION ALL SELECT 114,2.41 UNION ALL
    SELECT 197,0.1 UNION ALL
    SELECT 757,5.79 UNION ALL SELECT 758,5.79 UNION ALL SELECT 759,5.79 UNION ALL SELECT 760,5.79 UNION ALL
    SELECT 842,3.9 UNION ALL SELECT 843,3.9 UNION ALL SELECT 844,3.9 UNION ALL SELECT 845,3.9 UNION ALL
    SELECT 1012,4.4 UNION ALL SELECT 1013,4.4 UNION ALL SELECT 1014,4.4 UNION ALL SELECT 1015,4.4 UNION ALL
    SELECT 1307,0.1 UNION ALL SELECT 1802,3.48 UNION ALL SELECT 1803,3.48 UNION ALL
    SELECT 1840,2.42 UNION ALL SELECT 1841,2.42 UNION ALL SELECT 1954,3.33 UNION ALL SELECT 1955,3.33
) AS source
WHERE @restore_property_456;
COMMIT;
