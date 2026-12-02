# Project Brief — Room Selection Decision Support System

Course: Introduction to IoT (BPINFOR-124), Master ISC, uni.lu — lecturer Sylvain Kubler, 2024-2025.

Sources: [IoT_project_description.pdf](resources/IoT_project_description.pdf) (original brief) and
[IoT_project_annotated.pdf](resources/IoT_project_annotated.pdf) (same brief with lecturer/team annotations).
This file merges both into one readable document. Annotation content is marked as **Annotation**.

## 1. Goal

A client wants a decision support system that helps students and teachers pick the most appropriate
room in a public building. Rooms are ranked using:

- **Room characteristics**: how healthy the room is (temperature, CO2 level, air quality, humidity, sound) and room facilities.
- **End-user preferences**: e.g. *"I like rooms not too warm (~19 °C). I'm flexible for the next 2 days, any 1 h timeslot is ok. I need a video projector and at least 10 chairs."*

## 2. Key dates

| Date | Event |
|---|---|
| 19 January 2027 | IoT exam |
| 25 January 2027 | Report and source code due (lecturer's email; the annotation said "mid-January") |
| 1 February 2027 | Project presentations (product pitch) |

See [deliverables.md](deliverables.md) for what each deliverable must contain.

**Annotation:** borrowed IoT equipment must be returned tidily, otherwise points are lost.

## 3. System architecture

![Architecture overview, figure 1 of the brief with the zone numbers](resources/architecture-overview.png)

The figure is split into six zones. Communication links are named Comm. A–E.

| Zone | Content | Annotation (task / owner) |
|---|---|---|
| 1 | External data: shared university agenda (calendar) and room facilities, both served by web services | **Web services** — Christopher. Feeds the Raspberry Pi via Comm. D (agenda) and Comm. C (facilities) |
| 2 | End-user specifies needs and preferences in the Decision Support System / App | **Frontend for users** — Charis |
| 3 | Raspberry Pi: database + decision logic + REST API | **DB + backbone + REST API** — Erikas (core logic) |
| 4 | Output: ranking of rooms (1st, 2nd, 3rd, …) | **Decision trees, ML/AI?, research** — Daniel |
| 5 | Sensors (temperature, CO2, sound, humidity) read by an Arduino | **Sensors**: subscribe service etc. — Misael. Comm. A = sensors → Arduino, Comm. B = Arduino → Raspberry Pi |
| 6 | Administrator access to monitor the system | **Frontend, login, encryption?** — Grégoire |

Other annotations on the figure:

- Next to the Logic block: **"extra"**.
- Large circled note: **"Also expose REST API, documentation, how to access (JSON)"**.
- Small "I" marks (near Zone 1, Zone 5): unclear — probably "phase / iteration I" for inputs (sensors + web services). To confirm.
- Small numbers next to zones (2, 2, 3, 2 / 2?) are probably suggested team size per zone. To confirm.

### Communication links

| Link | From → To | Notes |
|---|---|---|
| Comm. A | Sensors → Arduino | protocol to be chosen and justified |
| Comm. B | Arduino → Raspberry Pi | protocol to be chosen and justified |
| Comm. C | Room facilities web service ↔ Raspberry Pi | protocol to be chosen and justified |
| Comm. D | University agenda web service ↔ Raspberry Pi | protocol to be chosen and justified |
| Comm. E | Raspberry Pi ↔ Decision Support System / App | **REST API** (fixed by the brief) |

## 4. Tasks

### T1 — Communication protocols
Recommend and justify protocols for Comm. A, B, C, D. (Comm. E is a REST API.)

### T2 — Database
Specify and implement a database for sensor data and room-facility data. Justify the choice.

### T3 — Decision criteria
Define the criteria of the decision tree. They must be motivated and, as far as possible, backed by
European or national regulations/standards.
Annotation: highlighted on the PDF together with T4 (yellow) — core of the grading.

### T4 — Scoring and ranking algorithm
Combine the criteria and the end-user preferences into a final score per room, then rank rooms
(best to worst).

Pipeline (brief, Figure 2):

```
raw sensor data (e.g. 21 °C)
   -> map to desired profile (regulation-based OR end-user-specified)
   -> compliance value
   -> MADM / MCDM algorithm
   -> ranking (Room A, Room C, ...)
```

- The default profile comes from regulations (e.g. EU). Figure 2 shows a trapezoid for temperature, ~18–19 to 21–23 °C.
- The end-user can adapt the profile (Figure 2 example: ramp from 20 to 23 °C).
- Hint from the brief: this is a multi-criteria decision making problem. Look at AHP (Analytic Hierarchy Process), TOPSIS, MUAT or similar.

### T5 — REST APIs (Comm. E)
Document all APIs with Swagger (OpenAPI). Two API sets:

| API | Purpose |
|---|---|
| REST API 1 | Input data: (i) temperature, CO2, sound, humidity over a time period; (ii) facilities of a given room; (iii) calendar events over a time period |
| REST API 2 | Results of the decision support system. End-user inputs (preferences, requirements) are passed as API parameters |

APIs are public first. **Bonus (optional):** secure them with JSON Web Tokens (JWT).
Annotation: expose REST API + documentation + how to access it, JSON responses.

### T6 — User interfaces

| UI | Audience | Requirements |
|---|---|---|
| UI1 | End-users | Show scores and ranking. Let users set preferences between criteria with the **Saaty scale** (e.g. temperature 5x more important than luminance) and adjust the desired profile (Figure 2). Second tab: Swagger documentation for developers |
| UI2 | Administrator | Monitor system health. Plots of sensor data over time (temperature, CO2, sound, humidity), periods when sensors were disconnected, room facilities of a room, calendar events over a period. Grafana-like dashboard is suggested. Annotation: login and encryption to be considered |

## 5. Deliverable: report

Each group writes a report that:

- explains and justifies each architectural design choice;
- includes screenshots showing each requirement works (a "plus");
- describes internal organisation: who did what, milestones, Gantt chart (real vs. initial plan).

## 6. Team and responsibilities

From the handwritten "Roles" annotation (matches the README):

| Member | Role |
|---|---|
| Christopher William Stazicker | Web services |
| Charis Dimopoulou | Frontend (users) + docs |
| Erikas Kadiša | Core logic (Raspberry Pi) |
| Daniel Batista Nascimento | ML / decision tree |
| Misael Ramos | Sensors |
| Grégoire Bosio | Security + admin frontend |

## 7. Notes on the source documents

- Figure captions in the PDF read "Design of EV parking station service based on HTTP communications". This is a leftover from another project, so ignore it.
- Highlight colours in the annotated PDF: pink = T1, T2, T5 (protocols, DB, REST API) and the matching Comm. labels; yellow = T3 and T4 (criteria, algorithm); blue = sensor-related words (temperature, CO2, air quality, room facilities); teal/green = users (student, teacher, UI1).
