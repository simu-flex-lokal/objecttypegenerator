-- Residential buildings of one Gemeinde in the input schema of objecttypegenerator.
-- Schema names are inserted by the adapter (validated identifiers); the AGS is a bound parameter.
-- Values of the 100 m Zensus cell containing the building centroid (same join as
-- infdb-basedata-buildings/sql/buildings_sql/06_prepare_grid.sql): mean household size and mean dwelling area.
SELECT b.objectid,
       b.gemeindeschluessel,
       b.building_type,
       b.occupants,
       b.households,
       b.construction_year,
       b.postcode,
       ST_Y(ST_Transform(b.centroid, 4326))              AS latitude,
       ST_X(ST_Transform(b.centroid, 4326))              AS longitude,
       NULLIF(g.durchschnhhgroesse, 'NaN')                AS mean_household_size_cell,
       NULLIF(w.durchschnflaechejewohn, 'NaN')            AS mean_dwelling_area_m2,
       r.roof_area_m2                                      AS roof_area_m2
FROM {input_schema}.buildings b
         LEFT JOIN {input_schema}.buildings_grid_100m g
                   ON g.geom && b.centroid AND ST_Contains(g.geom, b.centroid)
         LEFT JOIN {opendata_schema}.zensus_2022_100m_wohnflaeche_wohnung w
                   ON w.x_mp_100m = g.x_mp AND w.y_mp_100m = g.y_mp
         LEFT JOIN (SELECT building_objectid, SUM(area) AS roof_area_m2
                    FROM {input_schema}.building_surface_area
                    WHERE classname = 'RoofSurface'
                    GROUP BY building_objectid) r
                   ON r.building_objectid = b.objectid
WHERE b.gemeindeschluessel = :ags
  AND b.building_type IS NOT NULL
ORDER BY b.objectid;
