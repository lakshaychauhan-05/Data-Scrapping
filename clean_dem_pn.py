import os
import sys
import json
import contextlib
import io
import pandas as pd
from typing import TypedDict, Any, Dict, List, Optional, Literal
from langgraph.graph import StateGraph, START, END
from openai import OpenAI
import google.generativeai as genai
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeoutError

# Force unbuffered output
try:
    sys.stdout.reconfigure(line_buffering=True)
    sys.stderr.reconfigure(line_buffering=True)
except AttributeError:
    # Python < 3.7 doesn't have reconfigure
    pass

class FilterInstruction(TypedDict, total=False):
    action: Literal["remove", "keep"]
    column: str
    operator: str
    value: Any
    description: Optional[str]


class AgentPlan(TypedDict, total=False):
    filters: List[FilterInstruction]
    filter_logic: Literal["all", "any"]
    column_positions: Dict[str, int]
    column_mapping: Dict[str, str]
    notes: List[str]


class FilterState(TypedDict):
    csv_path: str
    output_path: str
    df: Any
    filtered_df: Any
    rows_removed: int
    summary: str
    client: Any
    column_mapping: Dict[str, str]
    column_positions: Dict[str, int]
    instruction_text: str
    agent_plan: AgentPlan
    agent_errors: List[str]
    filter_logic: Literal["all", "any"]
    llm_type: Literal["openai", "gemini"]
    llm_api_key: str

def call_llm_openai(client: OpenAI, system_prompt: str, user_prompt: str, model: str = "gpt-4o-mini", temperature: float = 0.2, max_tokens: int = 500) -> str:
    """Call OpenAI API and return the response content with timeout handling"""
    try:
        print(f"Calling OpenAI API with model: {model}", flush=True)
        
        # Use ThreadPoolExecutor for timeout handling
        executor = ThreadPoolExecutor(max_workers=1)
        future = executor.submit(
            lambda: client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=temperature,
                max_tokens=max_tokens,
            )
        )
        
        try:
            response = future.result(timeout=60.0)  # 60 second timeout for OpenAI
            content = response.choices[0].message.content or ""
            print(f"OpenAI API call completed successfully, response length: {len(content)}", flush=True)
            return content
        except FutureTimeoutError:
            raise RuntimeError("OpenAI API call timed out after 60 seconds")
        finally:
            executor.shutdown(wait=True)
            
    except Exception as e:
        error_str = str(e)
        print(f"OpenAI API call failed: {error_str}", flush=True)
        
        # Check for authentication errors
        if "authentication" in error_str.lower() or "api key" in error_str.lower() or "invalid" in error_str.lower():
            raise RuntimeError(f"OpenAI API authentication failed: {error_str}. Please check your API key.")
        
        # Re-raise timeout errors
        if "timeout" in error_str.lower() or "timed out" in error_str.lower():
            raise RuntimeError(f"OpenAI API call timed out: {error_str}")
        
        # Re-raise other errors
        raise RuntimeError(f"OpenAI API call failed: {error_str}") from e

def _call_gemini_internal(api_key: str, model_name: str, full_prompt: str, generation_config: dict) -> str:
    """Internal function to call Gemini API (used with timeout wrapper)"""
    genai.configure(api_key=api_key)
    model_instance = genai.GenerativeModel(model_name)
    
    response = model_instance.generate_content(
        full_prompt,
        generation_config=generation_config
    )
    
    # Check if response has text
    if hasattr(response, 'text') and response.text:
        return response.text
    elif hasattr(response, 'candidates') and response.candidates:
        # Try to get text from candidates
        candidate = response.candidates[0]
        if hasattr(candidate, 'content') and hasattr(candidate.content, 'parts'):
            text_parts = [part.text for part in candidate.content.parts if hasattr(part, 'text')]
            if text_parts:
                return ''.join(text_parts)
    
    # If we got here, response structure is unexpected
    raise ValueError(f"Unexpected response structure from {model_name}")

def call_llm_gemini(api_key: str, system_prompt: str, user_prompt: str, model: str = "gemini-1.5-flash", temperature: float = 0.2, max_tokens: int = 500) -> str:
    """Call Google Gemini API and return the response content with timeout handling"""
    try:
        # Combine system and user prompts for Gemini
        full_prompt = f"{system_prompt}\n\n{user_prompt}"
        
        # Use dictionary for generation_config (more compatible)
        generation_config = {
            "temperature": temperature,
            "max_output_tokens": max_tokens,
        }
        
        # Try the specified model, fallback to alternatives if it fails
        # Use gemini-1.5-flash first as it's the fastest
        model_alternatives = [model, "gemini-1.5-flash", "gemini-1.5-pro", "gemini-pro"]
        # Remove duplicates while preserving order
        seen = set()
        model_alternatives = [m for m in model_alternatives if not (m in seen or seen.add(m))]
        
        last_error = None
        timeout_seconds = 90  # 90 second timeout per model attempt
        
        for model_name in model_alternatives:
            try:
                print(f"Attempting to use Gemini model: {model_name} (timeout: {timeout_seconds}s)", flush=True)
                
                # Use ThreadPoolExecutor for timeout handling
                with ThreadPoolExecutor(max_workers=1) as executor:
                    future = executor.submit(_call_gemini_internal, api_key, model_name, full_prompt, generation_config)
                    try:
                        result = future.result(timeout=timeout_seconds)
                        print(f"Successfully got response from {model_name}", flush=True)
                        return result
                    except FutureTimeoutError:
                        timeout_msg = f"Gemini API call timed out after {timeout_seconds} seconds with model {model_name}"
                        print(f"Timeout after {timeout_seconds}s with model {model_name}, trying next model...", flush=True)
                        last_error = RuntimeError(timeout_msg)
                        continue
                
            except Exception as e:
                last_error = e
                error_str = str(e)
                print(f"Error with model {model_name}: {error_str}", flush=True)
                
                # If it's an API key error, don't try other models
                if "API_KEY" in error_str.upper() or "authentication" in error_str.lower() or "invalid" in error_str.lower() and "key" in error_str.lower():
                    raise RuntimeError(f"Gemini API authentication failed: {error_str}. Please check your API key.")
                
                if model_name == model_alternatives[-1]:
                    # Last model failed, raise the error
                    raise
                # Try next model
                continue
        
        # If all models failed
        if last_error:
            raise last_error
        raise Exception("All Gemini models failed without specific error")
        
    except RuntimeError:
        # Re-raise RuntimeErrors (like auth errors) as-is
        raise
    except Exception as e:
        error_msg = f"Gemini API call failed: {str(e)}"
        print(error_msg, flush=True)
        import traceback
        traceback.print_exc()
        raise RuntimeError(error_msg) from e

def loader(state: FilterState) -> FilterState:
    """Read CSV file into DataFrame"""
    df = pd.read_csv(state["csv_path"])
    state["df"] = df
    print(f"Loaded CSV: {state['csv_path']} ({len(df)} rows)", flush=True)
    return state

def instruction_agent(state: FilterState) -> FilterState:
    """Use LLM to convert natural language instructions into a structured agent plan."""
    print("Calling LLM agent to interpret instructions...", flush=True)

    llm_type = state.get("llm_type", "openai")
    api_key = state.get("llm_api_key", "").strip()
    
    if not api_key:
        # Fallback to environment variable for backward compatibility
        if llm_type == "openai":
            api_key = (os.getenv("OPENAI_API_KEY") or "").strip()
        elif llm_type == "gemini":
            api_key = (os.getenv("GEMINI_API_KEY") or "").strip()
    
    if not api_key:
        error = f"{llm_type.upper()}_API_KEY not provided. The agent requires an LLM to operate."
        print(f"Error: {error}", flush=True)
        state["agent_errors"].append(error)
        raise RuntimeError(error)

    # Initialize client based on LLM type
    client = None
    if llm_type == "openai":
        client = OpenAI(api_key=api_key)
        state["client"] = client
    elif llm_type == "gemini":
        genai.configure(api_key=api_key)
        state["client"] = None  # Gemini doesn't use a persistent client object

    instruction_text = state["instruction_text"]
    system_prompt = (
        "You are an expert data-cleaning agent. Convert the user's natural language instructions "
        "into a structured JSON plan for pandas-based processing. Only reference columns that the user mentions explicitly. "
        "When unsure, note the ambiguity in the notes field instead of guessing. "
        "The JSON schema must be:\n"
        "{\n"
        '  "filters": [\n'
        "    {\n"
        '      "action": "remove" | "keep",\n'
        '      "column": "<column name>",\n'
        '      "operator": "==", "!=", ">", "<", ">=", "<=",\n'
        '      "value": number | string,\n'
        '      "description": "<short natural language summary>"\n'
        "    }\n"
        "  ],\n"
        '  "filter_logic": "all" | "any",\n'
        "  \"column_positions\": {\"Column Name\": 1},\n"
        "  \"column_mapping\": {\"Current Name\": \"New Name\"},\n"
        "  \"notes\": [\"items highlighting assumptions or questions\"]\n"
        "}\n"
        "If a section does not apply, return an empty list or object. "
        "Values must retain numeric type when possible. If you cannot determine a column or value, leave the filters list empty and add a note explaining why."
    )

    user_prompt = (
        "Instruction Text:\n"
        f"{instruction_text}\n\n"
        "Return JSON only, without any extra text or code fencing."
    )

    try:
        if llm_type == "openai":
            print(f"Calling OpenAI API...", flush=True)
            content = call_llm_openai(client, system_prompt, user_prompt, model="gpt-4o-mini", temperature=0.2, max_tokens=500)
        elif llm_type == "gemini":
            print(f"Calling Gemini API...", flush=True)
            content = call_llm_gemini(api_key, system_prompt, user_prompt, model="gemini-1.5-flash", temperature=0.2, max_tokens=500)
        else:
            raise ValueError(f"Unsupported LLM type: {llm_type}")
        
        # Clean up content - remove markdown code fences if present
        content = content.strip()
        if content.startswith("```json"):
            content = content[7:]
        elif content.startswith("```"):
            content = content[3:]
        if content.endswith("```"):
            content = content[:-3]
        content = content.strip()
        
        plan: AgentPlan = json.loads(content or "{}")
    except json.JSONDecodeError as exc:
        error = f"LLM agent returned invalid JSON: {exc}. Response: {content[:200]}"
        print(error, flush=True)
        state["agent_errors"].append(error)
        raise
    except Exception as exc:
        error = f"LLM agent failed to parse instructions: {exc}"
        print(error, flush=True)
        state["agent_errors"].append(error)
        raise

    plan.setdefault("filters", [])
    plan.setdefault("filter_logic", "all")
    plan.setdefault("column_positions", {})
    plan.setdefault("column_mapping", {})
    plan.setdefault("notes", [])

    state["agent_plan"] = plan
    state["column_positions"] = plan.get("column_positions", {})
    state["column_mapping"] = plan.get("column_mapping", {})
    state["filter_logic"] = plan.get("filter_logic", "all")  # type: ignore

    print("Agent plan received:", flush=True)
    print(json.dumps(plan, indent=2), flush=True)
    return state

def validator(state: FilterState) -> FilterState:
    """Validate that agent plan aligns with DataFrame columns."""
    df = state["df"]
    available_columns = set(df.columns)
    plan = state["agent_plan"]

    invalid_columns = []
    for filt in plan.get("filters", []):
        column = filt.get("column")
        if column and column not in available_columns:
            invalid_columns.append(column)

    for column in plan.get("column_positions", {}).keys():
        if column not in available_columns:
            invalid_columns.append(column)

    for column in plan.get("column_mapping", {}).keys():
        if column not in available_columns:
            invalid_columns.append(column)

    if invalid_columns:
        message = (
            "The agent referenced columns that do not exist in the dataset: "
            f"{', '.join(sorted(set(invalid_columns)))}. Available columns include: "
            f"{', '.join(list(df.columns)[:10])}..."
        )
        print(f"Error: {message}", flush=True)
        state["agent_errors"].append(message)
        raise ValueError(message)

    print("Agent plan validated against available columns.", flush=True)
    return state

def coerce_value(value: Any) -> Any:
    """Convert value to int or float when appropriate."""
    if isinstance(value, (int, float)):
        return value
    if value is None:
        return value
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        value = value.strip()
        if value.lower() in {"true", "false"}:
            return value.lower() == "true"
        try:
            if "." in value:
                return float(value)
            return int(value)
        except ValueError:
            return value
    return value


def apply_filter(df, column: str, operator: str, value: Any):
    """Return mask for filter operation."""
    if column not in df.columns:
        raise ValueError(f"Column '{column}' not found in DataFrame.")
    series = df[column]
    value = coerce_value(value)

    if operator == "==":
        return series == value
    if operator == "!=":
        return series != value
    if operator == ">":
        return series > value
    if operator == "<":
        return series < value
    if operator == ">=":
        return series >= value
    if operator == "<=":
        return series <= value
    raise ValueError(f"Unsupported operator: {operator}")


def cleaner(state: FilterState) -> FilterState:
    """Apply agent-directed filters."""
    df = state["df"]
    plan = state["agent_plan"]
    filters = plan.get("filters", [])

    if not filters:
        print("No filters supplied by agent. DataFrame remains unchanged.", flush=True)
        state["filtered_df"] = df.copy()
        state["rows_removed"] = 0
        return state

    initial_count = len(df)

    filtered_df = df.copy()
    total_removed = 0

    for instruction in filters:
        column = instruction.get("column")
        operator = instruction.get("operator")
        value = instruction.get("value")
        action = instruction.get("action", "remove")

        if not column or not operator:
            note = f"Skipping filter with missing column/operator: {instruction}"
            print(note, flush=True)
            state["agent_errors"].append(note)
            continue

        mask = apply_filter(filtered_df, column, operator, value)

        before_count = len(filtered_df)

        if action == "remove":
            filtered_df = filtered_df[~mask]
        elif action == "keep":
            filtered_df = filtered_df[mask]
        else:
            note = f"Unsupported action '{action}' for filter on column '{column}'. Skipping."
            print(note, flush=True)
            state["agent_errors"].append(note)
            continue

        after_count = len(filtered_df)
        step_removed = before_count - after_count if action == "remove" else before_count - after_count
        total_removed += max(step_removed, 0)

        description = instruction.get("description") or f"{action} rows where {column} {operator} {value}"
        print(f"Filter applied: {description}. Rows now: {after_count}", flush=True)

    rows_removed = initial_count - len(filtered_df)
    if rows_removed < 0:
        rows_removed = total_removed

    state["filtered_df"] = filtered_df
    state["rows_removed"] = rows_removed
    print(f"Total rows removed by agent: {rows_removed}. Rows remaining: {len(filtered_df)}", flush=True)
    return state

def column_mapper(state: FilterState) -> FilterState:
    """Apply optional column mapping to the filtered DataFrame"""
    mapping = state.get("column_mapping") or {}
    if not mapping:
        return state

    filtered_df = state["filtered_df"]
    missing_columns = [source for source in mapping if source not in filtered_df.columns]

    if missing_columns:
        print(f"Warning: Column mapping skipped for missing columns: {', '.join(missing_columns)}", flush=True)

    # Only include mappings where the source column exists
    effective_mapping = {source: target for source, target in mapping.items() if source in filtered_df.columns}

    if not effective_mapping:
        return state

    state["filtered_df"] = filtered_df.rename(columns=effective_mapping)
    print(f"Mapped columns: {effective_mapping}", flush=True)
    return state

def column_reorderer(state: FilterState) -> FilterState:
    """Reorder columns based on optional position mapping"""
    positions = state.get("column_positions") or {}
    if not positions:
        return state

    df = state["filtered_df"]
    total_columns = len(df.columns)

    if total_columns == 0:
        return state

    valid_positions: Dict[str, int] = {}
    skipped_columns = []
    invalid_positions = []

    for column, position in positions.items():
        if column not in df.columns:
            skipped_columns.append(column)
            continue
        try:
            position_int = int(position)
        except (TypeError, ValueError):
            invalid_positions.append((column, position))
            continue

        if position_int < 1:
            invalid_positions.append((column, position))
            continue

        valid_positions[column] = min(position_int, total_columns)

    if skipped_columns:
        print(f"Warning: Column reordering skipped for missing columns: {', '.join(skipped_columns)}", flush=True)
    if invalid_positions:
        details = ", ".join(f"{col} -> {pos}" for col, pos in invalid_positions)
        print(f"Warning: Column reordering skipped for invalid positions: {details}", flush=True)

    if not valid_positions:
        return state

    ordered_slots = [None] * total_columns
    replacements = []

    for column, position in valid_positions.items():
        index = min(position, total_columns) - 1
        occupying_column = ordered_slots[index]
        if occupying_column and occupying_column != column:
            replacements.append((column, position, occupying_column))
        ordered_slots[index] = column

    if replacements:
        for column, position, replaced in replacements:
            print(
                f"Info: Column '{column}' placed at position {position}, replacing '{replaced}', which will retain its original order.",
                flush=True
            )

    assigned_columns = {col for col in ordered_slots if col}
    remaining_columns = [col for col in df.columns if col not in assigned_columns]
    reordered_columns = []
    remaining_iter = iter(remaining_columns)

    for slot in ordered_slots:
        if slot is None:
            try:
                reordered_columns.append(next(remaining_iter))
            except StopIteration:
                pass
        else:
            reordered_columns.append(slot)

    # Append any leftover columns (e.g., if there were conflicts)
    reordered_columns.extend(list(remaining_iter))

    # Ensure no duplicates and all columns present
    seen = set()
    final_columns = []
    for column in reordered_columns:
        if column not in seen:
            final_columns.append(column)
            seen.add(column)

    missing_columns = [col for col in df.columns if col not in seen]
    if missing_columns:
        final_columns.extend(missing_columns)

    state["filtered_df"] = df[final_columns]
    print(f"Reordered columns based on positions: {valid_positions}", flush=True)
    return state

def saver(state: FilterState) -> FilterState:
    """Write filtered DataFrame to Excel file"""
    filtered_df = state["filtered_df"]
    output_path = state["output_path"]
    
    try:
        filtered_df.to_excel(output_path, index=False, engine='openpyxl')
        print(f"Saved Excel: {output_path}", flush=True)
    except PermissionError:
        # File might be open in Excel, try with a timestamp suffix
        import datetime
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        base_name = output_path.replace('.xlsx', '')
        new_output_path = f"{base_name}_{timestamp}.xlsx"
        try:
            filtered_df.to_excel(new_output_path, index=False, engine='openpyxl')
            print(f"Saved Excel (alternative): {new_output_path}", flush=True)
            state["output_path"] = new_output_path
        except Exception as e:
            print(f"Warning: Could not save Excel file: {e}", flush=True)
            print("Continuing with LLM summary...", flush=True)
    except Exception as e:
        print(f"Warning: Could not save Excel file: {e}", flush=True)
        print("Continuing with LLM summary...", flush=True)
    
    return state

def llm_summary(state: FilterState) -> FilterState:
    """Call LLM to create a 2-line summary."""
    print("\nGenerating LLM summary...", flush=True)
    
    llm_type = state.get("llm_type", "openai")
    api_key = state.get("llm_api_key", "").strip()
    
    if not api_key:
        # Fallback to environment variable for backward compatibility
        if llm_type == "openai":
            api_key = (os.getenv("OPENAI_API_KEY") or "").strip()
        elif llm_type == "gemini":
            api_key = (os.getenv("GEMINI_API_KEY") or "").strip()
    
    if not api_key:
        state["summary"] = (
            f"Summary unavailable: {llm_type.upper()}_API_KEY not provided. "
            "Please provide the API key before running the script."
        )
        print(f"Warning: {llm_type.upper()}_API_KEY not set. LLM summary will be skipped.", flush=True)
        return state

    rows_removed = state["rows_removed"]
    rows_remaining = len(state["filtered_df"])

    instruction_text = state.get("instruction_text", "No instructions provided")
    plan = state.get("agent_plan", {})
    filters = plan.get("filters", [])
    filter_descriptions = "; ".join(
        filter_item.get("description")
        or f"{filter_item.get('action', 'remove')} rows where {filter_item.get('column')} {filter_item.get('operator')} {filter_item.get('value')}"
        for filter_item in filters
    ) or "No filters applied"

    system_prompt = "You are a data analysis assistant. Provide concise 2-line summaries."
    user_prompt = (
        f"Create a concise 2-line summary of this data cleaning operation. "
        f"Instruction text: {instruction_text}. "
        f"Filters applied: {filter_descriptions}. "
        f"Rows removed: {rows_removed}. Rows remaining: {rows_remaining}."
    )

    try:
        if llm_type == "openai":
            client = state.get("client") or OpenAI(api_key=api_key)
            content = call_llm_openai(client, system_prompt, user_prompt, model="gpt-4o-mini", temperature=0.2, max_tokens=100)
        elif llm_type == "gemini":
            content = call_llm_gemini(api_key, system_prompt, user_prompt, model="gemini-1.5-flash", temperature=0.2, max_tokens=100)
        else:
            raise ValueError(f"Unsupported LLM type: {llm_type}")
        
        state["summary"] = content
        print(f"\nLLM Summary:\n{state['summary']}\n", flush=True)
    except Exception as e:
        state["summary"] = f"Summary generation failed: {str(e)}"
        print(f"\nLLM Summary error: {e}\n", flush=True)
        import traceback
        traceback.print_exc()
    
    return state

def create_workflow():
    """Create LangGraph StateGraph pipeline"""
    workflow = StateGraph(FilterState)
    
    workflow.add_node("loader", loader)
    workflow.add_node("instruction_agent", instruction_agent)
    workflow.add_node("validator", validator)
    workflow.add_node("cleaner", cleaner)
    workflow.add_node("column_mapper", column_mapper)
    workflow.add_node("column_reorderer", column_reorderer)
    workflow.add_node("saver", saver)
    workflow.add_node("llm_summary", llm_summary)
    
    workflow.add_edge(START, "loader")
    workflow.add_edge("loader", "instruction_agent")
    workflow.add_edge("instruction_agent", "validator")
    workflow.add_edge("validator", "cleaner")
    workflow.add_edge("cleaner", "column_mapper")
    workflow.add_edge("column_mapper", "column_reorderer")
    workflow.add_edge("column_reorderer", "saver")
    workflow.add_edge("saver", "llm_summary")
    workflow.add_edge("llm_summary", END)
    
    return workflow.compile()

def run_agent(
    csv_path: str,
    instruction_text: str,
    output_path: Optional[str] = None,
    column_mapping: Optional[Dict[str, str]] = None,
    column_positions: Optional[Dict[str, int]] = None,
    llm_type: Literal["openai", "gemini"] = "openai",
    llm_api_key: Optional[str] = None,
) -> Dict[str, Any]:
    """Execute the LangGraph agent and return the resulting state with captured logs."""
    if not os.path.exists(csv_path):
        raise FileNotFoundError(f"CSV file not found: {csv_path}")

    column_mapping = column_mapping or {}
    column_positions = column_positions or {}
    
    # If API key not provided, try to get from environment for backward compatibility
    if not llm_api_key:
        if llm_type == "openai":
            llm_api_key = (os.getenv("OPENAI_API_KEY") or "").strip()
        elif llm_type == "gemini":
            llm_api_key = (os.getenv("GEMINI_API_KEY") or "").strip()

    initial_state: FilterState = {
        "csv_path": csv_path,
        "output_path": output_path or csv_path.replace('.csv', '_filtered.xlsx'),
        "df": None,
        "filtered_df": None,
        "rows_removed": 0,
        "summary": "",
        "client": None,
        "column_mapping": column_mapping,
        "column_positions": column_positions,
        "instruction_text": instruction_text,
        "agent_plan": AgentPlan(filters=[], filter_logic="all", column_positions={}, column_mapping={}, notes=[]),
        "agent_errors": [],
        "filter_logic": "all",
        "llm_type": llm_type,
        "llm_api_key": llm_api_key or "",
    }

    app = create_workflow()
    stdout_buffer = io.StringIO()
    stderr_buffer = io.StringIO()

    with contextlib.redirect_stdout(stdout_buffer), contextlib.redirect_stderr(stderr_buffer):
        result_state = app.invoke(initial_state)

    logs = stdout_buffer.getvalue()
    error_logs = stderr_buffer.getvalue()

    # Prepare serialisable copy
    result_state = dict(result_state)
    result_state.pop("df", None)
    result_state.pop("filtered_df", None)
    result_state["logs"] = logs
    if error_logs:
        result_state["error_logs"] = error_logs

    return result_state

def load_config(config_path: str) -> dict:
    """Load configuration from JSON file"""
    try:
        with open(config_path, 'r', encoding='utf-8') as f:
            config = json.load(f)
        return config
    except FileNotFoundError:
        print(f"Error: Config file '{config_path}' not found.")
        sys.exit(1)
    except json.JSONDecodeError as e:
        print(f"Error: Invalid JSON in config file '{config_path}': {e}")
        sys.exit(1)
    except Exception as e:
        print(f"Error reading config file: {e}")
        sys.exit(1)

def main():
    # Check if config file is provided or use default
    column_mapping: Dict[str, str] = {}
    column_positions: Dict[str, int] = {}
    instruction_text: str = ""

    if len(sys.argv) >= 2 and sys.argv[1].endswith('.json'):
        # Config file mode - explicit config file provided
        config_path = sys.argv[1]
        config = load_config(config_path)
        
        csv_path = config.get('csv_file')
        instruction_text = config.get('instruction_text', '')
        output_path = config.get('output_file') or (csv_path.replace('.csv', '_filtered.xlsx') if csv_path else None)
        column_mapping = config.get('column_mapping') or {}
        if column_mapping and not isinstance(column_mapping, dict):
            print("Error: 'column_mapping' must be a JSON object mapping source columns to target columns.")
            sys.exit(1)
        column_positions = config.get('column_positions') or {}
        if column_positions and not isinstance(column_positions, dict):
            print("Error: 'column_positions' must be a JSON object mapping column names to 1-based positions.")
            sys.exit(1)
        
        if not csv_path:
            print("Error: 'csv_file' not specified in config file.")
            sys.exit(1)
        if not instruction_text:
            print("Error: 'instruction_text' not specified in config file.")
            sys.exit(1)
            
    elif len(sys.argv) == 1 and os.path.exists('config.json'):
        # No arguments provided, but default config.json exists
        print("Using default config.json file...", flush=True)
        config = load_config('config.json')
        
        csv_path = config.get('csv_file')
        instruction_text = config.get('instruction_text', '')
        output_path = config.get('output_file') or (csv_path.replace('.csv', '_filtered.xlsx') if csv_path else None)
        column_mapping = config.get('column_mapping') or {}
        if column_mapping and not isinstance(column_mapping, dict):
            print("Error: 'column_mapping' must be a JSON object mapping source columns to target columns.")
            sys.exit(1)
        column_positions = config.get('column_positions') or {}
        if column_positions and not isinstance(column_positions, dict):
            print("Error: 'column_positions' must be a JSON object mapping column names to 1-based positions.")
            sys.exit(1)
        
        if not csv_path:
            print("Error: 'csv_file' not specified in config.json.")
            sys.exit(1)
        if not instruction_text:
            print("Error: 'instruction_text' not specified in config.json.")
            sys.exit(1)
            
    elif len(sys.argv) >= 3:
        # Command-line argument mode
        print("Error: This agent-powered version requires a JSON config file with 'instruction_text'.")
        sys.exit(1)
    else:
        print("Usage:")
        print("  Option 1 (Config file): python clean_dem_pn.py config.json")
        print("  Option 2 (Default config): python clean_dem_pn.py  (requires config.json in current directory)")
        print("\nThe config file must include an 'instruction_text' field describing the desired operations in natural language.")
        print("Examples:")
        print("  python clean_dem_pn.py config.json")
        sys.exit(1)
    
    if not os.path.exists(csv_path):
        print(f"Error: File '{csv_path}' not found.")
        sys.exit(1)
    
    try:
        result = run_agent(
            csv_path=csv_path,
            instruction_text=instruction_text,
            output_path=output_path,
            column_mapping=column_mapping,
            column_positions=column_positions,
        )
    except Exception as exc:
        print(f"Error running agent: {exc}")
        sys.exit(1)

    logs = result.get("logs")
    error_logs = result.get("error_logs")
    plan = result.get("agent_plan") or {}
    notes = plan.get("notes", [])

    if logs:
        print(logs, flush=True)
    if error_logs:
        print(error_logs, flush=True)

    print(f"\n{'='*60}", flush=True)
    print("Processing complete!", flush=True)
    print(f"Rows removed: {result['rows_removed']}", flush=True)
    print(f"{'='*60}", flush=True)

    if plan:
        print("\nAgent Plan:", flush=True)
        print(json.dumps(plan, indent=2), flush=True)
    if result.get("agent_errors"):
        print("\nAgent Warnings:", flush=True)
        for warning in result["agent_errors"]:
            print(f"- {warning}", flush=True)
    if notes:
        print("\nAgent Notes:", flush=True)
        for note in notes:
            print(f"- {note}", flush=True)

    if result.get("summary"):
        print(f"\nFinal Summary:\n{result['summary']}\n", flush=True)

if __name__ == "__main__":
    main()
