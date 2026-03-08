## Prerequisites
- Python 3.10 or higher
- Node.js v18 or higher


## Running the Full Stack

### 1. Start Redis
```bash
brew install redis
brew services start redis
```
Stop Redis:
```bash
brew services stop redis
```
**Database**: This project uses a hosted Supabase PostgreSQL instance — no local Postgres setup needed.

### 2. Start the Backend

```bash
cd backend
pip install -r requirements.txt
npm install
```
Create a `.env` file inside `backend/`:

```env
DATABASE_URL="postgresql://postgres:LyPHYe0pnMg6pM7k@db.rzdnxgsqhczxlmsripuq.supabase.co:5432/postgres"
REDIS_HOST=localhost
REDIS_PORT=6379
OCR_PROVIDER=tesseract_js
```

Run migrations and start the server:
```bash
python manage.py migrate
daphne -p 8000 config.asgi:application
```

The backend will be available at:
- REST API: http://localhost:8000/api/
- GraphQL endpoint: http://localhost:8000/graphql/

### 4. Start the Receipt Worker

In a **separate terminal**, start the background worker that processes uploaded receipt images:

```bash
cd backend
python manage.py run_receipt_worker
```

### 4. Start the Frontend

```bash
cd frontend
npm install
npm run dev
```

The frontend will be available at http://localhost:3000

[![Review Assignment Due Date](https://classroom.github.com/assets/deadline-readme-button-22041afd0340ce965d47ae6ef1cefeee28c7c493a6346c4f15d667ab976d596c.svg)](https://classroom.github.com/a/NA35YsxO)
[![Open in Visual Studio Code](https://classroom.github.com/assets/open-in-vscode-2e0aaae1b6195c2367325f4f02e2d04e9abb55f0b24a779b69b11b9e10269abc.svg)](https://classroom.github.com/online_ide?assignment_repo_id=22625973&assignment_repo_type=AssignmentRepo)
