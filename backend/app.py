from fastapi import FastAPI, File, UploadFile, Form, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
import os
import sys
import shutil
import re
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeoutError
import asyncio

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
    instructions: str = Form(...),
    llm_type: str = Form("openai"),
    llm_api_key: str = Form("")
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
        
        # Validate LLM type
        if llm_type not in ["openai", "gemini"]:
            raise HTTPException(
                status_code=400,
                detail="Invalid LLM type. Must be 'openai' or 'gemini'."
            )
        
        # Validate API key
        llm_api_key = llm_api_key.strip()
        if not llm_api_key:
            raise HTTPException(
                status_code=400,
                detail=f"Please provide an API key for {llm_type.upper()}."
            )
        
        # Validate API key format matches LLM type
        if llm_type == "openai":
            # OpenAI keys typically start with "sk-" and are at least 20 characters
            if not llm_api_key.startswith("sk-"):
                raise HTTPException(
                    status_code=400,
                    detail='Invalid OpenAI API key format. OpenAI keys should start with "sk-". Please check that you selected the correct LLM provider.'
                )
            if len(llm_api_key) < 20:
                raise HTTPException(
                    status_code=400,
                    detail="Invalid OpenAI API key format. The key appears to be too short. Please check that you entered the correct API key."
                )
        elif llm_type == "gemini":
            # Gemini keys are alphanumeric, typically 39 characters, but can vary
            if len(llm_api_key) < 20:
                raise HTTPException(
                    status_code=400,
                    detail="Invalid Gemini API key format. The key appears to be too short. Please check that you entered the correct API key."
                )
            # Basic check: should be alphanumeric (may contain some special chars)
            if not re.match(r'^[A-Za-z0-9_-]+$', llm_api_key):
                raise HTTPException(
                    status_code=400,
                    detail='Invalid Gemini API key format. The key contains invalid characters. Please check that you selected the correct LLM provider.'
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
            # Run agent with timeout (5 minutes = 300 seconds for better reliability)
            # Use asyncio to run the synchronous function with timeout
            loop = asyncio.get_event_loop()
            executor = ThreadPoolExecutor(max_workers=1)
            
            # Set timeout based on LLM type (Gemini might need more time)
            timeout_seconds = 300.0 if llm_type == "gemini" else 180.0  # 5 min for Gemini, 3 min for OpenAI
            
            print(f"Starting processing with {llm_type.upper()} (timeout: {timeout_seconds}s)", flush=True)
            
            try:
                agent_state = await asyncio.wait_for(
                    loop.run_in_executor(
                        executor,
                        lambda: run_agent(
                            str(csv_path),
                            instructions.strip(),
                            str(output_candidate),
                            None,  # column_mapping
                            None,  # column_positions
                            llm_type,  # type: ignore
                            llm_api_key,
                        )
                    ),
                    timeout=timeout_seconds
                )
                print(f"Processing completed successfully with {llm_type.upper()}", flush=True)
            except asyncio.TimeoutError:
                executor.shutdown(wait=False)
                llm_name = "Gemini" if llm_type == "gemini" else "OpenAI"
                alternative = "OpenAI" if llm_type == "gemini" else "Gemini"
                raise HTTPException(
                    status_code=504,
                    detail=f"{llm_name} API request timed out after {int(timeout_seconds/60)} minutes. The API may be slow or unresponsive. Please try again or use {alternative} instead."
                )
            except FutureTimeoutError:
                executor.shutdown(wait=False)
                llm_name = "Gemini" if llm_type == "gemini" else "OpenAI"
                alternative = "OpenAI" if llm_type == "gemini" else "Gemini"
                raise HTTPException(
                    status_code=504,
                    detail=f"{llm_name} API request timed out. The API may be slow or unresponsive. Please try again or use {alternative} instead."
                )
            finally:
                executor.shutdown(wait=True)
                
        except HTTPException:
            raise
        except FileNotFoundError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        except RuntimeError as exc:
            error_msg = str(exc)
            # Check if it's a timeout or API error
            if "timeout" in error_msg.lower() or "timed out" in error_msg.lower():
                llm_name = "Gemini" if llm_type == "gemini" else "OpenAI"
                alternative = "OpenAI" if llm_type == "gemini" else "Gemini"
                raise HTTPException(
                    status_code=504,
                    detail=f"{llm_name} API request timed out: {error_msg}. Please try again or use {alternative} instead."
                )
            elif "authentication" in error_msg.lower() or "api key" in error_msg.lower() or ("invalid" in error_msg.lower() and "key" in error_msg.lower()):
                raise HTTPException(status_code=401, detail=error_msg)
            else:
                raise HTTPException(status_code=500, detail=error_msg)
        except Exception as exc:
            error_msg = str(exc)
            if "timeout" in error_msg.lower() or "timed out" in error_msg.lower():
                llm_name = "Gemini" if llm_type == "gemini" else "OpenAI"
                alternative = "OpenAI" if llm_type == "gemini" else "Gemini"
                raise HTTPException(
                    status_code=504,
                    detail=f"{llm_name} API request timed out: {error_msg}. Please try again or use {alternative} instead."
                )
            raise HTTPException(status_code=500, detail=f"Processing failed: {error_msg}")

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

