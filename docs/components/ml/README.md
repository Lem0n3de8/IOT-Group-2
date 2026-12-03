# Decision model: criteria, profiles and regulations

**Owner:** Daniel | **Code:** [`ml/`](../../../ml/) | **Issues:** [ml](https://github.com/Lem0n3de8/IOT-Group-2/issues?q=is%3Aissue+label%3Aml)

## Scope

Finds the criteria and desired profiles in European and national regulations and standards (brief task T3), and defines the decision tree or model that supports the ranking.

## Interfaces and contracts

- Provides the criteria and default desired profiles (trapezoid a, b, c, d per criterion, with source) that the Pi loads.
- Boundary with the Pi scoring logic is decision [#5](https://github.com/Lem0n3de8/IOT-Group-2/issues/5).

Contract: the criteria file [`ml/criteria.json`](../../../ml/criteria.json), described by
[`ml/criteria.schema.json`](../../../ml/criteria.schema.json), plus `criteria.md` in this folder with every threshold, its
standard and clause. How it works:

- One entry per measured quantity: `name`, `unit` (must equal the quantity's unit), `profile` (trapezoid a, b, c, d),
  `source` (the standard and clause, required) and `basis`.
- `basis` is `regulation` (from a standard), `relative` (derived from the sensor's own baseline, used for the air-quality
  index, not regulation-based) or `placeholder` (not sourced yet). **The values now in the file are placeholders** and
  must be replaced with sourced ones (issue [#4](https://github.com/Lem0n3de8/IOT-Group-2/issues/4)).
- A missing or null value leaves that side of the trapezoid open. Values must satisfy a <= b <= c <= d.
- Deliver a change through a pull request. The Pi validates the file, refuses an invalid one (and keeps using the
  previous), and reloads on its own when the file changes. A broken file also fails the Pi's tests, so a mistake is
  caught in the pull request.
- Units today: °C, % (humidity), `% (relative loudness)` for sound, `raw (0-1023)` for light, hPa, and `index (0-1023)` for
  air quality. Sound and light become dB and lux only if the node is calibrated; CO2 in ppm exists only if a real CO2
  sensor is added. Until then the criteria for sound, light and air quality cannot be regulation-based.

## Decisions

Criteria and sources: [#4](https://github.com/Lem0n3de8/IOT-Group-2/issues/4). Aggregation method and ML boundary: [#5](https://github.com/Lem0n3de8/IOT-Group-2/issues/5). How future time slots are scored: [#64](https://github.com/Lem0n3de8/IOT-Group-2/issues/64).

## Contribution to the report

The criteria table with regulatory sources, the decision tree or model description, and pseudocode of the compliance mapping.
