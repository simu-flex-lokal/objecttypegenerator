-- Transmission heat loss H_T = Σ U·A in W/K per building of one Gemeinde, written by the InfDB tool ro-heat
-- (TABULA constructions on the building's own envelope; ro-heat stores the thermal resistance 1/H_T in K/W),
-- and the year ro-heat last replaced the windows (NULL if never; then "window" is ro-heat's construction year).
SELECT rc.building_objectid                AS objectid,
       1 / NULLIF(rc.resistance, 0)        AS transmission_heat_loss_w_per_k,
       CASE WHEN rs."window" > rs.construction_year THEN rs."window" END AS window_replacement_year
FROM {heat_loss_schema}.buildings_rc rc
         JOIN {input_schema}.buildings b ON b.objectid = rc.building_objectid
         LEFT JOIN {heat_loss_schema}.buildings_refurbished_status rs ON rs.building_objectid = rc.building_objectid
WHERE b.gemeindeschluessel = :ags;
