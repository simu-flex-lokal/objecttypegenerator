-- Transmission heat loss H_T = Σ U·A in W/K per building of one Gemeinde, written by the InfDB tool ro-heat
-- (TABULA constructions on the building's own envelope; ro-heat stores the thermal resistance 1/H_T in K/W).
SELECT rc.building_objectid                AS objectid,
       1 / NULLIF(rc.resistance, 0)        AS transmission_heat_loss_w_per_k
FROM {heat_loss_schema}.buildings_rc rc
         JOIN {input_schema}.buildings b ON b.objectid = rc.building_objectid
WHERE b.gemeindeschluessel = :ags;
