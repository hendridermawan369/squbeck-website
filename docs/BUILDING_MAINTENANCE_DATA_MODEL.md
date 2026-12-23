# Building maintenance case model: cassette AC

This model supports an engineer who reviews one building floor, decides what needs an on-site check, records the technician's finding, then verifies the condition after work. The running prototype covers one example day for twelve cassette AC units on Floor 7. It does not collect live building data. No client results or failed components are asserted.

## One case, linked records

| Record | Keys and fields | Relationship | Prototype today |
| --- | --- | --- | --- |
| Building / floor / zone | `building_id`, timezone, operating schedule; `floor_id`, `zone_id` | Floor and zone belong to a building | One fixed example building, floor and agreed hours |
| Asset | `asset_id`, zone, type (cassette AC), model, cooling capacity kW, controller address, service history, sensor availability | One asset has many readings and cases | Twelve fixed unit IDs, zones, cooling capacities and temperature-sensor flags; a persistent register is **Concept** |
| Point and reading | `point_id`, asset, point kind, unit, timestamp, source, value, quality | Many 5-minute readings per point | `kw`, `running`, `return_c`, `supply_c` on 30 Sep 2026; missing values are null. Production needs actual point mapping, timezone and provenance |
| Condition event | `event_id`, asset, rule ID/version, observation window, measured value, reference, coverage, first/last seen, review state | One event links the evidence to a maintenance case | R1–R5 rules with reading, rule text and possible causes; no confirmed fault |
| Maintenance case | `case_id`, asset, linked events, review order and rationale, owner, next check, state | One case can contain multiple events and inspections | Five example review cards derived from existing unit alerts/gaps. Review order is illustrative, not a safety or savings score. Assignment and persistence are **Concept** |
| Inspection | `inspection_id`, case/event, technician, time, checked, found, action, outcome, evidence | Inspection closes or updates a case only after a person checks it | Server validates the form; the browser tab keeps its record. No server history or photos |
| Verification | `verification_id`, case, post-action window, comparable baseline, observed change, decision | Follows a documented intervention | **Concept**; one example day cannot prove a repair worked |
| Tariff | `tariff_id`, IDR/kWh, effective period, source | Converts only recorded kWh into an indicative cost | Visitor edits an example tariff. It is not a utility bill or a measured saving |

## Example maintenance case

- **Location:** example office building, Floor 7, open office south; asset AC-708, cassette AC, 7.1 kW *cooling capacity*.
- **Source:** generated five-minute values in `backend/api/acmon.py`; power and return/supply air readings are examples. The 7.1 kW rating is cooling capacity, not metered electrical input.
- **Signals:** R2 compares average running power with at least two complete same-capacity peers; R4 compares return and supply air while running. Their exact observed numbers and rule descriptions come from `/api/v1/demos/ac/floor`, not from a separate marketing dataset.
- **Engineer question:** why do high power and small air-temperature difference occur together on this unit? Review airflow, filter/coil condition and sensor placement; qualified personnel can take further measurements if needed. Several causes remain possible.
- **Decision:** inspect on site. No compressor, refrigerant leak or other part is labelled failed from these readings.
- **Finding:** none in the supplied example. A visitor may enter one; it stays in the current browser tab. Later verification needs subsequent readings from a real installation.

Other examples keep distinct decisions: AC-703 needs schedule confirmation; AC-711 needs a control/short-cycling check; AC-705 has four missing hours and needs data restored before a complete energy comparison; AC-712 lacks the air sensors for R4. AC-705's displayed floor kWh and cost exclude missing intervals.

## Rule and quality safeguards

1. Store timestamps with an explicit building timezone in production; preserve source point, sampling interval, validity and missing periods. The prototype has a fixed local example clock only.
2. Do not run the peer power or air-temperature check when the required observations are missing. A missing sensor is a data availability issue, not a healthy or faulty diagnosis.
3. Compare like units under a defined operating window. The present 1.3× peer and 6 °C thresholds demonstrate an interface and must be engineered and commissioned for each site before use.
4. Present a review order with its reason. Do not convert an alert count into failure probability, repair cost, energy saving or a safety grade without calibrated evidence.
5. Keep the engineer's assessment, technician finding and after-action verification separate. Only a documented inspection can confirm a component finding.
6. Integration with a maintenance register may create or update a maintenance task. Field Service & Billing and invoicing remain separate workflows.

The US Department of Energy describes building energy management as combining equipment time series, fault review and operations/maintenance follow-through; its guidance also distinguishes alerts from operator investigation and emphasizes data quality and prioritization: https://www.energy.gov/cmei/femp/energy-management-information-system-capabilities
