# CList – AI-Powered Competitive Programming Intelligence Platform

> A centralized full-stack intelligence platform where competitive programmers connect their **Codeforces**, **LeetCode**, and **CodeChef** profiles (plus CSV imports for **GeeksforGeeks** and other platforms) to unify analytics, diagnose topic weaknesses, forecast rating trajectories, and receive personalized ML-driven problem recommendations.

---

## 🚀 Tech Stack

| Layer | Technology |
|-------|-----------|
| **Frontend** | React 19 + Vite + Custom Dark-Theme Dashboard UI |
| **Backend** | Python + FastAPI + SQLAlchemy 2.0 + Pydantic v2 |
| **Database** | MySQL 8.0 + PyMySQL + Alembic (SQLite in-memory for pytest) |
| **AI / ML** | Pandas + NumPy + Scikit-learn (`KMeans`, `StandardScaler`, `Ridge`) |
| **Auth & Security** | JWT (`python-jose`), `bcrypt` password hashing, strict per-user data isolation |
| **Integrations** | Codeforces Official REST API, LeetCode GraphQL API (with manual fallback), CodeChef Manual/CSV |

---

## 🏗️ System Architecture

```
┌──────────────────────────────────────────────────────────────────────┐
│                     React + Vite Frontend (SPA)                      │
│  Auth · Dashboard · My Profiles + CSV Import · Analytics · Contests  │
│  AI Recommendations · Skill Analysis · Performance Forecast · Settings│
└─────────────────────────────────┬────────────────────────────────────┘
                                  │ REST / JSON + JWT Bearer Token
                                  ▼
┌──────────────────────────────────────────────────────────────────────┐
│                        FastAPI Backend Layer                         │
│  app/routes/ (Thin HTTP Layer: auth, profiles, analytics, contests,  │
│               ai)                                                    │
└─────────────────────────────────┬────────────────────────────────────┘
                                  │
          ┌───────────────────────┼───────────────────────┐
          ▼                       ▼                       ▼
┌───────────────────┐   ┌───────────────────┐   ┌──────────────────────┐
│  Service Layer    │   │ Platform Clients  │   │  AI / ML Engine      │
│  auth_service     │   │ codeforces.py     │   │  recommender.py      │
│  profile_service  │   │ leetcode.py       │   │  skill_analyzer.py   │
│  analytics_service│   │ codechef.py       │   │  performance.py      │
│  contest_service  │   │ (rate-limited +   │   │  (Pandas / NumPy /   │
│  ai_service       │   │  fallback safe)   │   │   Scikit-learn)      │
└─────────┬─────────┘   └───────────────────┘   └──────────┬───────────┘
          │                                                │
          └───────────────────────┬────────────────────────┘
                                  ▼
┌──────────────────────────────────────────────────────────────────────┐
│                    SQLAlchemy ORM → MySQL 8.0                        │
│  users · platforms · coding_profiles · problems · tags · submissions │
│  problem_tags · contests · contest_participations · rating_history   │
└──────────────────────────────────────────────────────────────────────┘
```

### Design Principles
- **Thin Routes, Fat Services**: HTTP routing, request parsing, and response serialization stay in `app/routes/`; business logic lives in `app/services/`.
- **Platform Rating Isolation**: Ratings from Codeforces, LeetCode, and CodeChef use incompatible scales and are **never** summed or merged.
- **No Fabricated Data**: Missing/insufficient histories return explicit `data_sufficient: false` payloads with clear explanations rather than synthetic guesses.
- **User Isolation**: Every protected analytics, profile, and AI query strictly filters by `current_user.id`.

---

## 📁 Project Structure

```text
K:\coding list intelligence\
├── backend/
│   ├── app/
│   │   ├── main.py                  # FastAPI entry point, CORS, router registration
│   │   ├── config.py                # Pydantic Settings loaded from .env
│   │   ├── database.py              # SQLAlchemy engine, SessionLocal, get_db()
│   │   ├── models/                  # ORM models (User, Platform, CodingProfile, Problem, Tag, Submission, Contest, RatingHistory, SyncLog)
│   │   ├── schemas/                 # Pydantic request/response schemas (user, profile, analytics, ai)
│   │   ├── routes/                  # FastAPI routers (auth, profiles, analytics, contests, ai)
│   │   ├── services/                # Business logic (auth, profile + CSV import, analytics, contests, ai)
│   │   ├── integrations/            # Platform API clients (Codeforces, LeetCode GraphQL, CodeChef)
│   │   ├── ml/                      # ML modules (recommender, skill_analyzer, performance)
│   │   └── utils/                   # JWT, bcrypt security helpers, FastAPI dependencies
│   ├── alembic/                     # Database migrations
│   ├── tests/                       # Pytest test suite (SQLite in-memory + mocked HTTP)
│   ├── pytest.ini
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   ├── src/
│   │   ├── App.jsx                  # Complete dashboard, profiles, CSV import, analytics, AI & settings UI
│   │   ├── App.css                  # Responsive dark-theme styling
│   │   ├── main.jsx                 # React entrypoint
│   │   └── index.css                # Base styles
│   ├── index.html
│   ├── package.json
│   ├── vite.config.js
│   └── .env.example
├── database/
│   └── schema.sql                   # Reference MySQL DDL & seed data
└── README.md
```

---

## ⚙️ Development Phases

| Phase | Description | Status |
|-------|-------------|--------|
| Phase 1 | Project setup and folder structure | ✅ Done |
| Phase 2 | MySQL database and SQLAlchemy integration | ✅ Done |
| Phase 3 | FastAPI backend and authentication | ✅ Done |
| Phase 4 | Coding platform integrations + bulk CSV import | ✅ Done |
| Phase 5 | Dashboard and analytics APIs | ✅ Done |
| Phase 6 | AI skill & weakness detection engine | ✅ Done |
| Phase 7 | Personalized problem recommendation engine | ✅ Done |
| Phase 8 | Performance prediction model | ✅ Done |
| Phase 9 | React + Vite frontend integration | ✅ Done |

---

## 🤖 AI / ML Engine Architecture

### 1. Content-Based Filtering Recommender (`app/ml/recommender.py`)
- **Endpoint**: `POST /api/ai/recommendations`
- **Algorithm**: User-centric Content-Based Filtering (no cross-user data sharing).
- **Pipeline**:
  1. Computes per-topic acceptance rate from the user's submissions (`< 40%` weak, `40–70%` needs improvement).
  2. Excludes problems already solved (`VerdictType.ACCEPTED`) unless falling back to revision mode.
  3. Filters by `Problem.platform_id` cleanly across Codeforces, LeetCode, CodeChef, and GeeksforGeeks.
  4. Scores candidate problems on weak-tag overlap (`+0.5`), medium-tag overlap (`+0.3`), difficulty growth fit (`+0.2` medium / `+0.15` hard / `+0.1` easy), and multi-weak-tag bonus (`+0.1`), returning human-readable `reason` explanations.

### 2. Adaptive Skill Analyzer (`app/ml/skill_analyzer.py`)
- **Endpoint**: `GET /api/ai/skill-analysis`
- **Algorithm**:
  - **Statistical mode** (`< 200` tagged submissions): Computes topic acceptance rate, 30-day vs. all-time delta (`±10%` threshold for `improving` / `declining`), and 90-day consistency score.
  - **ML Clustering mode** (`≥ 200` tagged submissions): Builds a feature matrix `[overall_success_rate, log1p(total_submissions)]`, normalizes via `StandardScaler`, and runs `KMeans(n_clusters=3, random_state=42)` to group topics into `strong`, `needs_improvement`, and `weak` tiers.
- **Transparency**: Returns `method_used`, `confidence` (`0.0–1.0`), actionable `suggestions`, and explicit `limitations`.

### 3. Per-Platform Rating Forecaster (`app/ml/performance.py`)
- **Endpoint**: `GET /api/ai/performance`
- **Algorithm**:
  - `< 3` rating points → returns `insufficient_data`.
  - `3–7` rating points → `MovingAverage` statistical baseline.
  - `≥ 8` rating points → `Ridge(alpha=1.0)` regression with `StandardScaler`.
- **Leakage Prevention**: Uses strict **chronological train/test splitting** (`75%` oldest train / `25%` most recent test — never shuffled) and evaluates with **MAE** and **$R^2$**.
- **Output**: Predicts next contest, 30-day, and 90-day estimates per platform independently alongside historical points and disclaimers.

---

## 🛠️ Local Setup Instructions

### Prerequisites
- Python **3.11+**
- MySQL **8.0+**
- Node.js **20+** & npm

### 1. Database Setup
Create the MySQL database and seed the default platforms & topic tags:
```bash
mysql -u root -p < database/schema.sql
```

### 2. Backend Setup
```bash
cd backend

# Create and activate virtual environment
python -m venv venv
venv\Scripts\activate      # Windows
# source venv/bin/activate # Linux/Mac

# Install dependencies
pip install -r requirements.txt

# Configure environment variables
cp .env.example .env
# Update DB_PASSWORD and SECRET_KEY (min 32 chars) in backend/.env

# Run database migrations (if needed) and start API server
uvicorn app.main:app --reload --port 8000
```
- Swagger UI: `http://127.0.0.1:8000/docs`
- ReDoc: `http://127.0.0.1:8000/redoc`

### 3. Frontend Setup
```bash
cd frontend

# Install dependencies
npm install

# Configure environment variables
cp .env.example .env
# Default VITE_API_URL=http://127.0.0.1:8000

# Start Vite dev server
npm run dev
```
- Frontend URL: `http://localhost:5173`

### 4. Running Automated Tests
Tests run against an isolated **in-memory SQLite** database with mocked HTTP calls (no live MySQL or external network required):
```bash
cd backend
pytest tests/ -v
```

---

## 📥 Bulk CSV Submission Import Format

Use `POST /api/profiles/import-csv` (or the **Bulk Import Submissions (CSV)** card in **My Profiles**) to upload submission histories from LeetCode, CodeChef, Codeforces, or GeeksforGeeks:

```csv
platform,title,tags,difficulty,verdict,date
leetcode,Two Sum,Arrays;Hash Table,Easy,AC,2026-01-15
leetcode,Longest Increasing Subsequence,Dynamic Programming;Binary Search,Medium,WA,2026-01-16
codechef,Chef and Strings,Strings;Greedy,Easy,AC,2026-01-18
geeksforgeeks,Detect Cycle in a Directed Graph,Graphs;DFS,Medium,AC,2026-01-20
```

Download the sample template directly via `GET /api/profiles/import-csv/template` or the **Sample CSV** button in the UI.

---

## 📡 Complete API Reference

### Authentication (`/api/auth`)
| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| `POST` | `/api/auth/register` | Public | Register a new user (bcrypt hashed password) |
| `POST` | `/api/auth/login` | Public | Authenticate and receive JWT Bearer token |
| `GET` | `/api/auth/me` | Protected | Fetch current user profile |
| `PUT` / `PATCH` | `/api/auth/me` | Protected | Update display name, username, bio, or avatar |
| `POST` | `/api/auth/change-password` | Protected | Verify current password and set new strong password |

### Platform Profiles & Sync (`/api/profiles`)
| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| `POST` | `/api/profiles/connect` | Protected | Link Codeforces, LeetCode, or CodeChef profile |
| `GET` | `/api/profiles` | Protected | List user's connected profiles |
| `GET` | `/api/profiles/{profile_id}` | Protected | Retrieve a single profile |
| `DELETE` | `/api/profiles/{profile_id}` | Protected | Disconnect profile and its synced records |
| `POST` | `/api/profiles/{profile_id}/sync` | Protected | Refresh stats, rating history & submissions (CF / LC) |
| `POST` | `/api/profiles/csv-import` | Protected | Import CodeChef profile summary from CSV |
| `POST` | `/api/profiles/import-csv` | Protected | Bulk import submissions (`file` upload or `csv_text`) |
| `GET` | `/api/profiles/import-csv/template` | Public | Download sample submission CSV template |

### Analytics & Contests (`/api/analytics`, `/api/contests`)
| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| `GET` | `/api/analytics/overview` | Protected | Aggregated platform stats and verification status |
| `GET` | `/api/analytics/ratings` | Protected | Separate per-platform contest rating progression |
| `GET` | `/api/analytics/activity?days=365` | Protected | Daily heatmap, monthly bars, and practice streaks |
| `GET` | `/api/analytics/weaknesses` | Protected | Topic-wise accuracy & strength breakdown |
| `GET` | `/api/contests/upcoming` | Public | Upcoming Codeforces contests (30-minute cache) |

### AI / ML Intelligence (`/api/ai`)
| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| `POST` | `/api/ai/recommendations` | Protected | Personalized weak-topic & difficulty recommendations |
| `GET` | `/api/ai/skill-analysis` | Protected | Topic trend & K-Means / statistical skill report |
| `GET` | `/api/ai/performance` | Protected | Independent per-platform rating forecasts (MAE/R²) |

---

## 🔐 Security & Data Quality Highlights

- **Bcrypt + JWT**: Passwords hashed with bcrypt; protected routes require `Authorization: Bearer <token>`.
- **Timing-Safe Login**: Constant-time dummy bcrypt check on unknown emails.
- **SQL Injection Safe**: Parameterized SQLAlchemy ORM queries across all routes and services.
- **Graceful Platform Fallbacks**: LeetCode GraphQL rate limits (`403`/`429`) or missing fields degrade cleanly without crashing sync or failing profile creation.

---

## 👤 Author

Built as a final-year / portfolio project showcasing Full-Stack Engineering and Applied AI/ML system design.
