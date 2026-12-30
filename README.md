# IoT Group 2 - Room selection decision support system

Course: Introduction to IoT (BPINFOR-124), uni.lu, 2026-2027.

A decision support system that ranks the rooms of a building for students and teachers, from live sensor data
(temperature, humidity, sound, light, air-quality index, pressure), room facilities, the university calendar and the user's own preferences.
Users see why a room is recommended; booking it directly is the next step.

Members: Charis Dimopoulou, Christopher William Stazicker, Misael Ramos, Daniel Batista Nascimento, Erikas Kadiša, Grégoire Bosio

## Important dates

| Date | Event |
|---|---|
| 2027-01-19 | IoT final exam |
| 2027-01-25 | Report and source code due (email to the lecturer) |
| 2027-02-01 | Product pitch (12 min + 8 min Q&A) |

Details: [docs/deliverables.md](docs/deliverables.md).

## Try it without any hardware

```bash
cd pi && python3 -m venv .venv && . .venv/bin/activate && pip install -e ".[dev]"
PI_SIMULATOR=1 uvicorn app.main:create_app --factory      # then open http://localhost:8000/docs
```

## Repository layout

```
pi/                Raspberry Pi: database, scoring logic, REST API       (Erikas)
sensors/           Arduino firmware, message schema, serial bridge         (Misael)
webservices/       Calendar and room-facility services                    (Christopher)
ml/                Criteria research, decision tree / ML                  (Daniel)
frontend/user/     UI1, end-user app                                      (Charis)
frontend/admin/    UI2, admin dashboard and security                      (Grégoire)
docs/              Permanent documentation (index: docs/README.md)
deliverables/      Report and pitch material
.github/           Issue and pull request templates
.docs/             Local scratch space, gitignored, never committed
```

Each component folder has a `README.md` with its owner, purpose and interfaces.

## Documents

- [IoT project description](docs/resources/IoT_project_description.pdf) and [annotated version](docs/resources/IoT_project_annotated.pdf)
- [Documentation index](docs/README.md)
- [Team workflow](docs/workflow.md)

## Project board

[GitHub Project](https://github.com/users/Lem0n3de8/projects/12). Workflow: [docs/workflow.md](docs/workflow.md).

## Responsibilities

| Member | GitHub | Component |
|---|---|---|
| Christopher | [@CWStazicker](https://github.com/CWStazicker) | Web services |
| Charis | [@charoulaa](https://github.com/charoulaa) | Frontend (users) and documentation |
| Erikas | [@erikonis](https://github.com/erikonis) | Core logic (Raspberry Pi) |
| Daniel | [@Daniel17bn](https://github.com/Daniel17bn) | Machine learning model (decision tree) |
| Misael | [@sirbluefox](https://github.com/sirbluefox) | Sensors |
| Grégoire | [@Lem0n3de8](https://github.com/Lem0n3de8) | Security and admin panel frontend |

Issues are assigned by this table.

<img src="docs/resources/architecture-overview.png" width="1100">
