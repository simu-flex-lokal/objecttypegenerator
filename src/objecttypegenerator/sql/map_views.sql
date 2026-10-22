-- Map layers (e.g. for QGIS): the ObjectTypeGenerator results with the geometry of {input_schema}.buildings.
-- Recreated after every write, because the result tables' columns follow the configured technologies.
DROP VIEW IF EXISTS {output_schema}.buildings_map;
DROP VIEW IF EXISTS {output_schema}.households_map;

-- One row per building: footprint, building technologies and the Objekttypen of its households, counted
-- (e.g. "PV+BAT ×3, PV+BAT+EV ×1").
CREATE VIEW {output_schema}.buildings_map AS
SELECT r.*,
       h.objekttypen,
       b.geom
FROM {output_schema}.buildings r
         JOIN {input_schema}.buildings b ON b.objectid = r.building_objectid
         LEFT JOIN (SELECT building_objectid,
                           string_agg(objekttyp || ' ×' || households, ', ' ORDER BY households DESC, objekttyp)
                               AS objekttypen
                    FROM (SELECT building_objectid, objekttyp, count(*) AS households
                          FROM {output_schema}.households
                          GROUP BY building_objectid, objekttyp) per_type
                    GROUP BY building_objectid) h ON h.building_objectid = r.building_objectid;

-- One row per household, placed at the building centroid.
CREATE VIEW {output_schema}.households_map AS
SELECT hh.*,
       b.centroid AS geom
FROM {output_schema}.households hh
         JOIN {input_schema}.buildings b ON b.objectid = hh.building_objectid;
