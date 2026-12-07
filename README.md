# PathRunner LMS

PathRunner LMS is a Flet-based learning app prototype for exploring role-based
access control (RBAC) through interactive security quizzes. Users can create
local accounts, play published courses, and access course and audit features
according to their selected role.

## Features

- Student, Teacher, Admin, and Auditor roles with different app permissions
- Interactive quiz courses with scores
- Course creation and question editing for permitted roles
- Draft approval and audit-trail views for permitted roles
- Local JSON persistence

## Requirements

- Python 3.12
- Packages listed in [`requirements.txt`](./requirements.txt)

## Run locally

From the project directory, create and activate a virtual environment, then
install the dependencies and start the app:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python main.py
```