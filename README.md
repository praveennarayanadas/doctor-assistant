# Doctor Assistant Chatbot

Local clinic assistant. Patients sign in, chat with the assistant, and book from real slots. The model can call only six tools. The patient id always comes from the login token.

## Run locally

Run these commands from the project directory:

```powershell
cd "C:\AI Projects\doctor-assistant"
```

Rancher Desktop or Docker Desktop must be running before starting the containers.

### 1. Start PostgreSQL and Redis

```powershell
docker compose up postgres redis -d
```

PostgreSQL is exposed on `localhost:5432` and Redis on `localhost:6379`.

Local PostgreSQL connection details:

| Setting | Value |
|---|---|
| Database | `doctor_assistant` |
| User | `app` |
| Password | `postgres_dev_password` |
| Host | `localhost` |
| Port | `5432` |

Check the containers:

```powershell
docker compose ps
```

### 2. Install the Python dependencies

Python 3.11 or newer is required:

```powershell
python -m pip install -e ".[dev]"
```

### 3. Configure `.env`

The repository includes a local `.env`. When running Uvicorn on the host, keep these values:

```text
DATABASE_URL=postgresql+asyncpg://app:postgres_dev_password@localhost:5432/doctor_assistant
REDIS_URL=redis://localhost:6379/0
```

Set `OPENAI_API_KEY` to a real key before using free-form AI chat:

```text
OPENAI_API_KEY=your-openai-api-key
```

Login, doctor search, slot lookup, and direct booking do not require an OpenAI key.

### 4. Create the PostgreSQL tables

Run the Alembic migration:

```powershell
python -m alembic upgrade head
```

This creates:

- `patients`
- `clinic_locations`
- `doctors`
- `doctor_location_modes`
- `doctor_slots`
- `appointments`
- `conversations`
- `messages`
- `appointment_audit`
- `outbox_events`

To check the migration version:

```powershell
docker exec doctor-assistant-db psql -U app -d doctor_assistant -c "SELECT version_num FROM alembic_version;"
```

### 5. Insert demo data

```powershell
python -m app.seed
```

The seed command inserts data only once. It creates:

- Clinic: `City Care Hospital`
- `Dr. Meera Iyer` — Cardiology
- `Dr. Arjun Rao` — Orthopedics
- `Dr. Leela Nair` — General Medicine
- Five weekdays of available slots at 10:00, 11:00, and 15:00
- Demo patient: `patient@example.com`

Demo login:

```text
Email:    patient@example.com
Password: patient-dev
```

If the patient already exists, the seed command prints `Seed already present` and does not add duplicate data.

### 6. Start the API and web application

```powershell
python -m uvicorn app.main:app --reload --port 8000
```

Open the patient web application:

- http://127.0.0.1:8000

Open the API documentation:

- http://127.0.0.1:8000/docs

### 7. Add database records manually

Open a PostgreSQL shell inside the container:

```powershell
docker exec -it doctor-assistant-db psql -U app -d doctor_assistant
```

Inspect existing data:

```sql
SELECT patient_id, full_name, email FROM patients;
SELECT location_id, name FROM clinic_locations;
SELECT doctor_id, display_name, specialty FROM doctors;
SELECT slot_id, doctor_id, start_at, status
FROM doctor_slots
ORDER BY start_at
LIMIT 20;
```

Add a doctor:

```sql
INSERT INTO doctors (display_name, department, specialty, active)
VALUES ('Dr. Anika Shah', 'Dermatology', 'Dermatology', true)
RETURNING doctor_id;
```

Use the returned `doctor_id` and the existing clinic `location_id` to connect the doctor to a clinic:

```sql
INSERT INTO doctor_location_modes (doctor_id, location_id, mode)
VALUES (4, 1, 'in_person');
```

Replace `4` and `1` with the actual IDs from your database.

Add available appointment slots:

```sql
INSERT INTO doctor_slots
  (doctor_id, location_id, mode, start_at, end_at, status)
VALUES
  (4, 1, 'in_person',
   '2026-12-10 10:00:00+05:30',
   '2026-12-10 10:30:00+05:30',
   'available'),
  (4, 1, 'in_person',
   '2026-12-10 11:00:00+05:30',
   '2026-12-10 11:30:00+05:30',
   'available');
```

Valid slot statuses are `available`, `booked`, and `blocked`. Valid consultation modes are `in_person` and `video`. A doctor cannot have two slots with the same start time.

Create appointments through the API or web application instead of inserting directly into `appointments`. The application performs slot locking, confirmation checks, ownership checks, idempotency handling, and audit logging.

Exit `psql` with:

```sql
\q
```

### 8. Stop the local services

Stop the containers without deleting database data:

```powershell
docker compose stop postgres redis
```

Stop and remove the containers and network:

```powershell
docker compose down
```

Remove the PostgreSQL and Redis data volumes as well:

```powershell
docker compose down -v
```

The last command permanently deletes local database data.

Production deployment on Azure is documented in [docs/azure-production.md](docs/azure-production.md).

## Tools

The assistant can call only:

- `search_doctors` (`specialty`, `location`, `consultation_mode`)
- `check_availability` (`doctor_id`, `date_from`, `date_to`)
- `book_appointment` (`doctor_id`, `slot_id`, `confirmation`)
- `cancel_appointment` (`appointment_id`, `confirmation`)
- `reschedule_appointment` (`appointment_id`, `new_slot_id`, `confirmation`)
- `recommend_specialty` (`symptom_description`, `relevant_context`)

`patient_id` is taken from the JWT. A booking is stored only after confirmation and only after the database commit.
