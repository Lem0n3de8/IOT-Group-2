# Decision model: criteria, profiles and regulations

**Owner:** Daniel | **Code:** [`ml/`](../../../ml/) | **Issues:** [ml](https://github.com/Lem0n3de8/IOT-Group-2/issues?q=is%3Aissue+label%3Aml)

## Scope

Finds the criteria and desired profiles in European and national regulations and standards (brief task T3), and defines the decision tree or model that supports the ranking.

## Interfaces and contracts

- Provides the criteria and default desired profiles (trapezoid a, b, c, d per criterion, with source) that the Pi loads.
- Boundary with the Pi scoring logic is decision [#5](https://github.com/Lem0n3de8/IOT-Group-2/issues/5).

Contract: a machine-readable profile file plus `criteria.md` in this folder, with every threshold, its standard and clause.

## Decisions

Criteria and sources: [#4](https://github.com/Lem0n3de8/IOT-Group-2/issues/4). Aggregation method and ML boundary: [#5](https://github.com/Lem0n3de8/IOT-Group-2/issues/5). How future time slots are scored: [#64](https://github.com/Lem0n3de8/IOT-Group-2/issues/64).

## Contribution to the report

The criteria table with regulatory sources, the decision tree or model description, and pseudocode of the compliance mapping.
