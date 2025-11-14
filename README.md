# Excel Cleaning Agent

Natural-language driven data cleaning for CSV/Excel files. A React frontend collects your instructions, a FastAPI backend orchestrates a LangGraph pipeline, and an AI model (OpenAI or Google Gemini) acts as the decision-making agent that plans and executes the cleaning workflow.

---

## Overview

- Upload CSV or Excel files (they are normalised to CSV on the backend).
- Describe the cleaning task in plain English (filters, column ordering, renames, keeps/removes).
- Review the interpreted agent plan, warnings, and generated summary.
- Download the cleaned Excel file and inspect processing logs.

---

## Features

- **AI Agent Planner** – Choose between OpenAI `gpt-4o-mini` or Google Gemini to convert text instructions into structured actions.
- **LLM Selection** – Radio button UI to select between OpenAI and Google Gemini providers.
- **Secure API Key Input** – Enter your API key directly in the UI (no environment variables needed).
- **Deterministic Tooling** – Pandas-based filter, rename, reorder, and save steps wrapped as LangGraph tools.
- **Interactive UI** – React SPA with drag-and-drop uploads, live status, and downloadable results.
- **Detailed Feedback** – Surfaced rows removed/remaining, agent plan, warnings, and LLM summary.
- **Robust Error Handling** – Comprehensive timeout handling and LLM-specific error messages.
- **Windows-friendly Startup** – Single `start_project.bat` script to install dependencies and launch both servers.

---

## Requirements

- **Python** ≥ 3.9 (3.12 used in development).
- **Node.js** ≥ 16 with npm.
- **API Key** – Either:
  - **OpenAI API key** with access to `gpt-4o-mini`, OR
  - **Google Gemini API key** (get from [Google AI Studio](https://makersuite.google.com/app/apikey))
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
   - `instruction_agent` – Call the selected LLM (OpenAI `gpt-4o-mini` or Google Gemini) to convert instructions into a structured plan.
   - `validator` – Ensure referenced columns exist in the DataFrame.
   - `cleaner` – Apply remove/keep filters via Pandas.
   - `column_mapper` – Rename columns (optional).
   - `column_reorderer` – Reorder columns using the requested positions (optional).
   - `saver` – Persist the filtered DataFrame to Excel.
   - `llm_summary` – Generate a concise summary of the cleaning operation using the same LLM.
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

### 4. Get API Key (Optional - can also enter in UI)

You can either:
- **Enter API key in the UI** (recommended) – No setup needed, just paste your key when using the app.
- **Set environment variable** (optional, for backward compatibility):

```bash
# For OpenAI
set OPENAI_API_KEY=sk-xxxxx      # Windows
# export OPENAI_API_KEY=sk-xxxxx # Linux / macOS

# For Gemini
set GEMINI_API_KEY=xxxxx         # Windows
# export GEMINI_API_KEY=xxxxx    # Linux / macOS
```

**Note:** The UI method is recommended as it's more secure and flexible. Environment variables are only used as a fallback if no key is provided in the UI.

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

**Note:** You can enter your API key directly in the UI - no need to set environment variables!

### Manual start

**Terminal 1 – Backend**
```bash
cd backend
python -m uvicorn app:app --host 0.0.0.0 --port 5000
# Note: API keys can be entered in the UI, or set environment variables if preferred
```

**Terminal 2 – Frontend**
```bash
cd frontend
npm start
```

Visit `http://localhost:3000` to use the UI.

---

## Usage

1. **Select LLM Provider** – Choose between OpenAI or Google Gemini using the radio buttons.
2. **Enter API Key** – Paste your API key in the secure input field (OpenAI keys start with `sk-`, Gemini keys are alphanumeric).
3. **Upload File** – Drop/upload a `.csv` or `.xlsx` file.
4. **Describe Task** – Enter your cleaning instructions in natural language, e.g.:
   - "Remove rows where dem.pn equals 0 and rename email to contact_email."
   - "Keep customers in California with spend ≥ 1000, move loyalty_score to the first column."
5. **Submit** – Click "Filter & Clean File" and wait for processing (typically 10-60 seconds).
6. **Review Results** – Check the agent plan, warnings (if any), rows removed/remaining, and summary.
7. **Download** – Download the cleaned Excel file.

**Tips:**
- OpenAI is generally faster and more reliable.
- Gemini may take longer but can be a good alternative.
- Both LLMs produce similar results for data cleaning tasks.

---

## Troubleshooting

- **Missing dependencies** – rerun `pip install -r backend/requirements.txt` or `npm install` in `frontend/`.
- **API key errors** – ensure you've selected the correct LLM provider and entered a valid API key:
  - OpenAI keys should start with `sk-`
  - Gemini keys are alphanumeric (typically 39 characters)
- **Timeout errors** – if processing times out:
  - Try using OpenAI instead of Gemini (generally faster)
  - Check your internet connection
  - Verify your API key is valid and has sufficient credits/quota
- **Port in use** – stop conflicting processes or change ports (modify `start_project.bat` / CLI flags).
- **Agent warnings about columns** – check the spelling/case in your instruction and compare with the dataset headers.
- **React dev server build errors** – run `fix_frontend.bat` to reinstall front-end tooling.
- **"ModuleNotFoundError: No module named 'google'"** – install dependencies: `pip install -r backend/requirements.txt`

---

## License & Contributions

Contributions are welcome—open a PR with a focused change set and accompanying tests where applicable. This project is open source and may be adapted for your workflows.

---

Ready to clean your data? Start the servers and head to **http://localhost:3000** 🚀
