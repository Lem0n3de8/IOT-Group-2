# Criteria and desired profiles (draft)

Scope: university classrooms, heating season. A score of 1 lies between b and c, 0 below a and above d.

| Criterion   | Unit           | a   | b   | c   | d   | Source                                                                        | From the source                     | Team choice                    | Checked in the original |
| ----------- | -------------- | --- | --- | --- | --- | ----------------------------------------------------------------------------- | ----------------------------------- | ------------------------------ | ----------------------- |
| Temperature | °C             | 19  | 20  | 24  | 25  | EN 16798-1:2019, Annex B.2.4                                                  | a, b, c, d (categories III and II)  | which categories to use        | [ ]                     |
| Humidity    | %              | 20  | 25  | 60  | 70  | EN 16798-1:2019, Annex B.3.3 (values read from draft TR 16798-2, Table B2.10) | a, b, c, d (categories III and II)  | which categories to use        | [ ]                     |
| Sound       | dB             | -   | -   | 35  | 40  | EN 15251:2007 (superseded by EN 16798-1:2019), Annex E, Table E.1             | c (default value), d (top of range) | using the range end as score 0 | [ ]                     |
| Light       | lux            | 300 | 500 | -   | -   | EN 12464-1:2021                                                               | b                                   | a, no upper limit              | [ ]                     |
| Air quality | index (0-1023) | -   | -   | 250 | 450 | Sensor baseline, not measured yet                                             | none                                | placeholder                    | [ ]                     |

## What the Pi uses today

`ml/criteria.json` carries the temperature and humidity rows above. The sound and light rows are the **targets after
calibration**: the node currently sends sound as a relative loudness in % and light as a raw value from 0 to 1023, so
the file holds placeholders in those units until the sensors are calibrated.

## Open points

- Sound and light need calibrated dB and lux values from the sensor node.
- The humidity values are design values for buildings with humidification or dehumidification.
- Summer temperatures are not covered.
- The sound values come from the older EN 15251. Replace them with those in EN 16798-1:2019, Annex B.6.
- We had no access to the full text of EN 16798-1:2019. The temperature values were cross-checked against a secondary source: B. W. Olesen (DTU), "Revision of ISO17772-1 and EN16798-1", AIVC workshop, https://www.aivc.org/system/files/02-02-04%20Bjarne%20Olesen%20AIVC%20workshop%20ISO%2017772.pdf. That source gives them as ranges for dimensioning and energy calculations; we use them as comfort limits. The other values are not cross-checked yet.
- Annex B gives informative defaults; check whether a national annex replaces them.
