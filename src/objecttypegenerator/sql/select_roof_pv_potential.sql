-- Installable rooftop PV in kWp per residential building of one Gemeinde from the Solarkataster NRW (LANUK),
-- loaded into the InfDB by the AP 3.1 importer (hochlaufszenarien/db/import_solarkataster.py):
-- {opendata_schema}.solarkataster_pv_dach holds one row per suitable roof part (objectid = ALKIS building ID),
-- {opendata_schema}.solarkataster_pv_import one row per imported Gemeinde. In an imported Gemeinde a building
-- without roof parts has no suitable roof (too small or heavily shaded): 0 kWp. Elsewhere the value is NULL.
SELECT b.objectid,
       CASE WHEN i.gemeindeschluessel IS NOT NULL THEN COALESCE(p.kwp, 0) END AS roof_pv_potential_kwp
FROM {input_schema}.buildings b
         LEFT JOIN {opendata_schema}.solarkataster_pv_import i ON i.gemeindeschluessel = b.gemeindeschluessel
         LEFT JOIN (SELECT objectid, SUM(kw) AS kwp
                    FROM {opendata_schema}.solarkataster_pv_dach
                    WHERE objectid IN (SELECT objectid FROM {input_schema}.buildings WHERE gemeindeschluessel = :ags)
                    GROUP BY objectid) p ON p.objectid = b.objectid
WHERE b.gemeindeschluessel = :ags
  AND b.building_type IS NOT NULL;
