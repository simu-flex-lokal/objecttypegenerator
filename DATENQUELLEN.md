# Datenquellen – Übersicht

Beschreibt alle für den ObjectTypeGenerator relevanten Daten so, dass eine Methodik ohne Zugriff auf die Originaldaten entworfen werden kann.

---

## 0 Überblick

| #   | Datensatz                                  | Inhalt (kurz)                                          | Raumbezug                     | Einheit                | Stand      | Verfügbar                         |
| --- | ------------------------------------------ | ------------------------------------------------------ | ----------------------------- | ---------------------- | ---------- | --------------------------------- |
| 1   | InfDB `basedata.buildings`                 | Gebäude mit Typ, Personen, Haushalten, Geometrie       | Einzelgebäude                 | Gebäude                | –          | InfDB                             |
| 2   | InfDB `building_surface`                   | LOD2-Teilflächen (Dach, Wand, Boden) mit 3D-Geometrie  | Einzelfläche                  | Fläche                 | –          | InfDB                             |
| 3   | Zensus 2022 Gitterdaten                    | Bevölkerung, Haushalte, Gebäude, Heizung je Rasterzelle | Raster 100 m / 1 km / 10 km   | je Datensatz           | 15.05.2022 | InfDB (teilweise)                 |
| 4   | Zensus 2022 Tab. 5000H-2002                | Haushaltsgröße × Wohnungen im Gebäude                  | Deutschland, Gemeinden        | Haushalte              | 15.05.2022 | `additional-information/` (CSV)   |
| 5   | Zensus 2022 Tab. 4000W-0016                | Eigentumsquote nach Gebäudetyp                         | Bundesländer, Gemeinden       | % Wohnungen            | 15.05.2022 | `additional-information/` (CSV)   |
| 6   | Zensus 2022 Tab. 3000G-1009                | Gebäude nach Bauweise                                  | Deutschland, Gemeinden        | Gebäude                | 15.05.2022 | `additional-information/` (CSV)   |
| 7   | MaStR (Marktstammdatenregister)            | Alle registrierten PV-Anlagen und Batteriespeicher     | Gemeinde (Koordinaten > 30 kW) | Anlage                 | tagesaktuell | Download (nicht in InfDB)       |
| 8   | KfW-Energiewendebarometer 2022 Tabellenband | Anteil Haushalte mit Technologie nach Gruppen (ersetzt durch 10) | Deutschland            | % Haushalte            | 2022       | `additional-information/` (PDF)   |
| 9   | KfW-Energiewendebarometer 2023 Bericht     | Mieterquote vs. Energiewendehaushalte je Bundesland    | Bundesländer                  | % Haushalte            | 2023       | `additional-information/` (PDF)   |
| 10  | KfW-Energiewendebarometer 2025 Tabellenband | Anteil Haushalte mit Technologie nach Gruppen          | Deutschland                   | % Haushalte            | 12/2024–03/2025 | `additional-information/` (PDF) |
| 11  | KfW-Energiewendebarometer 2025 Bericht     | Balkonkraftwerke nach Wohnsituation, PV mit Speicher   | Deutschland                   | % Haushalte            | 12/2024–03/2025 | `additional-information/` (PDF) |
| 12  | KfW-Energiewendebarometer 2026 Bericht     | Aktuelle Anteile, nur Grafiken und Text                | Deutschland                   | % Haushalte            | 2026       | `additional-information/` (PDF)   |
| 13  | MiD 2023 Codepläne                         | Struktur der MiD-Haushalts- und Autodaten (ohne Werte) | Haushalt / Auto (Mikrodaten)  | Haushalt / Auto        | 2023       | `additional-information/` (XLSX)  |
| 14  | InfDB-Tool ro-heat (`ro_heat.*`)           | Transmissionswärmeverlust und Sanierungsstand je Gebäude | Einzelgebäude               | Gebäude                | –          | InfDB (nach Lauf von ro-heat)     |
| 15  | DIN/TS 12831-1 Norm-Außentemperaturen      | Norm-Außentemperatur und Jahresmittel je PLZ           | Postleitzahl                  | °C                     | –          | Paket (`data/din_ts_12831/`)      |

Lizenz Zensus und MaStR: Datenlizenz Deutschland – Namensnennung 2.0.

---

## 1 InfDB `basedata.buildings`

Ein Datensatz je Gebäude (aus LOD2). Alle Werte außer Geometrie und Adresse sind von der InfDB **geschätzt**, nicht beobachtet.

| Spalte               | Typ / Werte                                  | Bedeutung und Herkunft                                                                                             |
| -------------------- | -------------------------------------------- | ------------------------------------------------------------------------------------------------------------------ |
| `id`, `objectid`     | int / text                                   | Schlüssel                                                                                                          |
| `gemeindeschluessel` | text (AGS)                                   | Gemeinde                                                                                                           |
| `postcode`, `street`, `house_number` | int / text                   | Adresse                                                                                                            |
| `geom`, `centroid`   | MultiPolygon / Point                         | Grundriss, Mittelpunkt                                                                                             |
| `building_use`       | `Residential`, `Commercial`, `Public`, …     | aus ALKIS-Gebäudefunktion abgeleitet                                                                               |
| `floor_area`         | m²                                           | Grundfläche (LOD2-Bodenfläche); Gebäude < 12 m² entfernt                                                           |
| `height`             | m                                            | Gebäudehöhe                                                                                                        |
| `floor_number`       | int                                          | Geschosse (LOD2 oder aus Höhe geschätzt)                                                                           |
| `building_type`      | `SFH` (Einfamilienhaus), `TH` (Reihenhaus), `MFH` (Mehrfamilienhaus), `AB` (Wohnblock) | nur Wohngebäude; geometrische Heuristik, danach an Zensus-Gitter angeglichen. Doppelhaushälften sind nicht getrennt. |
| `occupants`          | int ≥ 1                                      | Einwohner der Zensus-100-m-Zelle, verteilt nach Gebäudevolumen                                                     |
| `households`         | int ≥ 1                                      | `round(occupants / Ø-Haushaltsgröße der 100-m-Zelle)`; kann wegen eines Fehlers in der InfDB `NULL` sein           |
| `construction_year`  | Baualtersklasse (Text)                       | **zufällig** aus der Baujahresverteilung der 100-m-Zelle gezogen → für das Einzelgebäude nicht aussagekräftig      |

## 2 InfDB `building_surface`

Ein Datensatz je LOD2-Teilfläche.

| Spalte              | Werte                                       | Bedeutung                                         |
| ------------------- | ------------------------------------------- | ------------------------------------------------- |
| `building_objectid` | text                                        | Verknüpfung zu `buildings.objectid`               |
| `objectclass_id`    | 709 Wand, 710 Boden, 712 Dach               | Art der Fläche                                    |
| `area`              | m²                                          | Fläche (bei Dächern die geneigte Fläche)          |
| `geom`              | 3D-Polygon                                  | Neigung und Ausrichtung daraus berechenbar        |

Nicht enthalten: Dachfenster, Gauben, Kamine, Verschattung.

---

## 3 Zensus 2022 Gitterdaten

Je Rasterzelle (INSPIRE-Gitter, EPSG:3035) Zählwerte. Alle Datensätze gibt es in 100 m, 1 km und 10 km.

**Datenqualität (gilt für alle):** Werte sind zur Geheimhaltung zufällig leicht verändert. Werte 1 und 2 kommen nicht vor (werden zu 0 oder ≥ 3), „–“ = 0, Teilwerte ergeben nicht exakt die Summe. Auf 100 m ist das Rauschen groß (Median-Abweichung Summe vs. Teilwerte ca. 20 %), auf 1 km klein (ab ca. 50 Haushalten je Zelle < 5 %), auf 10 km vernachlässigbar.

| Datensatz (InfDB-Tabelle)        | In InfDB | Zähleinheit | Spalten / Kategorien                                                                                                                                  |
| -------------------------------- | -------- | ----------- | ----------------------------------------------------------------------------------------------------------------------------------------------------- |
| `bevoelkerungszahl`              | ja       | Personen    | `Einwohner`                                                                                                                                           |
| `durchschn_haushaltsgroesse`     | ja       | –           | `DurchschnHHGroesse` (Personen je Haushalt)                                                                                                            |
| `haushaltsgroesse`               | **nein** (im Import angelegt, inaktiv) | Haushalte | `Insgesamt_Haushalte`, `1_Person`, `2_Personen`, `3_Personen`, `4_Personen`, `5_Personen`, `6_Personen_und_mehr`                         |
| `eigentuemerquote`               | ja       | % Wohnungen | `Eigentuemerquote` (Anteil vom Eigentümer bewohnter Wohnungen); auf 100 m 69 %, auf 1 km 32 % der Werte als „statistisch unsicher“ markiert           |
| `wohnflaeche_wohnung`            | ja       | m²          | `durchschnFlaechejeWohn`                                                                                                                              |
| `gebaeude_anzahl_wohnungen`      | ja       | Gebäude     | `Insgesamt_Gebaeude`, `1_Wohnung`, `2_Wohnungen`, `3bis6_Wohnungen`, `7bis12_Wohnungen`, `13undmehr_Wohnungen`                                        |
| `gebaeude_typ_groesse`           | ja       | Gebäude     | `FreiEFH`, `EFH_DHH`, `EFH_Reihenhaus`, `Freist_ZFH`, `ZFH_DHH`, `ZFH_Reihenhaus`, `MFH_3bis6Wohnungen`, `MFH_7bis12Wohnungen`, `MFH_13undmehrWohnungen`, `AndererGebaeudetyp` |
| `gebaeude_baujahr_mikrozensus`   | ja       | Gebäude     | `Vor1919`, `a1919bis1948`, `a1949bis1978`, `a1979bis1990`, `a1991bis2000`, `a2001bis2010`, `a2011bis2019`, `a2020undspaeter`                          |
| `heizungsart`                    | ja       | Wohnungen   | `Fernheizung`, `Etagenheizung`, `Blockheizung`, `Zentralheizung`, `Einzel_Mehrraumoefen`, `keine_Heizung`                                             |
| `heizungsart_ueberwiegend`       | ja       | Gebäude     | wie `heizungsart`                                                                                                                                     |
| `energietraeger`                 | ja       | Wohnungen   | `Gas`, `Heizoel`, `Holz_Holzpellets`, `Biomasse_Biogas`, `Solar_Geothermie_Waermepumpen`, `Strom` (ohne Wärmepumpen), `Kohle`, `Fernwaerme`, `kein_Energietraeger` |
| `energietraeger_heizung`         | ja       | Gebäude     | wie `energietraeger`                                                                                                                                  |

Hinweis Energieträger: Wärmepumpen sind nicht separat ausgewiesen, sondern mit Solar- und Geothermie zusammengefasst.

---

## 4 Zensus 2022 Tab. 5000H-2002 – Haushaltsgröße × Wohnungen im Gebäude

- Dateien: `5000H-2002_de.csv` (Deutschland), `5000H-2002_de_Gemeinden.csv` (alle 10.786 Gemeinden)
- Zähleinheit: Haushalte
- Dimensionen: Haushaltsgröße (1, 2, 3, 4, 5, 6+ Personen) × Wohnungen im Gebäude (1, 2, 3–6, 7–12, 13+)
- Gemeindeebene: Zellen mit ≥ 50 Haushalten enthalten 99 % aller Haushalte; Rauschen dort gering

Deutschland, Anteil je Spalte:

| Haushaltsgröße | 1 Whg. | 2 Whg. | 3–6 Whg. | 7–12 Whg. | 13+ Whg. | Gesamt |
| -------------- | ------ | ------ | -------- | --------- | -------- | ------ |
| 1 Person       | 20,8 % | 41,3 % | 51,7 %   | 56,0 %    | 66,5 %   | 43,4 % |
| 2 Personen     | 38,1 % | 34,0 % | 28,2 %   | 26,0 %    | 19,9 %   | 30,5 % |
| 3 Personen     | 18,2 % | 12,4 % | 10,3 %   | 9,4 %     | 6,7 %    | 12,4 % |
| 4 Personen     | 15,5 % | 8,3 %  | 6,3 %    | 5,7 %     | 4,3 %    | 9,1 %  |
| 5 Personen     | 4,9 %  | 2,6 %  | 2,2 %    | 1,9 %     | 1,5 %    | 3,0 %  |
| 6+ Personen    | 2,4 %  | 1,4 %  | 1,3 %    | 1,1 %     | 0,9 %    | 1,6 %  |
| Haushalte (Mio.) | 12,89 | 5,00  | 8,92     | 7,97      | 5,45     | 40,24  |

---

## 5 Zensus 2022 Tab. 4000W-0016 – Eigentumsquote nach Gebäudetyp

- Dateien: `4000W-0016_de.csv` (16 Bundesländer), `4000W-0016_de_Gemeinden.csv` (alle Gemeinden)
- Wert: Anteil der vom Eigentümer bewohnten an allen bewohnten Wohnungen, in %. Keine Anzahlen.
- Kennzeichen je Wert: `e` normal, `()` eingeschränkt aussagekräftig, `-` kein Wert. Bundesländer durchgehend `e`; Gemeinden bei Doppelhaushälften/Reihenhäusern teils `()` oder `-`.

Bundesländer, Eigentumsquote in %:

| Gebäudetyp           | SH   | HH   | NI   | HB   | NW   | HE   | RP   | BW   | BY   | SL   | BE   | BB   | MV   | SN   | ST   | TH   |
| -------------------- | ---- | ---- | ---- | ---- | ---- | ---- | ---- | ---- | ---- | ---- | ---- | ---- | ---- | ---- | ---- | ---- |
| Insgesamt            | 47,6 | 21,6 | 51,1 | 35,8 | 40,6 | 46,6 | 54,4 | 51,6 | 49,3 | 59,4 | 16,3 | 45,5 | 39,5 | 34,3 | 43,0 | 46,2 |
| EFH freistehend      | 86,9 | 86,7 | 88,7 | 88,4 | 88,9 | 89,7 | 89,4 | 90,2 | 88,8 | 93,1 | 91,0 | 92,6 | 92,5 | 94,7 | 93,7 | 93,9 |
| EFH Doppelhaushälfte | 76,2 | 81,8 | 71,5 | 85,4 | 84,2 | 85,6 | 81,1 | 86,2 | 77,8 | 88,5 | 89,7 | 85,5 | 86,9 | 92,6 | 90,6 | 91,6 |
| EFH Reihenhaus       | 74,1 | 70,0 | 75,4 | 82,6 | 82,2 | 83,4 | 79,9 | 83,5 | 77,5 | 85,6 | 77,1 | 75,0 | 80,2 | 86,2 | 84,5 | 87,5 |
| ZFH freistehend      | 46,8 | 48,9 | 52,9 | 48,2 | 57,2 | 63,9 | 60,1 | 60,5 | 65,1 | 64,0 | 58,1 | 63,9 | 61,6 | 66,7 | 67,5 | 71,2 |
| ZFH Doppelhaushälfte | 41,7 | 44,4 | 40,0 | 44,1 | 49,6 | 56,2 | 50,6 | 54,2 | 54,1 | 55,2 | 56,0 | 58,2 | 58,8 | 65,1 | 64,2 | 67,5 |
| ZFH Reihenhaus       | 28,1 | 18,9 | 34,8 | 40,9 | 43,8 | 50,1 | 47,2 | 51,4 | 48,7 | 54,9 | 31,0 | 44,3 | 45,9 | 54,1 | 53,8 | 60,3 |
| MFH 3–6 Whg.         | 15,6 | 14,9 | 17,7 | 17,6 | 18,8 | 24,3 | 22,1 | 31,8 | 26,1 | 22,7 | 15,5 | 10,4 | 15,8 | 17,5 | 13,9 | 19,9 |
| MFH 7–12 Whg.        | 11,3 | 8,8  | 13,3 | 14,5 | 13,3 | 15,3 | 15,5 | 27,4 | 19,1 | 16,0 | 8,3  | 2,8  | 4,8  | 5,0  | 4,1  | 5,0  |
| MFH 13+ Whg.         | 13,4 | 6,0  | 14,0 | 9,7  | 13,9 | 14,5 | 17,4 | 26,2 | 18,0 | 20,2 | 7,6  | 3,2  | 3,3  | 3,9  | 1,8  | 3,3  |
| Anderer Gebäudetyp   | 26,8 | 17,9 | 36,3 | 23,6 | 25,9 | 31,1 | 42,5 | 37,5 | 34,3 | 52,5 | 10,0 | 24,9 | 29,0 | 24,1 | 32,1 | 36,9 |

EFH = Einfamilienhaus (1 Wohnung), ZFH = Zweifamilienhaus (2 Wohnungen), MFH = Mehrfamilienhaus (≥ 3 Wohnungen).

---

## 6 Zensus 2022 Tab. 3000G-1009 – Gebäude nach Bauweise

- Dateien: `3000G-1009_de.csv` (Deutschland), `3000G-1009_de_Gemeinden.csv` (alle Gemeinden)
- Zähleinheit: Gebäude mit Wohnraum (Anzahl und %)

Deutschland:

| Bauweise                                   | Gebäude    | Anteil |
| ------------------------------------------ | ---------- | ------ |
| Freistehendes Ein- oder Mehrfamilienhaus   | 12.567.902 | 63,0 % |
| Doppelhaushälfte                           | 2.794.483  | 14,0 % |
| Gereihtes Ein- oder Mehrfamilienhaus       | 3.792.264  | 19,0 % |
| Anderer Gebäudetyp                         | 802.622    | 4,0 %  |
| Insgesamt                                  | 19.957.268 | 100 %  |

---

## 7 MaStR – Marktstammdatenregister (Bundesnetzagentur)

Register aller netzgekoppelten Stromerzeuger und -speicher; Download als Gesamtdatenexport (XML) oder z. B. über das Python-Paket `open-mastr`. Nicht in der InfDB.

**Datenschutz:** Für Anlagen ≤ 30 kW (praktisch alle privaten) werden Straße, Hausnummer und Koordinaten **nicht** veröffentlicht – nur Postleitzahl und Gemeindeschlüssel.

### 7a PV-Anlagen (`EinheitSolar`)

| Feld                                   | Werte / Einheit                                                                                         |
| -------------------------------------- | ------------------------------------------------------------------------------------------------------- |
| `ArtDerSolaranlage`                    | Gebäudesolaranlage, Freiflächensolaranlage, Steckerfertige Solaranlage (Balkonkraftwerk), Sonstige       |
| `Nutzungsbereich`                      | Haushalt, Gewerbe/Handel/Dienstleistungen, Industrie, Landwirtschaft, Öffentliches Gebäude, Sonstige    |
| `Bruttoleistung`, `Nettonennleistung`  | kW                                                                                                      |
| `AnzahlModule`                         | Anzahl                                                                                                  |
| `Hauptausrichtung`, `Nebenausrichtung` | Himmelsrichtung (Katalogwerte, u. a. 8 Himmelsrichtungen)                                               |
| `HauptausrichtungNeigungswinkel`       | Neigungsklasse (Katalogwerte; zum 01.10.2025 angepasst, z. B. „< 5° horizontal“, „90° vertikal“)        |
| `Inbetriebnahmedatum`                  | Datum                                                                                                   |
| `EinheitBetriebsstatus`                | in Betrieb, stillgelegt, in Planung, …                                                                  |
| `Einspeisungsart`                      | Volleinspeisung, Teileinspeisung (Eigenverbrauch)                                                       |
| `SpeicherAmGleichenOrt`                | ja / nein                                                                                               |
| `Postleitzahl`, `Gemeindeschluessel`   | immer vorhanden                                                                                         |
| `Laengengrad`, `Breitengrad`           | nur > 30 kW                                                                                             |

### 7b Batteriespeicher (`EinheitStromSpeicher`)

| Feld                                         | Werte / Einheit                                         |
| -------------------------------------------- | ------------------------------------------------------- |
| `Technologie`, `Batterietechnologie`         | Batterie (Lithium, Blei, …), Pumpspeicher, …            |
| `Bruttoleistung`, `Nettonennleistung`        | kW                                                      |
| Nutzbare Speicherkapazität                   | kWh; steht in der Tabelle `AnlageStromSpeicher` (`NutzbareSpeicherkapazitaet`), verknüpft über `SpeMastrNummer` |
| `AcDcKoppelung`                              | AC / DC                                                 |
| `GemeinsamRegistrierteSolareinheitMastrNummer` | Verweis auf die zugehörige PV-Anlage                  |
| `Inbetriebnahmedatum`, `EinheitBetriebsstatus` | wie PV                                                |
| `Postleitzahl`, `Gemeindeschluessel`, Koordinaten | wie PV                                             |

Wärmepumpen und E-Autos sind **nicht** im MaStR.

---

## 8 KfW-Energiewendebarometer 2022 – Tabellenband

Für PV und Batterie ersetzt durch den Tabellenband 2025 (Abschnitt 10). PV enthält hier teilweise Balkonkraftwerke; Wärmepumpe zählt auch, wenn sie nicht die Hauptheizung ist.

Repräsentative Telefonbefragung von ca. 4.300 Haushalten (gewichtet). Einheit: **Anteil der Haushalte, die in einem Gebäude mit der Technologie wohnen** bzw. sie besitzen (E-Auto). Nur Einzelmerkmale bzw. eine Kreuzung (Haustyp × Eigentum), keine weiteren Kombinationen.

Tabelle 4 – vorhanden:

| Gruppe (n)                        | Energiewender | Solarthermie | PV     | Wärmepumpe | Holzpellets | E-Auto* | Batterie | KWK   |
| --------------------------------- | ------------- | ------------ | ------ | ---------- | ----------- | ------- | -------- | ----- |
| Alle (4.286)                      | 28,9 %        | 10,6 %       | 9,0 %  | 9,4 %      | 6,4 %       | 5,0 %   | 2,2 %    | 1,6 % |
| Eigentum (2.764)                  | 41,0 %        | 17,1 %       | 14,6 % | 10,6 %     | 10,8 %      | 8,0 %   | 4,7 %    | 1,7 % |
| Miete (1.506)                     | 19,3 %        | 5,4 %        | 4,5 %  | 8,4 %      | 2,9 %       | 2,7 %   | 0,3 %    | 1,5 % |
| EFH/ZFH (2.576)                   | 41,4 %        | 17,0 %       | 14,5 % | 10,9 %     | 11,0 %      | 8,0 %   | 4,3 %    | 2,4 % |
| MFH (1.696)                       | 18,5 %        | 5,3 %        | 4,5 %  | 8,1 %      | 2,5 %       | 2,5 %   | 0,4 %    | 0,9 % |
| EFH/ZFH, Eigentum (2.324)         | 44,9 %        | 19,1 %       | 16,4 % | 11,0 %     | 11,7 %      | 9,1 %   | 5,3 %    | 1,5 % |
| EFH/ZFH, Miete (249)              | 27,8 %        | 9,0 %        | 7,1 %  | 10,7 %     | 8,0 %       | 3,8 %   | 0,5 %    | 6,0 % |
| MFH, Eigentum (435)               | 23,2 %        | 8,3 %        | 5,9 %  | 9,0 %      | 6,2 %       | 2,8 %   | 1,4 %    | 2,5 % |
| MFH, Miete (1.255)                | 17,6 %        | 4,6 %        | 4,1 %  | 8,0 %      | 1,9 %       | 2,4 %   | 0,3 %    | 0,6 % |
| Landgemeinde < 5 Tsd. EW (425)    | 44,7 %        | 20,2 %       | 16,2 % | 9,9 %      | 11,4 %      | 8,6 %   | 4,7 %    | 0,5 % |
| Kleinstadt 5–20 Tsd. (1.071)      | 37,9 %        | 15,1 %       | 11,7 % | 14,3 %     | 9,5 %       | 6,7 %   | 3,5 %    | 1,2 % |
| Mittelstadt 20–100 Tsd. (1.008)   | 26,8 %        | 9,1 %        | 9,5 %  | 7,4 %      | 4,3 %       | 4,5 %   | 1,7 %    | 1,1 % |
| Großstadt ≥ 100 Tsd. (1.560)      | 18,5 %        | 6,1 %        | 5,0 %  | 6,3 %      | 2,8 %       | 3,4 %   | 1,3 %    | 1,5 % |
| Einkommen Q1 (615)                | 16,2 %        | 5,0 %        | 5,5 %  | 4,5 %      | 4,3 %       | 1,1 %   | 0,8 %    | 0,9 % |
| Einkommen Q2 (793)                | 26,4 %        | 9,3 %        | 8,8 %  | 8,3 %      | 7,8 %       | 2,4 %   | 2,1 %    | 0,5 % |
| Einkommen Q3 (976)                | 33,0 %        | 13,4 %       | 9,9 %  | 9,9 %      | 6,3 %       | 5,9 %   | 1,8 %    | 1,3 % |
| Einkommen Q4 (1.349)              | 38,0 %        | 11,5 %       | 12,9 % | 14,9 %     | 6,4 %       | 11,6 %  | 4,2 %    | 2,1 % |

\* E-Auto inkl. Plug-in-Hybrid, Brennstoffzelle und Vollhybrid.
EFH/ZFH = Ein-/Zweifamilienhaus, MFH = Mehrfamilienhaus. Eigentum/Miete bezieht sich auf die Wohnung des Haushalts. Einkommen = Nettoäquivalenzeinkommen in Quartilen (nicht in der InfDB vorhanden).

Tabelle 5 (geplant in 12 Monaten) und Tabelle 6 (vorhanden oder geplant) haben dieselbe Struktur.

---

## 9 KfW-Energiewendebarometer 2023 – Bericht

Grafik 24: Anteil Mieterhaushalte vs. Anteil Energiewendehaushalte je Bundesland (Mittel EWB 2022 und 2023), $R^2 = 0{,}49$. Energiewendehaushalt = mindestens eine der abgefragten Technologien, nicht PV-spezifisch. Mieterquote laut Text: Deutschland 55 %, Ostdeutschland 64 %, Großstädte 75 %, Landgemeinden 29 %.

---

## 10 KfW-Energiewendebarometer 2025 – Tabellenband

Repräsentative Telefonbefragung von 5.119 Haushalten (gewichtet), Feldzeit 11.12.2024–31.03.2025. Werte nur **ganzzahlig** angegeben. Änderungen gegenüber 2022:

- PV = nur Aufdach-PV; Balkonkraftwerke werden seit 2025 gesondert erhoben und herausgerechnet (in Tabelle 4 aber nicht ausgewiesen).
- Wärmepumpe zählt seit 2024 nur, wenn sie die Hauptheizung ist.
- Kreuzung Haustyp × Eigentum: „Wohnung“ statt „MFH“.

Tabelle 4 – vorhanden:

| Gruppe (n)                        | Energiewender | Solarthermie | PV   | Wärmepumpe | Holzpellets | E-Auto* | Batterie | KWK |
| --------------------------------- | ------------- | ------------ | ---- | ---------- | ----------- | ------- | -------- | --- |
| Alle (5.119)                      | 33 %          | 11 %         | 16 % | 8 %        | 6 %         | 9 %     | 9 %      | 1 % |
| Eigentum (3.480)                  | 53 %          | 19 %         | 29 % | 14 %       | 11 %        | 16 %    | 19 %     | 1 % |
| Miete (1.616)                     | 18 %          | 5 %          | 7 %  | 3 %        | 3 %         | 5 %     | 2 %      | 1 % |
| EFH/ZFH (3.740)                   | 49 %          | 19 %         | 28 % | 13 %       | 9 %         | 15 %    | 17 %     | 1 % |
| MFH (2.375)                       | 20 %          | 5 %          | 7 %  | 4 %        | 5 %         | 5 %     | 2 %      | 1 % |
| EFH/ZFH, Eigentum (2.905)         | 58 %          | 22 %         | 34 % | 15 %       | 9 %         | 18 %    | 22 %     | 1 % |
| EFH/ZFH, Miete (277)              | 24 %          | 9 %          | 9 %  | 6 %        | 5 %         | 4 %     | 2 %      | 2 % |
| Wohnung, Eigentum (572)           | 40 %          | 7 %          | 9 %  | 8 %        | 16 %        | 8 %     | 5 %      | 2 % |
| Wohnung, Miete (1.337)            | 17 %          | 5 %          | 6 %  | 3 %        | 3 %         | 5 %     | 2 %      | 1 % |
| Landgemeinde < 5 Tsd. EW (536)    | 52 %          | 24 %         | 32 % | 10 %       | 11 %        | 13 %    | 18 %     | 0 % |
| Kleinstadt 5–20 Tsd. (1.324)      | 43 %          | 15 %         | 22 % | 13 %       | 9 %         | 11 %    | 13 %     | 1 % |
| Mittelstadt 20–100 Tsd. (1.263)   | 34 %          | 10 %         | 14 % | 6 %        | 9 %         | 9 %     | 8 %      | 2 % |
| Großstadt ≥ 100 Tsd. (1.897)      | 18 %          | 4 %          | 7 %  | 4 %        | 1 %         | 7 %     | 3 %      | 1 % |
| Einkommen Q1 (705)                | 16 %          | 5 %          | 6 %  | 2 %        | 5 %         | 1 %     | 3 %      | 1 % |
| Einkommen Q2 (1.064)              | 29 %          | 10 %         | 12 % | 7 %        | 6 %         | 7 %     | 4 %      | 2 % |
| Einkommen Q3 (1.263)              | 38 %          | 13 %         | 19 % | 6 %        | 11 %        | 9 %     | 11 %     | 1 % |
| Einkommen Q4 (1.413)              | 50 %          | 16 %         | 23 % | 15 %       | 4 %         | 19 %    | 16 %     | 2 % |

\* E-Auto inkl. Plug-in-Hybrid, Brennstoffzelle und Vollhybrid.

Tabelle 5 (geplant in 12 Monaten) und Tabelle 6 (vorhanden oder geplant) haben dieselbe Struktur.

---

## 11 KfW-Energiewendebarometer 2025 – Bericht

Grafik 4.1 – Stromversorgung nach Wohnsituation (Kategorien schließen sich aus; Balkonkraftwerk = ohne Aufdach-PV):

| Gruppe             | Aufdach-PV | Balkonkraftwerk | Ökostromtarif ohne eigene Erzeugung |
| ------------------ | ---------- | --------------- | ----------------------------------- |
| Alle Haushalte     | 16 %       | 4 %             | 29 %                                |
| Eigenheimbesitzer  | 34 %       | 6 %             | 22 %                                |
| Wohnungseigentümer | 9 %        | 5 %             | 29 %                                |
| Mieter             | 7 %        | 2 %             | 33 %                                |

Grafik 4.5 – Anteil der Haushalte mit Aufdach-PV, die auch einen Batteriespeicher nutzen: 2021 17 %, 2022 24 %, 2023 31 %, 2024 45 %, 2025 55 %.

Weitere Grafiken u. a. zu Energiewendehaushalten nach Baujahr (3.4), Heizungsart nach Einkommen/Region/Siedlungsdichte/Baujahr (5.x) und E-Autos nach Einkommen/Alter/Wohnsituation (6.x).

---

## 12 KfW-Energiewendebarometer 2026 – Bericht

Nur Fließtext und Grafiken, **keine Kreuztabellen** (Tabellenband noch nicht veröffentlicht). Werte aus dem Text, Anteil aller Haushalte:

| Kennzahl                                           | Wert |
| -------------------------------------------------- | ---- |
| Haushalte mit Aufdach-PV                           | 18 % (Vorjahr 16 %) |
| davon mit Batteriespeicher                         | 55 % (vor drei Jahren 31 %) |
| Haushalte nur mit Balkonkraftwerk                  | 5 % (insgesamt ca. 6 % mit Balkonkraftwerk) |
| Haushalte mit E-Auto (rein elektrisch oder Plug-in-Hybrid) | gut 10 % (Vorjahr 7 %) |
| Haushalte, die mit Gas oder Öl heizen              | 63 % |
| Mindestens eine Energiewende-Technologie: eigenes EFH/ZFH vs. Mietwohnung | 59 % vs. 15 % |

Grafiken (nur als Bild, Werte teils ablesbar) u. a. zu: Stromversorgung nach Wohnsituation, Heizungsart nach Eigentumsverhältnis/Einkommen/Region/Baujahr, E-Autos nach Einkommen/Alter/Wohnsituation/Region.

---

## 13 MiD 2023 – Codepläne (nur Struktur)

Mobilität in Deutschland 2023, Mikrodaten auf Haushalts-, Personen- und Autoebene. **Die Daten selbst liegen nicht vor** (Lizenz, nur Nutzer); die Codepläne beschreiben Variablen und Codes. Datensätze: Haushalte, Personen, Wege, Autos, Reisen, Tagesreisen, Etappen. Jeder Datensatz hat einen Gewichtungsfaktor.

Relevante Variablen:

| Datensatz | Variable        | Bedeutung                     | Codes / Werte                                                                                                           |
| --------- | --------------- | ----------------------------- | ----------------------------------------------------------------------------------------------------------------------- |
| Haushalte | `H_GR`          | Haushaltsgröße                | Anzahl Personen                                                                                                         |
| Haushalte | `H_MIETE`       | Miete oder Eigentum           | 1 Miete, 2 Eigentum, 3 anderes                                                                                          |
| Haushalte | `H_ANZAUTO`     | Anzahl Autos im Haushalt      | 0, 1, 2, 3 (= 3 und mehr)                                                                                               |
| Haushalte | `haustyp`       | Gebäudetyp (Siedlungsblock)   | 1 Ein-/Zweifamilienhaus, 2 Mehrfamilienhaus, 3 Geschosswohnungsbau, 4 sonstiges                                         |
| Haushalte | `RegioStaRGem5` | Gemeindetyp                   | 51 Metropole, 52 Regiopole/Großstadt, 53 zentrale Stadt/Mittelstadt, 54 städtischer Raum, 55 kleinstädtischer/dörflicher Raum |
| Haushalte | `BLAND`         | Bundesland                    | 1–16                                                                                                                    |
| Haushalte | `oek_status`    | ökonomischer Status           | 1 sehr niedrig … 5 sehr hoch                                                                                            |
| Autos     | `A_ANTRIEB`     | Antriebsart                   | 1 Benzin, 2 Diesel, 3 Hybrid ohne Ladeanschluss, 4 Plug-in-Hybrid, 5 rein elektrisch, 6 Gas, 7 anderes                  |
| Autos     | `A_STELL`       | üblicher Stellplatz zu Hause  | 1/2 öffentlicher Straßenraum, 3 Parkhaus/Tiefgarage, 4 Garage/Carport/Privatgrundstück, 5 sonstiges                     |
| Autos     | `A_LADEN`       | Lademöglichkeit zu Hause      | 1 Ladesäule, 2 normale Steckdose, 3 keine, 4 wird geschaffen                                                            |
| Autos     | `H_ID`          | Verknüpfung zum Haushalt      | –                                                                                                                       |

Damit sind z. B. Tabellen „Anzahl Autos bzw. Antriebsart nach Haushaltsgröße × Miete/Eigentum × Gebäudetyp × Gemeindetyp“ auswertbar (durch den Nutzer).

---

## 14 InfDB-Tool ro-heat (`ro_heat`)

InfDB-Tool (`tools/ro-heat`), läuft je Gemeinde: `bash tools/tools.sh -t ro-heat <AGS>`. Legt TABULA-Konstruktionen (Materialschichten aus `opendata.tabula_type_elements`, `tabula_layers`, `tabula_materials`, je Haustyp `SFH`/`TH`/`MFH`/`AB` und Baualtersklasse) auf die Hüllflächen des Gebäudes aus `basedata.building_surface_area`. Fensterfläche = 0,2 m² je m² beheizter Fläche (`floor_area` × `floor_number` × 0,75), von der Wandfläche abgezogen. Die Sanierung von Wand, Dach und Fenster wird je Bauteil simuliert (Lebensdauer normalverteilt, Sanierungsquoten aus der ro-heat-Konfiguration).

| Tabelle                        | Spalte                                     | Bedeutung                                                                 |
| ------------------------------ | ------------------------------------------ | ------------------------------------------------------------------------- |
| `buildings_rc`                 | `resistance`                               | 1/$H_{\text{T}}$ in K/W ($H_{\text{T}} = \sum U A$ der Hülle, Flächen × 0,8) |
| `buildings_rc`                 | `capacitance`                              | Wärmekapazität in J/K                                                     |
| `buildings_refurbished_status` | `construction_year`, `outer_wall`, `rooftop`, `window` | eigenes gezogenes Baujahr, Sanierungsjahr je Bauteil (= Baujahr, wenn nie saniert); `window` > Baujahr → `window_replacement_year` |
| `annual_heating_demand`        | `heating:demand[kWh]`, `pmax`              | Jahresheizwärmebedarf und Höchstlast mit Wetter 2023 (ohne Lüftung)       |

## 15 DIN/TS 12831-1 – Norm-Außentemperaturen je Postleitzahl

`src/objecttypegenerator/data/din_ts_12831/design_temperatures.csv`: Norm-Außentemperatur (−19,2 bis −6,6 °C), Jahresmitteltemperatur, Höhe und Koordinaten von 8.176 Postleitzahlen nach DIN/TS 12831-1:2020-04, 6.3.1 (DWD 1995–2012). Die Norm liefert die Werte auf CD-ROM, die nicht vorliegt (**noch zu beschaffen**). Übernommen aus dem districtgenerator der RWTH Aachen (EBC, `districtgenerator/data/site_data.txt`, Commit 43fcbf1, MIT-Lizenz, `LICENSE-districtgenerator.txt`), der DIN/TS 12831-1 als Quelle nennt. Änderungen: führende Nullen der Postleitzahlen ergänzt, Spalte `Zone` entfernt, Koordinaten auf 5 Nachkommastellen gerundet; 15 Postleitzahlen ohne Koordinaten. Die Postleitzahl des Gebäudes kommt aus `basedata.buildings.postcode` (Integer, ohne führende Null).

Bis 28.10.2026: 519 Referenzorte nach DIN EN 12831 Beiblatt 1, übernommen aus tsib.
