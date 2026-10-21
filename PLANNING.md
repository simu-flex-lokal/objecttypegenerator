# PLANNING – ObjektTypeGenerator

| #   | Fragestellung                                  | Status                                     |
| --- | ---------------------------------------------- | ------------------------------------------ |
| 1   | Personenanzahl für Haushalte?                  | abgeschlossen, implementiert               |
| 2   | Eigentum / Miete je Haushalt?                  | Zwischenlösung (Zensus 4000W) implementiert |
| T   | Technologien verteilen (generisch, 3–8)?       | abgeschlossen, implementiert (inkl. E3)    |
| 3   | PV verteilen und dimensionieren?               | abgeschlossen, implementiert               |
| 4   | Batteriespeicher verteilen und dimensionieren? | abgeschlossen, implementiert               |
| 5   | Wärmepumpen verteilen und dimensionieren?      | implementiert (H_T aus ro-heat), $\theta_i$ und Sanierung offen |
| 6   | Wärmespeicher verteilen und dimensionieren?    | Verteilung implementiert, Größe Platzhalter |
| 7   | E-Autos verteilen?                             | Zwischenlösung (Methodik T) implementiert  |
| 8   | Balkonkraftwerke verteilen und dimensionieren? | Zwischenlösung (Methodik T, E3) implementiert |

Die Implementierung liegt in `src/objekttypegenerator/` (Nutzung siehe README). Abschnitte mit **Umsetzung** halten fest, wie offene Punkte im Code entschieden wurden.

---

## 1 – Personenanzahl pro Haushalt

**Ziel:** Haushaltsgrößen $s_1, \dots, s_{H_b}$ je Wohngebäude $b$ mit $s_i \in \{1, \dots, 6\}$ und $\sum_i s_i = P_b$, realistisch verteilt.

**Datenquellen**

- **D1 – InfDB `basedata.buildings`:** `occupants` → $P_b$, `households` → $H_b$ und Gebäudekategorie (Anzahl Wohnungen), `building_type`. Beide Werte sind modelliert, keine Beobachtungen: Einwohner der 100-m-Zelle volumenproportional verteilt, min. 1, Fallback nächste besetzte Zelle; Haushalte = `max(1, round(occupants / Ø-Haushaltsgröße der 100-m-Zelle))`. `households` wird als Anzahl bewohnter Wohnungen interpretiert. Achtung: `08_fill_households.sql` hat einen Bug – Nearest-Neighbor-Fallback wird berechnet, aber nie geschrieben, und berechnet zudem `assigned_occupants` statt Haushalte (Copy-Paste aus 07) → `households` kann NULL sein.
- **D2 – Zensus 2022, durchschnittliche Haushaltsgröße im 100-m-Gitter:** Schätzung fehlender `households` als $\max(1, \operatorname{round}(P_b / \bar{s}_{\text{Zelle}}))$.
- **D3 – Zensus 2022, Tab. 5000H-2002:** $P(\text{Haushaltsgröße} \mid \text{Wohnungen im Gebäude})$ auf Gemeindeebene, Gebäudekategorien 1, 2, 3–6, 7–12, 13+ Wohnungen, Haushaltsgrößen 1–5 und 6+ → Anteile $p_k$. Fallback bei fehlenden oder unsicheren Werten: Bundesland- bzw. Deutschland-Verteilung derselben Tabelle.

**Methodik**

Für die Bestimmung der Personenanzahl pro Haushalt nutzen wir die Zensus-Tabelle 5000H-2002 (Haushaltsgröße × Wohnungen im Gebäude) auf Gemeindeebene sowie die InfDB-Gebäudedaten `occupants`, `households` und `building_type`, wobei wir fehlende Haushaltszahlen über die durchschnittliche Haushaltsgröße der 100-m-Zelle schätzen. Für jedes Gebäude $b$ mit $H_b$ Haushalten und $P_b$ Personen entnehmen wir der Zensus-Tabelle die Anteile $p_k$ der Haushaltsgrößen $k=1,\dots,6$ (6 = „6 und mehr“) für die passende Gebäudekategorie (1, 2, 3–6, 7–12, 13+ Wohnungen). Wir starten mit der erwarteten Anzahl $n_k = H_b \cdot p_k$, runden ganzzahlig und passen die $n_k$ dann so an, dass die beiden Randbedingungen $\sum n_k = H_b$ und $\sum v_k n_k = P_b$ exakt erfüllt sind, wobei $v_k$ die Personen je Haushalt sind (für 6+ z. B. 6,5). Die Anpassung erfolgt durch Verschieben einzelner Haushalte zwischen den Größenklassen, was die Haushaltszahl unverändert lässt und die Personenzahl gezielt korrigiert; bei nur einem Haushalt im Gebäude entfällt die Verteilung und die Größe ist direkt $P_b$. Als Fallback, wenn Gemeinde- oder Kategoriedaten fehlen oder unsicher sind, verwenden wir die Bundesland- oder Deutschland-Verteilung derselben Tabelle.

**Umsetzung** (`domain/household_sizes.py`)

- **Gezogene Zusammensetzung** (seit 20.10.2026): Die Größen der $H_b$ Haushalte werden als unabhängige Größen mit den Wahrscheinlichkeiten $q_s$ gezogen, unter der Bedingung $\sum_i s_i = P_b$. Exakt gelöst wird das über eine Zustandssumme $Z[h, p]$ (Faltungen): erst die erste Größe aus ihrer bedingten Verteilung, dann die nächste usw. Der Zufallsstrom „household_sizes“ ist je Gemeinde geseedet, die Ergebnisse sind also reproduzierbar.
- **Klasse 6+:** Der Anteil $p_6$ wird geometrisch auf 6, 7, 8, … verteilt, sodass der Mittelwert 6,5 ist (wie in T5): $q_s = p_6 \cdot \tfrac{2}{3} \cdot (\tfrac{1}{3})^{s-6}$.
- **Warum gezogen?** Zwei Varianten wurden in Reichshof verglichen:
  - Runden + Verschieben (Entwurf): schiebt immer denselben Haushalt weiter, z. B. 6 Personen in 2 Haushalten → 1 + 5.
  - Wahrscheinlichste Zusammensetzung: legt alle Gebäude mit gleichem $(P_b, H_b)$ auf dieselbe Zusammensetzung (4 Personen in 2 Haushalten immer 2 + 2, obwohl 1 + 3 bedingt 47 % hat).

  Selbstkonsistenztest: Gebäude werden aus den Reichshof-Zensusanteilen erzeugt, und gemessen wird, wie gut jedes Verfahren die wahren Größen zurückgewinnt (Abweichung der Anteile, Summe über die Klassen):

  | | Runden + Verschieben | wahrscheinlichste | gezogen |
  | --- | --- | --- | --- |
  | Testdaten (wahre Größen bekannt) | 14,1 pp | 9,2 pp | 0,7 pp |
  | reale InfDB-Daten, Abweichung zum Zensus | 21,1 pp | 10,8 pp | 11,0 pp |
  | davon Klasse „2 Wohnungen“ (reale Daten) | 45 pp | 59 pp | 28 pp |

  Nur das Ziehen bringt keinen eigenen Fehler mit. Die verbleibende Abweichung auf realen Daten stammt vollständig aus der InfDB-Eingabe.
- **Rest-Abweichung = InfDB-Eingabe:** Gebäude mit einem Haushalt erhalten direkt $P_b$ Personen; die volumenproportionalen InfDB-Einwohner ergeben dort 27 % 3-Personen-Haushalte statt 17,5 %. Außerdem liegt $P_b/H_b$ höher als im Zensus (2,33 statt 2,25; in ZFH 2,30 statt 1,99).
- $p_k$ = Teilwerte / Summe der sechs Teilwerte, nicht die separat gestörte Zeile „Insgesamt“. Fallback je (Gemeinde, Gebäudekategorie): Gemeinde, wenn alle sechs Werte bekannt sind (kein „.“) und zusammen ≥ 50 Haushalte ergeben; sonst Bundesland (Summe seiner Gemeinden); sonst Deutschland.
- Plausibilisierung von `households`: Wegen `GREATEST(ROUND(occupants / NULL), 1) = 1` in der InfDB werden Werte neu geschätzt, die NULL sind oder mehr als 6 Personen je Haushalt ergeben (`max_mean_household_size`). Geschätzt wird mit der Ø-Haushaltsgröße der 100-m-Zelle, sonst der Gemeinde (5000H); anschließend gilt $1 \le H_b \le P_b$.

---

## 2 – Eigentum / Miete je Haushalt

**Ziel:** Für jeden Haushalt soll bestimmt werden ob er im Eigentum wohnt oder zur Miete.
...
Noch keine Lösung, da Zensus 2022 1. Eigentumsquote bestimmt (also als % Wert) und 2. EFH, MFH jeweils noch unterteilt nach Reihenhaus, Doppelhaushälfte und Freistehend, was nicht kompatibel ist mit pylovos infDB.

**Umsetzung (Zwischenlösung)** (`domain/tenure.py`)

- Jeder Haushalt wird mit der Eigentumsquote der Zensus-Tabelle 4000W-0016 seiner Gemeinde gezogen: $\text{Eigentum} \sim \text{Bernoulli}(\text{Quote})$.
- Der Gebäudetyp folgt aus der Haushaltszahl: 1 → EFH, 2 → ZFH, 3–6 / 7–12 / 13+ → MFH.
- EFH- und ZFH-Quoten werden über die Bauweisen (freistehend, DHH, Reihenhaus) gemittelt. Gewichte sind die Gebäudezahlen je Bauweise der Gemeinde (3000G-1009). Diese enthalten auch MFH und sind daher nur näherungsweise.
- Kennzeichen: „-“ (keine solchen Wohnungen) erhält das Gewicht 0; „()“ und „.“ werden durch den Bundeslandwert ersetzt.
- Daraus folgt $q$ = Eigentümer-Haushalte / Haushalte des Gebäudes. Bei ZFH gilt damit $q \in \{0, ½, 1\}$.
- Plausibilität: Mit diesen Quoten wohnen bundesweit 44,2 % der Haushalte im Eigentum, nach Gemeindetyp 69 / 57 / 44 / 25 %. Das passt zu den 42 % der KfW-Sollverteilung (Methodenband 2025, Tab. 2).

---

## T – Verteilung von Technologien (gilt für 3–8)

**Ziel:** Für jede Technologie $t$ wird mit derselben Methodik bestimmt, ob sie in einem Gebäude vorhanden ist. Die Wahrscheinlichkeit stammt für jede Technologie aus einer per IPF erzeugten Kreuzmatrix aus Haustyp × Eigentum und Gemeindetyp. Die Technologien unterscheiden sich nur in ihren KfW-Werten und in den Erweiterungen, die sie nutzen (Tabellen T.1 und T.2). Die Dimensionierung ist technologiespezifisch und steht im jeweiligen Abschnitt.

**Datenquellen**

- **T1 – KfW-Energiewendebarometer 2025, Tabellenband, Tab. 4:** Anteil der Haushalte mit Technologie $t$, jeweils bezogen auf alle Haushalte der Gruppe, (a) nach Haustyp × Eigentum und (b) nach Stadt- und Gemeindetyp. Beide Gliederungen gibt es für alle Technologien, aber nur einzeln, nicht gekreuzt. „Wohnung“ entspricht unserer Kategorie MFH. Gemeindetypen nach BBSR anhand der Einwohnerzahl: Landgemeinde (< 5.000), Kleinstadt (5.000 bis < 20.000), Mittelstadt (20.000 bis < 100.000), Großstadt (≥ 100.000). Ersatz durch den Tabellenband 2026, sobald veröffentlicht.
- **T2 – InfDB `basedata.buildings`:** `building_type` → Kategorie EFH/ZFH (SFH, TH) bzw. MFH (MFH, AB); `households` für den Eigentümeranteil $q$; `gemeindeschluessel` → Gemeinde.
  **Offen – Gebäudetypen (Plausibilisierung Reichshof):**
  1. *Unsere Seite:* Die InfDB definiert MFH ausdrücklich als MFH mit 3–6 Wohnungen plus freistehende ZFH plus ZFH-Doppelhaushälften (`infdb-basedata-buildings/sql/buildings_sql/14_fill_building_type_postprocessing.sql`, Abgleich mit dem Zensus-Gitter). Die Zuordnung MFH → KfW „Wohnung“ zählt damit ZFH als Wohnungen. In Reichshof sind ca. 75 % der InfDB-MFH Zweifamilienhäuser (Zensus: 908 ZFH und 315 MFH; InfDB: 1.137 MFH). Vorschlag: die KfW-Kategorie aus der Haushaltszahl ableiten (1–2 → EFH/ZFH, ≥ 3 → MFH), wie bereits für Eigentum und die Gewichte T6.
  2. *InfDB (nicht pylovo), Ursache geprüft am 20.10.2026:* Die InfDB hat in Reichshof 4.191 Wohngebäude, der Zensus 5.994 (5.519 in den 100-m-Zellen). Hauptursache ist ein Fehler im InfDB-Import: In NRW bestehen viele Gebäude aus BuildingParts (Reichshof 22 %, Oberhausen 7,5 %, Bayern 0 %). Nur die Parts tragen Geometrie und Höhe. `infdb-import/sql/sur_ids.sql` und `sur_table.sql` ordnen Flächen nur Objektklasse 901 (Building) zu, nie 902 (BuildingPart). Der Inner Join in `bld_view.sql` verwirft diese Gebäude daher vollständig: In Reichshof erreichen 0 von 3.108 Gebäuden mit Parts `building_view`, darunter 2.068 Wohngebäude. Mit den Parts kämen ca. 6.130 Wohngebäude heraus, plausibel zum Zensus. Folge: gleiche Einwohnerzahl auf zu wenige Gebäude, also zu viele Haushalte je Gebäude (In Gebäuden mit 1 Wohnung leben laut InfDB 35,7 % der Haushalte, laut Zensus 50,3 %). Kleinere Effekte: Codes 2460 (Parken) → „Public“, 1310 (Freizeit) → „Residential“; Hausnummern sind immer NULL (`bld.sql`). Folge im ObjektTypeGenerator: Eigentümeranteil 50,5 % statt 64,5 %; die Ziehung selbst ist korrekt (erwartet aus den InfDB-Klassen: 50,4 %).
- **T3 – Eigentum/Miete je Haushalt** (Ergebnis aus Punkt 2): Eigentümer-Haushalte je Gebäude → $q$.
- **T4 – KfW-Energiewendebarometer 2023, Bericht, Grafik 24:** Mieterquote vs. Anteil Energiewendehaushalte je Bundesland ($R^2 = 0{,}49$); stützt den Einfluss des Eigentumsverhältnisses.
- **T5 – Stadt- und Gemeindetyp je Gemeinde:** für alle Gemeinden Deutschlands (Gewichte, T6) und für das Untersuchungsgebiet. Offen: dieselbe Zuordnung wie die KfW verwenden. Die KfW-Fußnote nennt nur die Einwohnergrenzen; die amtliche BBSR-Typisierung bezieht zusätzlich Gemeindeverbände und zentralörtliche Funktion ein. **Umsetzung (Annahme):** Es werden nur die KfW-Einwohnergrenzen angewendet. Die Einwohnerzahl wird aus 5000H-2002 als Σ Haushaltsgröße × Haushalte geschätzt (6+ als 6,5), zählt also nur Personen in Privathaushalten. Ergebnis: 7.861 Landgemeinden, 2.242 Kleinstädte, 606 Mittelstädte und 77 Großstädte. Das entspricht 13 / 26 / 28 / 34 % der Haushalte. Eine BBSR-Zuordnung kann den Klassifikator ersetzen (`domain/municipality_types.py`).
- **T6 – Zensus 2022 auf Gemeindeebene, Gewichte $N_{g,r}$** (liegt in `additional-information/`): Haushalte je Gemeinde nach Wohnungen im Gebäude (5000H-2002) multipliziert mit der Eigentumsquote des passenden Gebäudetyps (4000W-0016) und nach Gemeindetyp (T5) summiert. EFH/ZFH = 1 bzw. 2 Wohnungen, die Eigentumsquote von EFH und ZFH jeweils als Mittel über die Bauweisen, gewichtet mit 3000G-1009; MFH = 3–6, 7–12, 13+ Wohnungen. Werte mit Kennzeichen „()“ oder „-“ werden durch den Bundeslandwert ersetzt.
- **T7 – Zensus 2022, bewohnte Wohnungen nach Gebäudetyp × Eigentumsverhältnis × Baujahr auf Gemeindeebene:** Gewichte $N_{g,r,a}$ für Erweiterung E2 mit dem Merkmal Baujahr, nach Gemeindetyp summiert. **Noch zu beschaffen** (Tabellennummer in der Zensus-Datenbank klären). **Umsetzung (Zwischenlösung):** Bis T7 vorliegt, gilt Unabhängigkeit, $N_{g,r,a} = N_{g,r}\,\pi_a$. $\pi_a$ ist die Sollverteilung der Haushalte nach Baujahr aus dem KfW-Methodenband 2025, Tab. 2 (infas 360): 1800–1979 57,7 %, 1980–2009 27,0 %, 2010–2023 15,3 %. Die Klasse 1980–2009 wird nach Jahren aufgeteilt: ≤ 1978 57,7 %, 1979–1994 13,5 %, 1995–2001 6,3 %, ≥ 2002 22,5 % (`data/kfw/construction_period_shares.yaml`). Damit ergibt $\sum_a \pi_a p_{t,a}$ 9,9 % statt 8 %. Der Baujahr-Rand wird deshalb mit dem Faktor 0,81 skaliert (2002+: 33 % → ca. 27 %).

**Methodik**

Für jede Technologie $t$ werden alle Gebäude in denselben Schritten behandelt:

1. **Kategorie:** Das Gebäude wird EFH/ZFH (SFH, TH) oder MFH (MFH, AB) zugeordnet → $k$.
2. **Eigentümeranteil:** $q$ ist der Anteil der Eigentümer-Haushalte an allen Haushalten des Gebäudes (bei EFH ist $q \in \{0, 1\}$, bei ZFH $q \in \{0, ½, 1\}$).
3. **Gemeindetyp:** Über `gemeindeschluessel` und T5 wird der Gemeindetyp $r$ zugeordnet.
4. **Kreuzmatrix:** Für $t$ wird einmal bundesweit per IPF die Matrix $p_{t,g,r}$ erzeugt (siehe unten).
5. **Gebäudewahrscheinlichkeit:** Die Werte der Matrix werden mit $q$ gemischt:

   $$
   p_t = q \cdot p_{t,(k,\,\text{Eigentum}),\,r} + (1 - q) \cdot p_{t,(k,\,\text{Miete}),\,r}.
   $$

6. **Bernoulli-Ziehung:** Für jedes zugelassene Gebäude wird $X_t \sim \text{Bernoulli}(p_t)$ gezogen; das Ergebnis ist das binäre Attribut aus Tabelle T.1.

**Kreuzmatrix per IPF (Schritt 4).** Gesucht ist für jede Gruppe $g \in \{$ EFH/ZFH Eigentum, EFH/ZFH Miete, MFH Eigentum, MFH Miete $\}$ und jeden Gemeindetyp $r \in \{$ Landgemeinde, Kleinstadt, Mittelstadt, Großstadt $\}$ eine Wahrscheinlichkeit $p_{t,g,r}$, sodass die mit $N_{g,r}$ (T6) gewichteten Mittel beide Ränder aus T1 treffen:

$$
\frac{\sum_r N_{g,r} \, p_{t,g,r}}{\sum_r N_{g,r}} = p_{t,g} \;\; \text{(Tabelle T.1)}, \qquad
\frac{\sum_g N_{g,r} \, p_{t,g,r}}{\sum_g N_{g,r}} = p_{t,r} \;\; \text{(Tabelle T.2)}.
$$

Da Haustyp, Eigentum und Gemeindetyp nicht unabhängig sind (in Landgemeinden wohnen mehr Haushalte im eigenen EFH), werden die Ränder nicht multipliziert, sondern gemeinsam kalibriert. Ausgehend von $p_{t,g,r}^{(0)} = p_{t,\text{Alle}}$ werden abwechselnd beide Ränder angepasst, bis sich die Werte nicht mehr ändern:

$$
p_{t,g,r} \leftarrow p_{t,g,r} \cdot \frac{p_{t,g} \sum_r N_{g,r}}{\sum_r N_{g,r} \, p_{t,g,r}}, \qquad
p_{t,g,r} \leftarrow p_{t,g,r} \cdot \frac{p_{t,r} \sum_g N_{g,r}}{\sum_g N_{g,r} \, p_{t,g,r}}.
$$

Da die KfW-Werte gerundet sind, ergeben die Ränder mit den Gewichten nicht exakt denselben Gesamtanteil. Deshalb wird **jeder Rand** vorab so skaliert, dass sein gewichtetes Mittel den KfW-Wert „Alle“ ergibt. Damit stimmt der bundesweite Anteil exakt mit der KfW überein. Faktoren mit KfW 2025 (Haustyp×Eigentum / Gemeindetyp / Baujahr): PV 0,98 / 1,00; Batterie 0,97 / 1,01; WP 1,01 / 1,05 / 0,81; E-Auto 0,92 / 0,96; Balkonkraftwerk 1,09 / 0,99.

Die IPF-Lösung hat die Form $p = \alpha_g \beta_r (\gamma_a)$ (nur Haupteffekte). Sie hängt weder vom Startwert noch von der Reihenfolge der Ränder ab. Abgebrochen wird über das größte Residuum der Ränder. Eine Rate über 1 bricht die Kalibrierung mit einem Fehler ab; es wird nicht abgeschnitten.

**Hinweis zur Auswertung:** Die KfW-Anteile beziehen sich auf Haushalte. Abgleiche müssen deshalb mit den Haushalten gewichtet werden. Der Anteil der *Gebäude* mit PV liegt deutlich höher als 16 % (synthetische Bundesstichprobe: 25 %), weil Einfamilienhäuser je Haushalt viel häufiger PV haben.

Es werden vorerst die KfW-2025-Werte verwendet, da die KfW-2026-Kreuztabellen noch nicht veröffentlicht sind. Sobald der Tabellenband 2026 vorliegt, werden die Werte in den Tabellen T.1 und T.2 und die Ränder der Erweiterungen ersetzt; die Methodik bleibt gleich.

**Erweiterungen**

Eine Technologie kann den Ablauf um festgelegte Erweiterungen ergänzen. Die Erweiterungen sind technologieneutral beschrieben; welche Technologie welche nutzt, steht in Tabelle T.1.

**E1 – Voraussetzung** (ändert Schritt 6). Kommt $t$ nur zusammen mit einer anderen Technologie $s$ vor (z. B. Batteriespeicher nur mit PV), wird nur auf Gebäuden mit $s$ gezogen. Da beide KfW-Anteile auf alle Haushalte der Gruppe bezogen sind, gilt

$$
p(t \mid s) = \frac{p_t}{p_s},
$$

mit $p_s$ ebenfalls aus Schritt 5. Enthält Tab. 4 keinen Wert für $t$, wird $p(t \mid s)$ direkt gesetzt und im Abschnitt der Technologie begründet. Gezogen wird $X_t \sim \text{Bernoulli}\big(p(t \mid s)\big)$. Eine Technologie mit Voraussetzung wird erst nach ihrer Voraussetzung verteilt (PV vor Batteriespeicher).

**E2 – Zusatzmerkmal** (ändert Schritt 4). Liegt für $t$ ein weiterer KfW-Rand vor, z. B. nach Baualtersklasse $a$, wird er als dritter Rand in dasselbe IPF aufgenommen. Die Kreuzmatrix wird zu $p_{t,g,r,a}$ mit den Gewichten $N_{g,r,a}$ (T7), und zu den beiden Bedingungen oben kommt

$$
\frac{\sum_{g,r} N_{g,r,a} \, p_{t,g,r,a}}{\sum_{g,r} N_{g,r,a}} = p_{t,a}
$$

hinzu. Das IPF passt reihum alle drei Ränder an, jeweils mit derselben Anpassungsregel wie oben; der Rand $p_{t,a}$ wird ebenfalls vorab auf den Gesamtanteil skaliert. Schritt 5 lautet dann

$$
p_t = q \cdot p_{t,(k,\,\text{Eigentum}),\,r,\,a} + (1 - q) \cdot p_{t,(k,\,\text{Miete}),\,r,\,a}.
$$

*Umsetzung:* Je Gebäude wird ein konkretes Baujahr gleichverteilt innerhalb der InfDB-Klasse gezogen und eindeutig einer KfW-Klasse zugeordnet. Das entspricht im Erwartungswert dem „anteilig nach Jahren“ aus Abschnitt 5. Die Heizlast verwendet dieses Baujahr nicht (Abschnitt 5).

**E3 – Ausschluss** (ändert Schritt 6, neu für Abschnitt 8). Schließen sich $t$ und eine andere Technologie $s$ in den KfW-Kategorien gegenseitig aus, wird nur auf Einheiten ohne $s$ gezogen, mit

$$
p(t \mid \neg s) = \frac{p_t}{1 - p_s}.
$$

Beispiel: Ein Balkonkraftwerk wird nur für Haushalte ohne Aufdach-PV gezählt. Wie bei E1 wird $t$ erst nach $s$ verteilt.

**Einheit der Ziehung.** Die KfW-Anteile beziehen sich auf Haushalte. Technologien, die einem einzelnen Haushalt gehören (E-Auto, Balkonkraftwerk), werden deshalb je Haushalt gezogen. Statt mit $q$ zu mischen, gilt dabei das gezogene Eigentumsverhältnis des Haushalts (Abschnitt 2). Ist $s$ eine Gebäudetechnologie, nutzen E1 und E3 die Wahrscheinlichkeit $p_s$ des Gebäudes, also die mit $q$ gemischte. Dadurch gilt $E[X_t] = p_t$ exakt. Das Objekttyp-Label eines Haushalts kombiniert Gebäude- und Haushaltstechnologien (z. B. `PV+BAT+WP+WS+EV`).

**Tabelle T.1 – Parameter je Technologie, Rand Haustyp × Eigentum** (KfW 2025, Tab. 4)

| Technologie (Abschnitt)      | Alle  | EFH/ZFH Eigentum | EFH/ZFH Miete | MFH Eigentum | MFH Miete | Erweiterungen             | Attribut                   |
| ---------------------------- | ----- | ---------------- | ------------- | ------------ | --------- | ------------------------- | -------------------------- |
| Aufdach-PV (3)               | 16 %  | 34 %             | 9 %           | 9 %          | 6 %       | –                         | `pv_vorhanden`             |
| Batteriespeicher (4)         | 9 %   | 22 %             | 2 %           | 5 %          | 2 %       | E1: PV                    | `batterie_vorhanden`       |
| Wärmepumpe, Hauptheizung (5) | 8 %   | 15 %             | 6 %           | 8 %          | 3 %       | E2: Baualtersklasse       | `waermepumpe_vorhanden`    |
| Wärmespeicher (6)            | –     | –                | –             | –            | –         | E1: WP, $p(t \mid s) = 1$ | `waermespeicher_vorhanden` |
| E-Auto (7)                   | 9 %   | 18 %             | 4 %           | 8 %          | 5 %       | – (je Haushalt)           | `eauto_vorhanden`          |
| Balkonkraftwerk (8)          | 4 %   | 6 %              | 2 %           | 5 %          | 2 %       | E3: PV (je Haushalt)      | `balkonkraftwerk_vorhanden` |

**Tabelle T.2 – Parameter je Technologie, Rand Gemeindetyp** (KfW 2025, Tab. 4)

| Technologie (Abschnitt)      | Landgemeinde | Kleinstadt | Mittelstadt | Großstadt |
| ---------------------------- | ------------ | ---------- | ----------- | --------- |
| Aufdach-PV (3)               | 32 %         | 22 %       | 14 %        | 7 %       |
| Batteriespeicher (4)         | 18 %         | 13 %       | 8 %         | 3 %       |
| Wärmepumpe, Hauptheizung (5) | 10 %         | 13 %       | 6 %         | 4 %       |
| Wärmespeicher (6)            | –            | –          | –           | –         |
| E-Auto (7)                   | 13 %         | 11 %       | 9 %         | 7 %       |
| Balkonkraftwerk (8)          | 5 %          | 5 %        | 4 %         | 3 %       |

Wärmespeicher und Balkonkraftwerke sind in Tab. 4 nicht enthalten; für den Wärmespeicher wird $p(t \mid s) = 1$ gesetzt (Abschnitt 6). Für Balkonkraftwerke gibt es im KfW-Bericht 2025 Werte nach Gemeindetyp (Grafik 4.2) und nach Wohnsituation (Grafik 4.1). E-Autos sind in Tab. 4 enthalten, aber inklusive Vollhybrid und je Haushalt statt je Gebäude. Balkonkraftwerk: Grafik 4.1 (Eigenheimbesitzer 6 %, Wohnungseigentümer 5 %, Mieter 2 % → beide Miet-Gruppen; Alle 4 %) und Grafik 4.2 (nach Siedlungsdichte, in den vier Gemeindetypen). Alle Werte stehen in `src/objekttypegenerator/data/kfw/kfw_2025.yaml`; für 2026 wird nur diese Datei ersetzt.

---

## 3 – PV verteilen und dimensionieren

**Ziel:** Für jedes Gebäude soll bestimmt werden, ob eine PV-Anlage vorhanden ist, und diese dimensioniert werden.

**Datenquellen**

- **D1 – Ergebnis aus Abschnitt T:** `pv_vorhanden`, Gebäudekategorie EFH/ZFH bzw. MFH.
- **D2 – MaStR `EinheitSolar`** (Bundesnetzagentur, dl-de/by-2-0, z. B. via Gesamtdatenexport / open-mastr; nicht in der InfDB). Filter: `ArtDerSolaranlage` = Gebäudesolaranlage, `Nutzungsbereich` = Haushalt, `EinheitBetriebsstatus` = in Betrieb, `Bruttoleistung` ≤ 30 kW, `Inbetriebnahmedatum` ≤ 31.03.2025 (Ende der KfW-Erhebung 2025). Genutzt: empirische Verteilung von `Bruttoleistung`.

**Verteilung**

Generische Methodik nach Abschnitt T, Zeile „Aufdach-PV“ in den Tabellen T.1 und T.2, ohne Erweiterungen. Die KfW-Werte enthalten nur Aufdach-PV, Balkonkraftwerke sind herausgerechnet.

**Dimensionierung**

Für die Dimensionierung der Anlagen auf Gebäuden mit `pv_vorhanden = true` ziehen wir die Bruttoleistung aus der empirischen Verteilung des MaStR (D2). Alternativ, falls MaStR nicht nutzbar ist, verwenden wir eine pauschale Heuristik: $P \sim \mathcal{U}(3, 10)$ kWp für EFH/ZFH und $P \sim \mathcal{U}(5, 20)$ kWp für MFH. Dachflächen, Ausrichtung und Neigung aus `building_surface` werden in dieser Phase nicht berücksichtigt; sie sind als Verfeinerung in einer späteren Phase vorgesehen (Belegungsgrad dann ca. 0,5, abgeleitet aus Literaturwerten).

*Umsetzung:* `objekttypegenerator derive-mastr` wendet die Filter aus D2 auf die open-mastr-Datenbank an und schreibt Quantildateien (1001 Stützstellen) nach `data/derived/`. Fehlt die Datei, gilt die Heuristik (Konfiguration `sizing.pv_kwp`). Das MaStR kennt keinen Gebäudetyp; die MaStR-Verteilung gilt daher für EFH/ZFH und MFH gleichermaßen.

**Offen – MaStR laden (Plausibilisierung Reichshof, 19.10.2026):** Die Fallback-Heuristik unterschätzt die PV-Leistung deutlich: Median 6,6 kWp, MaStR Reichshof (Haushalts-Gebäudesolaranlagen ≤ 30 kW, in Betrieb bis 31.03.2025, 955 Einheiten) Median 9,2 kWp, P10 4,7, P90 14,0. Bis `download-mastr` und `derive-mastr` gelaufen sind, sind die PV- und Speichergrößen nur Platzhalter. Die Anzahl stimmt bereits: 1.022 Gebäude mit PV gegenüber 909 MaStR-Betreibern.

**Alternative**

Im Projekt [eGon-data](https://egon-data.readthedocs.io/en/latest/_modules/egon/data/datasets/power_plants/pv_rooftop_buildings.html) werden MaStR-Daten direkt auf Gebäude verteilt. Der Ansatz ist nicht direkt nutzbar, aber mit entsprechendem Zeitaufwand adaptierbar.

---

## 4 – Batteriespeicher verteilen und dimensionieren

**Ziel:** Für jedes Gebäude mit PV-Anlage soll bestimmt werden, ob ein Batteriespeicher vorhanden ist, und dieser gegebenenfalls in seiner nutzbaren Kapazität dimensioniert werden.

**Datenquellen**

- **D1 – Ergebnis aus Abschnitt T und Punkt 3:** `pv_vorhanden`, `batterie_vorhanden`, PV-Leistung $P_{\text{PV}}$.
- **D2 – MaStR `EinheitStromSpeicher` / `AnlageStromSpeicher` / `EinheitSolar`** (Bundesnetzagentur, dl-de/by-2-0, z. B. via Gesamtdatenexport / open-mastr; nicht in der InfDB). Filter: Speicher über `GemeinsamRegistrierteSolareinheitMastrNummer` mit einer PV-Anlage verknüpft, `EinheitBetriebsstatus` = in Betrieb, `Inbetriebnahmedatum` ≤ 31.03.2025. Genutzt: `NutzbareSpeicherkapazitaet` (→ $C$) aus `AnlageStromSpeicher` und `Bruttoleistung` (→ $P_{\text{PV}}$) der verknüpften `EinheitSolar`.

**Verteilung**

Generische Methodik nach Abschnitt T, Zeile „Batteriespeicher“ in den Tabellen T.1 und T.2, mit Erweiterung E1 (Voraussetzung PV): Ein Batteriespeicher wird nie ohne PV-Anlage installiert, gezogen wird daher nur auf Gebäuden mit `pv_vorhanden = true` mit $p(\text{Batterie} \mid \text{PV}) = p_{\text{Bat}} / p_{\text{PV}}$. Für $q \in \{0, 1\}$ ergibt sich:

| Gruppe (KfW 2025)       | $p_{\text{Bat}}$ | $p_{\text{PV}}$ | $p(\text{Batterie} \mid \text{PV})$ |
| ----------------------- | ---------------- | --------------- | ----------------------------------- |
| EFH/ZFH, Eigentum       | 22 %             | 34 %            | ≈ 65 %                              |
| EFH/ZFH, Miete          | 2 %              | 9 %             | ≈ 22 %                              |
| Wohnung (MFH), Eigentum | 5 %              | 9 %             | ≈ 56 %                              |
| Wohnung (MFH), Miete    | 2 %              | 6 %             | ≈ 33 %                              |

Für ein MFH mit $q = 0{,}5$ ergibt sich beispielsweise $p_{\text{Bat}} = 3{,}5\,\%$, $p_{\text{PV}} = 7{,}5\,\%$ und damit $p(\text{Batterie} \mid \text{PV}) \approx 47\,\%$. Die Werte sind bundesweite Mittel über alle Gemeindetypen; im Modell werden $p_{\text{Bat}}$ und $p_{\text{PV}}$ je Gemeindetyp aus den Kreuzmatrizen (Abschnitt T, Schritt 4) genommen.

**Dimensionierung**

Für die Dimensionierung koppeln wir die Speicherkapazität an die zuvor gezogene PV-Anlagenleistung. Dazu leiten wir aus dem MaStR (D2) das empirische Verhältnis $r = C / P_{\text{PV}}$ (kWh je kWp) ab. Aus den verknüpften Paaren bilden wir die empirische Verteilung von $r$ und ziehen für jedes Gebäude mit `batterie_vorhanden = true` einen Wert $r$; die Speicherkapazität ergibt sich als

$$
C = P_{\text{PV}} \cdot r.
$$

Dadurch variiert die Speichergröße nicht nur mit der PV-Leistung, sondern auch im Verhältnis zur PV-Anlage. In einer späteren Phase kann die Verteilung nach PV-Leistungsklassen und Gebäudetyp geschichtet werden.

*Umsetzung:* Die Verteilung von $r$ kommt aus `derive-mastr`. Ohne MaStR-Datei gilt der Platzhalter $r = 1{,}0$ kWh/kWp (`sizing.battery_kwh_per_kwp`).

**Offen – MaStR laden:** Mit dem PV-Fallback ist auch die Speicherkapazität zu klein: Median 6,6 kWh, MaStR Reichshof 9,6 kWh (577 Speicher bis 31.03.2025). Das Verhältnis passt mit ca. 1,0 kWh/kWp; zu klein ist nur die PV-Leistung (siehe Abschnitt 3). Die Anzahl passt: 641 Gebäude gegenüber 577 MaStR-Speichern.

---

## 5 – Wärmepumpen verteilen und dimensionieren

**Ziel:** Für jedes Gebäude soll das binäre Attribut `waermepumpe_vorhanden` bestimmt werden. Es gibt an, ob eine Wärmepumpe die primäre Heizquelle des Gebäudes ist. Pro Gebäude wird genau eine primäre Heizung angenommen. Ist eine Wärmepumpe vorhanden, wird ihre thermische Leistung bestimmt.

**Datenquellen**

- **D1 – KfW-Energiewendebarometer 2025, Bericht, Grafik 5.5:** Anteil Haushalte mit Wärmepumpe als primärer Heizquelle nach Baujahr: bis 1978 3 %, 1979–1994 3 %, 1995–2001 5 %, 2002–2025 33 % → Rand $p_{t,a}$ für Erweiterung E2.
- **D2 – InfDB `basedata.buildings`:** `construction_year` → Baualtersklasse $a$ (E2); `households` → Anzahl Haushalte; `centroid` → Standort.
- **D3 – Zensus 2022, Ø-Wohnfläche je Wohnung im 100-m-Gitter** (InfDB `wohnflaeche_wohnung`): beheizte Fläche $A_{\text{ref}}$ des Gebäudes (Lüftung).
- **D4 – InfDB-Tool ro-heat, `ro_heat.buildings_rc`:** Transmissionswärmeverlust $H_{\text{T}} = \sum_j U_j A_j = 1/$`resistance` je Gebäude. ro-heat legt TABULA-Konstruktionen (`opendata.tabula_*`) auf die eigenen Hüllflächen des Gebäudes (`basedata.building_surface_area`; Fenster 0,2 m² je m² beheizter Fläche) und simuliert die Sanierung je Bauteil.
- **D5 – DIN EN 12831, Norm-Außentemperaturen** von 519 Referenzorten, übernommen aus tsib (MIT-Lizenz; `data/din_en_12831/design_temperatures.csv`). Von tsib werden nur diese Tabelle und die Formel übernommen, nicht das Paket.

**Verteilung**

Generische Methodik nach Abschnitt T, Zeile „Wärmepumpe, Hauptheizung“ in den Tabellen T.1 und T.2, mit Erweiterung E2: Zusatzmerkmal Baualtersklasse $a$, Rand aus D1, Gewichte $N_{g,r,a}$ aus T7. Das Baujahr ist für Wärmepumpen der stärkste bekannte Einflussfaktor (3 % vor 1995 gegenüber 33 % ab 2002) und wird deshalb fest berücksichtigt. Es wird angenommen, dass pro Gebäude höchstens eine zentrale Wärmepumpe als primäre Heizquelle installiert ist.

Hinweis: `construction_year` ist in der InfDB je Gebäude zufällig aus der Baujahresverteilung der 100-m-Zelle gezogen. Der Baujahr-Effekt trifft daher die Anzahl der Wärmepumpen je Zelle, aber nicht zwingend das einzelne Gebäude.

Offen: Die Baualtersklassen von InfDB und Zensus (u. a. 1979–1990, 1991–2000, 2001–2010) passen nicht exakt zu den KfW-Grenzen 1994/1995 und 2001/2002. Vorschlag: überlappende Klassen anteilig nach Jahren auf die KfW-Klassen aufteilen. *Umsetzung:* Je Gebäude wird ein Baujahr innerhalb der InfDB-Klasse gezogen („-1919“ ab 1860, „2020-“ bis 2022). Das entspricht im Erwartungswert der anteiligen Aufteilung (siehe E2). Gewichte $N_{g,r,a}$: Zwischenlösung aus T7.

**Dimensionierung**

Die Wärmepumpe wird auf die Norm-Heizlast des Gebäudes nach DIN EN 12831 ausgelegt. Die Formel folgt tsibs `calcDesignHeatLoad`; übernommen werden nur die Formel und die Tabelle der Norm-Außentemperaturen (D5), nicht das Paket. Die Dimensionierung hängt nicht vom Haustyp ab.

$$
P_{\text{WP}} = \Phi_{\text{HL}} = \big(H_{\text{T}} + H_{\text{V}}\big)(\theta_i - \theta_e), \qquad H_{\text{V}} = \rho c_p \cdot n \cdot A_{\text{ref}} \cdot h_{\text{Raum}}.
$$

- **Transmission:** $H_{\text{T}} = \sum_j U_j A_j$ aus ro-heat (D4). Die Flächen $A_j$ sind die Hüllflächen des Gebäudes selbst, kein skaliertes Typgebäude.
- **Lüftung:** $H_{\text{V}}$ aus Luftwechsel $n$, beheizter Fläche $A_{\text{ref}} = $ `households` × Ø-Wohnfläche der 100-m-Zelle (D3) und Raumhöhe $h_{\text{Raum}}$.
- **Standort:** $\theta_e$ ist die Norm-Außentemperatur des nächstgelegenen Referenzorts (D5) zum Gebäudemittelpunkt.

Warmwasser ist in $\Phi_{\text{HL}}$ nicht enthalten.

| Größe | Wert | Quelle | Konfiguration |
| --- | --- | --- | --- |
| $H_{\text{T}}$ | je Gebäude (W/K) | ro-heat, `ro_heat.buildings_rc`: $1/$`resistance` (D4) | `data.input.heat_loss_schema` |
| $\rho c_p$ | 1,2 kg/m³ · 1006 J/(kg K) | Luft, wie tsib | Konstante |
| $n$ | 0,6 1/h | TABULA Deutschland: Nutzung 0,4 + Infiltration 0,2 (in allen deutschen Typgebäuden, außer 2002–2009: 0,1) | `sizing.heat_pump.ventilation.air_change_per_hour` |
| $h_{\text{Raum}}$ | 2,5 m | TABULA | `sizing.heat_pump.ventilation.room_height_m` |
| $A_{\text{ref}}$ | `households` × Ø-Wohnfläche | Zensus 100-m-Gitter (D3); Zellen ohne Wert: haushaltsgewichtetes Mittel der übrigen Gebäude der Gemeinde (Reichshof: 11 % der Gebäude) | – |
| $\theta_e$ | −20 … −10 °C | DIN EN 12831 Beiblatt 1, nächster von 519 Referenzorten (D5) | `run.design_temperatures` |
| $\theta_i$ | 20 °C | offen (siehe unten) | `sizing.heat_pump.indoor_temperature_c` |

**Ablauf in der InfDB**

1. InfDB-Import und `infdb-basedata-buildings`: Gebäude, Hüllflächen (`basedata.building_surface_area`) und TABULA-Tabellen (`opendata.tabula_*`).
2. ro-heat je Gemeinde: `bash tools/tools.sh -t ro-heat <AGS>` (in infdb-pylovo) schreibt `ro_heat.buildings_rc`.
3. ObjektTypeGenerator: `objekttypegenerator run --ags <AGS>` liest $H_{\text{T}}$ zusätzlich zu den Gebäuden (`sql/select_transmission_heat_losses.sql`).

Fehlt Schritt 2, werden Wärmepumpen verteilt, aber nicht dimensioniert (auch kein Wärmespeichervolumen). Die Anzahl steht in den Diagnosen (`unsized_heat_pumps`), und der Lauf gibt eine Warnung aus. Ohne InfDB wird $H_{\text{T}}$ als Eingabespalte `transmission_heat_loss_w_per_k` übergeben.

*Umsetzung:* Formel, Lüftung, $\theta_e$-Suche und $A_{\text{ref}}$ in `domain/heat_load.py`; Aufruf in `application/technology_sizing.py`; $H_{\text{T}}$ liest `adapters/infdb.py`; die Tabelle der Norm-Außentemperaturen liegt in `data/din_en_12831/design_temperatures.csv`.

**Entscheidung 20.10.2026 – tsib als Paket entfernt.** Bis dahin wurde tsib aufgerufen: Typgebäude nach `building_type` und Baujahr, dessen Flächen auf $A_{\text{ref}}$ skaliert. Das koppelte die Größe an den Haustyp, und die Skalierung ist für kleine Gebäude falsch. tsib behält die Geschosszahl und verkleinert Dach und Boden nur mit dem Faktor $1 + (\text{Verhältnis} - 1)/\text{Geschosse}$. Das MFH-Typgebäude der neueren Baujahre (1.305 m², 5 Geschosse, 17 Wohnungen) bekam bei 200 m² Wohnfläche 267 m² Dach und 267 m² Boden: 22,5 kW bzw. 112 W/m², das EFH-Typgebäude bei gleicher Fläche 9,0 kW bzw. 45 W/m². Weil die InfDB Zweifamilienhäuser als MFH führt, traf das in Reichshof vor allem Gebäude mit 2 Haushalten.

**Plausibilisierung Reichshof** (InfDB develop, 20.10.2026; dieselben 677 Gebäude mit Wärmepumpe):

| Wärmepumpenleistung | tsib (bis 20.10.2026) | $H_{\text{T}}$ aus ro-heat |
| --- | --- | --- |
| alle, Median (P10 / P90) | 6,5 kW (5,4 / 22,6) | 8,2 kW (5,4 / 16,3) |
| Haustyp EFH/ZFH (585) | 6,1 kW | 7,7 kW |
| Haustyp MFH (92) | 24,1 kW | 13,4 kW |
| davon 2 Haushalte (73) | 23,6 kW | 12,3 kW |
| je Haushalt nach Baujahr | – | bis 1978 10,0 kW, 1979–1994 9,4 kW, 1995–2001 7,4 kW, ab 2002 6,5 kW |
| Wärmespeicher, Median | 282 l | 341 l |

Zum Vergleich: ro-heats eigene Höchstlast `pmax` (stündliches Wetter 2023, ohne Lüftung) liegt für dieselben Gebäude im Median bei 5,2 kW. Der Unterschied kommt aus der Lüftung und der kälteren Norm-Außentemperatur.

Offen:

- $\theta_i$: tsib setzt 22,917 °C fest, verwendet werden 20 °C; DIN EN 12831 liegt nicht vor.
- **Sanierung:** ro-heat simuliert die Sanierung je Bauteil unabhängig davon, ob eine Wärmepumpe gezogen wurde. Die frühere Regel „Wärmepumpe und Baujahr vor 1995 → saniert“ entfällt; eine Wärmepumpe kann daher in einem unsanierten Altbau landen.
- **Baujahr:** ro-heat zieht sein Baujahr selbst innerhalb der InfDB-Klasse, unabhängig vom Baujahr der Verteilung (E2). Bei Klassen über eine KfW-Grenze (1991–2000, 2001–2010) können beide in verschiedene KfW-Klassen fallen.
- **U-Werte:** ro-heat wählt die TABULA-Konstruktion je Bauteil nach InfDB-`building_type` (SFH, TH, MFH, AB). Nur die Materialien hängen davon ab, nicht die Flächen.
- **Vereinfachungen in $H_{\text{T}}$ (ro-heat):** keine Temperatur-Korrekturfaktoren $b_j$ und kein Zuschlag 1,45 für den Boden (beides hatte tsib), keine Wärmebrücken; die Hüllflächen werden mit `Heated_Area_Ratio` = 0,8 multipliziert.

---

## 6 – Wärmespeicher verteilen und dimensionieren

**Ziel:** Für jedes Gebäude mit Wärmepumpe wird ein Wärmespeicher angelegt und dimensioniert. Der Wärmespeicher fasst Heizungspuffer und Trinkwarmwasserspeicher zu einem gemeinsamen Speicher zusammen.

**Datenquellen**

- **D1 – Ergebnis aus Punkt 5:** `waermepumpe_vorhanden`.
- **D2 – Quelle für die Dimensionierung:** **noch zu beschaffen** (nicht im KfW-Energiewendebarometer enthalten).

**Verteilung**

Generische Methodik nach Abschnitt T, Zeile „Wärmespeicher“ in Tabelle T.1, mit Erweiterung E1 (Voraussetzung Wärmepumpe). Das KfW-Energiewendebarometer enthält keine Angaben zu Wärmespeichern; es wird daher $p(\text{Wärmespeicher} \mid \text{WP}) = 1$ gesetzt, d. h. jedes Gebäude mit `waermepumpe_vorhanden = true` hat einen Wärmespeicher. Ergebnis ist das binäre Attribut `waermespeicher_vorhanden`.

**Dimensionierung**

Offen. Die Größe des Wärmespeichers steht nicht im KfW-Energiewendebarometer; eine Quelle für die Dimensionierung (D2) muss noch beschafft werden.

*Umsetzung (Platzhalter, konfigurierbar):* $V = a \cdot P_{\text{WP}} + b \cdot P_b$. Dabei ist $a = 25$ l/kW Heizungspuffer, $b = 50$ l je Person Trinkwarmwasser und $P_b$ die Personenzahl des Gebäudes (`sizing.thermal_storage`).

---

## 7 – E-Autos verteilen

**Ziel:** Für jeden Haushalt soll bestimmt werden, ob er ein E-Auto besitzt (`eauto_vorhanden`).

**Datenquellen**

- **D1 – KfW-Energiewendebarometer 2025, Tabellenband, Tab. 4:** E-Auto nach Haustyp × Eigentum und nach Gemeindetyp (Tabellen T.1 und T.2). Enthalten sind Plug-in-Hybrid, Brennstoffzelle und Vollhybrid; der Wert überschätzt daher die netzrelevanten E-Autos. Der Bericht 2026 nennt „gut 10 %“ rein elektrisch oder Plug-in.
- **D2 – MiD 2023** (nur Codepläne vorhanden): später für Anzahl und Antriebsart je Haushalt, Stellplatz und Lademöglichkeit.

**Verteilung (Zwischenlösung)**

Generische Methodik nach Abschnitt T, Zeile „E-Auto“, ohne Erweiterungen. Die KfW-Einheit ist der Haushalt; gezogen wird daher je Haushalt mit dessen Eigentumsverhältnis (siehe „Einheit der Ziehung“). Es wird höchstens ein E-Auto je Haushalt angenommen; eine Dimensionierung entfällt.

---

## 8 – Balkonkraftwerke verteilen und dimensionieren

**Ziel:** Für jeden Haushalt soll bestimmt werden, ob er ein Balkonkraftwerk betreibt (`balkonkraftwerk_vorhanden`), und dieses dimensioniert werden.

**Datenquellen**

- **D1 – KfW-Energiewendebarometer 2025, Bericht, Grafik 4.1:** Stromversorgung nach Wohnsituation: Eigenheimbesitzer 6 %, Wohnungseigentümer 5 %, Mieter 2 %, alle Haushalte 4 %. Die Kategorien schließen sich aus: Balkonkraftwerk heißt *ohne* Aufdach-PV.
- **D2 – KfW-Energiewendebarometer 2025, Bericht, Grafik 4.2:** nach Siedlungsdichte: Landgemeinden 5 %, Kleinstädte 5 %, Mittelstädte 4 %, Großstädte 3 %.
- **D3 – MaStR `EinheitSolar`** mit `ArtDerSolaranlage` = steckerfertige Erzeugungsanlage, in Betrieb, `Inbetriebnahmedatum` ≤ 31.03.2025. Genutzt: empirische Verteilung von `Bruttoleistung`.

**Verteilung (Zwischenlösung)**

Generische Methodik nach Abschnitt T, Zeile „Balkonkraftwerk“, mit der neuen Erweiterung E3 (Ausschluss Aufdach-PV): gezogen wird je Haushalt, nur in Gebäuden ohne PV, mit $p(\text{BKW} \mid \neg\text{PV}) = p_{\text{BKW}} / (1 - p_{\text{PV}})$. „Mieter“ gilt für EFH/ZFH- und MFH-Mieter gleichermaßen. Der Anteil insgesamt (ca. 6 % laut KfW 2026, inkl. Haushalte mit Aufdach-PV) wird damit nicht abgebildet.

**Dimensionierung (Platzhalter)**

Leistung aus der empirischen MaStR-Verteilung (D3, `derive-mastr`). Ohne MaStR-Datei gilt fest 0,8 kWp (`sizing.balcony_pv_kwp`).
