from fastapi import FastAPI, File, UploadFile, Form, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
import os
import sys
import shutil
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from clean_dem_pn import run_agent  # noqa: E402

app = FastAPI(title="Excel Cleaning API")

# Enable CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Create uploads directory (relative to backend folder)
UPLOAD_DIR = Path(__file__).parent / "uploads"
UPLOAD_DIR.mkdir(exist_ok=True)

def allowed_file(filename: str) -> bool:
    """Check if file extension is allowed"""
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ['csv', 'xlsx']

@app.get("/")
def read_root():
    return {"message": "Excel Cleaning API is running"}

@app.post("/api/upload")
async def upload_file(
    file: UploadFile = File(...),
    instructions: str = Form(...)
):
    """
    Upload a CSV/Excel file and process it with the cleaning script
    """
    try:
        # Validate file
        if not allowed_file(file.filename):
            raise HTTPException(
                status_code=400,
                detail="Invalid file type. Please upload CSV or Excel files."
            )
        
        # Save uploaded file
        file_path = UPLOAD_DIR / file.filename
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
        
        # Convert to CSV if Excel
        csv_path = file_path
        if file.filename.endswith('.xlsx'):
            import pandas as pd
            df = pd.read_excel(file_path)
            csv_path = file_path.with_suffix('.csv')
            df.to_csv(csv_path, index=False)
        
        if not instructions or not instructions.strip():
            raise HTTPException(
                status_code=400,
                detail="Please provide natural language instructions for the agent."
            )

        output_candidate = csv_path.parent / f"{csv_path.stem}_filtered.xlsx"
        try:
            agent_state = run_agent(
                csv_path=str(csv_path),
                instruction_text=instructions.strip(),
                output_path=str(output_candidate),
            )
        except FileNotFoundError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        except RuntimeError as exc:
            raise HTTPException(status_code=500, detail=str(exc))
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"Processing failed: {exc}")

        stdout = agent_state.get("logs", "")
        error_logs = agent_state.get("error_logs", "")
        if error_logs:
            stdout = f"{stdout}\n{error_logs}".strip()
        output_path = Path(agent_state.get("output_path", output_candidate))

        if not output_path.exists():
            raise HTTPException(
                status_code=500,
                detail="Output file not found after processing"
            )

        agent_plan = agent_state.get("agent_plan", {})
        agent_warnings = agent_state.get("agent_errors", [])
        agent_summary = agent_state.get("summary", "")
        
        return {
            'success': True,
            'message': 'File processed successfully',
            'output_file': str(output_path.name),
            'output': stdout,
            'rows_info': extract_rows_info(agent_state.get("logs", "")),
            'agent_plan': agent_plan,
            'agent_warnings': agent_warnings,
            'agent_summary': agent_summary
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"An error occurred: {str(e)}"
        )

def extract_rows_info(output: str) -> dict:
    """Extract rows information from script output"""
    info = {
        'rows_removed': None,
        'rows_remaining': None
    }
    
    for line in output.split('\n'):
        if 'Rows removed:' in line:
            try:
                info['rows_removed'] = int(line.split('Rows removed:')[1].strip())
            except:
                pass
        if 'rows remaining' in line.lower():
            try:
                parts = line.split('rows remaining')[0].strip().split()
                if parts:
                    info['rows_remaining'] = int(parts[-1])
            except:
                pass
    
    return info

@app.get("/api/download/{filename}")
async def download_file(filename: str):
    """
    Download the processed file
    """
    file_path = UPLOAD_DIR / filename
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="File not found")
    
    return FileResponse(
        path=str(file_path),
        filename=filename,
        media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=5000)

