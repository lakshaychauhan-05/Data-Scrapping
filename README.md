# Excel Cleaning Agent

Natural-language driven data cleaning for CSV/Excel files. A React frontend collects your instructions, a FastAPI backend orchestrates a LangGraph pipeline, and an OpenAI model acts as the decision-making agent that plans and executes the cleaning workflow.

---

## Overview

- Upload CSV or Excel files (they are normalised to CSV on the backend).
- Describe the cleaning task in plain English (filters, column ordering, renames, keeps/removes).
- Review the interpreted agent plan, warnings, and generated summary.
- Download the cleaned Excel file and inspect processing logs.

---

## Features

- **AI Agent Planner** – OpenAI `gpt-4o-mini` converts text instructions into structured actions.
- **Deterministic Tooling** – Pandas-based filter, rename, reorder, and save steps wrapped as LangGraph tools.
- **Interactive UI** – React SPA with drag-and-drop uploads, live status, and downloadable results.
- **Detailed Feedback** – Surfaced rows removed/remaining, agent plan, warnings, and LLM summary.
- **Windows-friendly Startup** – Single `start_project.bat` script to install dependencies and launch both servers.

---

## Requirements

- **Python** ≥ 3.9 (3.12 used in development).
- **Node.js** ≥ 16 with npm.
- **OpenAI API key** with access to `gpt-4o-mini`.
- Recommended: virtual environment for Python dependencies.

---

## Project Structure

```
excel-cleaning-agent/
├── backend/
│   ├── app.py                # FastAPI API server
│   └── requirements.txt      # Backend Python dependencies
├── frontend/
│   ├── public/               # React static assets
│   ├── src/
│   │   ├── App.jsx           # Main React component
│   │   ├── App.css           # Styling
│   │   └── index.js          # React entry point
│   └── package.json          # Frontend dependencies & scripts
├── clean_dem_pn.py           # LangGraph pipeline + agent implementation
├── config.json               # Example batch configuration
├── requirements.txt          # Root helper dependency list
├── INSTALL_DEPENDENCIES.bat  # Convenience script (Python + Node)
├── start_project.bat         # Launch backend + frontend on Windows
├── fix_frontend.bat          # Utility to reinstall frontend deps
└── README.md
```

Generated folders such as `backend/uploads/` (processed files) are created at runtime and can be safely ignored by Git.

---

## Workflow

1. **Frontend upload** – A user submits a file plus natural-language instructions.
2. **Backend ingestion** – FastAPI stores the upload, normalises Excel → CSV, and calls the LangGraph workflow.
3. **LangGraph pipeline** – The workflow executes the following nodes:
   - `loader` – Read the CSV into a DataFrame.
   - `instruction_agent` – Call OpenAI (`gpt-4o-mini`) to convert instructions into a structured plan.
   - `validator` – Ensure referenced columns exist in the DataFrame.
   - `cleaner` – Apply remove/keep filters via Pandas.
   - `column_mapper` – Rename columns (optional).
   - `column_reorderer` – Reorder columns using the requested positions (optional).
   - `saver` – Persist the filtered DataFrame to Excel.
   - `llm_summary` – Generate a concise summary of the cleaning operation.
4. **Response assembly** – The backend packages the agent plan, warnings, summary, rows removed/remaining, and download link.
5. **Frontend display** – React shows the plan, warnings, summary, and allows the user to download the cleaned file.

---

## Setup

### 1. Clone and create a virtual environment (recommended)

```bash
git clone <repo-url>
cd excel-cleaning-agent
python -m venv .venv
.venv\Scripts\activate        # Windows
# source .venv/bin/activate   # Linux / macOS
```

### 2. Install backend dependencies

```bash
pip install -r backend/requirements.txt
```

### 3. Install frontend dependencies

```bash
cd frontend
npm install
cd ..
```

### 4. Configure OpenAI

Set the key in the same terminal session that launches the backend (no quotes, avoid trailing spaces):

```bash
set OPENAI_API_KEY=sk-xxxxx      # Windows
# export OPENAI_API_KEY=sk-xxxxx # Linux / macOS
```

Alternatively, on Windows you can persist the key:

```bash
setx OPENAI_API_KEY "sk-xxxxx"
```

Open a new terminal afterwards so the environment picks it up.

---

## Running the Project

### Quick start (Windows)

```bash
start_project.bat
```

The script:
1. Checks/installs backend & frontend dependencies.
2. Starts the FastAPI backend on `http://localhost:5000`.
3. Starts the React dev server on `http://localhost:3000`.
4. Opens the browser automatically.

Ensure `OPENAI_API_KEY` is set in the same console before running the script.

### Manual start

**Terminal 1 – Backend**
```bash
cd backend
set OPENAI_API_KEY=sk-xxxxx   # or export on Linux/macOS
python -m uvicorn app:app --host 0.0.0.0 --port 5000
```

**Terminal 2 – Frontend**
```bash
cd frontend
npm start
```

Visit `http://localhost:3000` to use the UI.

---

## Usage

1. Drop/upload a `.csv` or `.xlsx` file.
2. Describe the cleaning task in English, e.g.:
   - “Remove rows where dem.pn equals 0 and rename email to contact_email.”
   - “Keep customers in California with spend ≥ 1000, move loyalty_score to the first column.”
3. Submit and wait for the agent to execute the workflow.
4. Review the agent plan, warnings (if any), rows removed/remaining, and summary.
5. Download the filtered Excel file.

---

## Troubleshooting

- **Missing dependencies** – rerun `pip install -r backend/requirements.txt` or `npm install` in `frontend/`.
- **`OPENAI_API_KEY not set`** – ensure the environment variable is present in the terminal running the backend.
- **Port in use** – stop conflicting processes or change ports (modify `start_project.bat` / CLI flags).
- **Agent warnings about columns** – check the spelling/case in your instruction and compare with the dataset headers.
- **React dev server build errors** – run `fix_frontend.bat` to reinstall front-end tooling.

---

## License & Contributions

Contributions are welcome—open a PR with a focused change set and accompanying tests where applicable. This project is open source and may be adapted for your workflows.

---

Ready to clean your data? Start the servers and head to **http://localhost:3000** 🚀
