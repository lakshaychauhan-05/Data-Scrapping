import React, { useState } from 'react';
import './App.css';
import axios from 'axios';

function App() {
  const [file, setFile] = useState(null);
  const [instructionText, setInstructionText] = useState('');
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);
  const [dragActive, setDragActive] = useState(false);
  const [llmType, setLlmType] = useState('openai');
  const [llmApiKey, setLlmApiKey] = useState('');

  const handleDrag = (e) => {
    e.preventDefault();
    e.stopPropagation();
    if (e.type === "dragenter" || e.type === "dragover") {
      setDragActive(true);
    } else if (e.type === "dragleave") {
      setDragActive(false);
    }
  };

  const handleDrop = (e) => {
    e.preventDefault();
    e.stopPropagation();
    setDragActive(false);
    
    if (e.dataTransfer.files && e.dataTransfer.files[0]) {
      setFile(e.dataTransfer.files[0]);
      setError(null);
    }
  };

  const handleFileChange = (e) => {
    if (e.target.files && e.target.files[0]) {
      setFile(e.target.files[0]);
      setError(null);
    }
  };

  const handleDownload = async (filename) => {
    try {
      const response = await axios.get(`/api/download/${filename}`, {
        responseType: 'blob',
      });
      
      const url = window.URL.createObjectURL(new Blob([response.data]));
      const link = document.createElement('a');
      link.href = url;
      link.setAttribute('download', filename);
      document.body.appendChild(link);
      link.click();
      link.remove();
    } catch (err) {
      setError('Failed to download file');
    }
  };

  const validateApiKey = (key, type) => {
    const trimmedKey = key.trim();
    if (!trimmedKey) {
      return { valid: false, message: `Please provide an API key for ${type.toUpperCase()}.` };
    }
    
    if (type === 'openai') {
      // OpenAI keys typically start with "sk-" and are at least 20 characters
      // Can be "sk-" (legacy) or "sk-proj-" (newer project keys)
      if (!trimmedKey.startsWith('sk-')) {
        return { valid: false, message: 'Invalid OpenAI API key format. OpenAI keys should start with "sk-".' };
      }
      if (trimmedKey.length < 20) {
        return { valid: false, message: 'Invalid OpenAI API key format. The key appears to be too short.' };
      }
    } else if (type === 'gemini') {
      // Gemini keys are alphanumeric, typically 39 characters, but can vary
      // They don't have a specific prefix, but should be reasonable length
      if (trimmedKey.length < 20) {
        return { valid: false, message: 'Invalid Gemini API key format. The key appears to be too short.' };
      }
      // Basic check: should be alphanumeric (may contain some special chars)
      if (!/^[A-Za-z0-9_-]+$/.test(trimmedKey)) {
        return { valid: false, message: 'Invalid Gemini API key format. The key contains invalid characters.' };
      }
    }
    
    return { valid: true };
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    
    if (!file) {
      setError('Please select a file');
      return;
    }
    
    if (!instructionText.trim()) {
      setError('Please describe the cleaning instructions in natural language.');
      return;
    }

    setLoading(true);
    setError(null);
    setResult(null);

    // Validate API key format
    const keyValidation = validateApiKey(llmApiKey, llmType);
    if (!keyValidation.valid) {
      setError(keyValidation.message);
      setLoading(false);
      return;
    }

    const formData = new FormData();
    formData.append('file', file);
    formData.append('instructions', instructionText);
    formData.append('llm_type', llmType);
    formData.append('llm_api_key', llmApiKey);

    try {
      const response = await axios.post('/api/upload', formData, {
        headers: {
          'Content-Type': 'multipart/form-data',
        },
        timeout: 360000, // 6 minutes timeout (360 seconds) - increased for reliability
      });

      setResult({
        success: true,
        message: response.data.message,
        output: response.data.output,
        outputFile: response.data.output_file,
        rowsInfo: response.data.rows_info,
        agentPlan: response.data.agent_plan,
        agentWarnings: response.data.agent_warnings,
        agentSummary: response.data.agent_summary,
      });
    } catch (err) {
      if (err.code === 'ECONNABORTED' || err.message?.includes('timeout')) {
        const llmName = llmType === 'gemini' ? 'Gemini' : 'OpenAI';
        const alternative = llmType === 'gemini' ? 'OpenAI' : 'Gemini';
        setError(`${llmName} API request timed out. The API may be slow or unresponsive. Please try again or use ${alternative} instead.`);
      } else {
        // Use the error message from backend if available, otherwise use generic message
        const errorDetail = err.response?.data?.detail || err.message || 'An error occurred';
        setError(errorDetail);
      }
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="app">
      <div className="container">
        <header className="header">
          <h1>📊 Excel Cleaning Tool</h1>
          <p>Upload your CSV/Excel file and filter rows with ease</p>
        </header>

        <form onSubmit={handleSubmit} className="form">
          <div className="upload-section">
            <div
              className={`upload-area ${dragActive ? 'drag-active' : ''} ${file ? 'has-file' : ''}`}
              onDragEnter={handleDrag}
              onDragLeave={handleDrag}
              onDragOver={handleDrag}
              onDrop={handleDrop}
            >
              <input
                type="file"
                id="file-input"
                accept=".csv,.xlsx"
                onChange={handleFileChange}
                className="file-input"
              />
              <label htmlFor="file-input" className="upload-label">
                {file ? (
                  <>
                    <span className="file-icon">📄</span>
                    <span className="file-name">{file.name}</span>
                    <span className="file-size">
                      ({(file.size / 1024).toFixed(2)} KB)
                    </span>
                  </>
                ) : (
                  <>
                    <span className="upload-icon">📤</span>
                    <span className="upload-text">
                      Drag & drop your file here or click to browse
                    </span>
                    <span className="upload-hint">Supports CSV and Excel files</span>
                  </>
                )}
              </label>
            </div>
          </div>

          <div className="form-group">
            <label className="label">
              LLM Provider *
            </label>
            <div className="radio-group">
              <label className="radio-label">
                <input
                  type="radio"
                  name="llm-type"
                  value="openai"
                  checked={llmType === 'openai'}
                  onChange={(e) => setLlmType(e.target.value)}
                  className="radio-input"
                />
                <span>OpenAI API Key</span>
              </label>
              <label className="radio-label">
                <input
                  type="radio"
                  name="llm-type"
                  value="gemini"
                  checked={llmType === 'gemini'}
                  onChange={(e) => setLlmType(e.target.value)}
                  className="radio-input"
                />
                <span>Google Gemini API Key</span>
              </label>
            </div>
          </div>

          <div className="form-group">
            <label htmlFor="llm-api-key" className="label">
              API Key *
            </label>
            <input
              type="password"
              id="llm-api-key"
              value={llmApiKey}
              onChange={(e) => setLlmApiKey(e.target.value)}
              placeholder={llmType === 'openai' ? 'Enter your OpenAI API key' : 'Enter your Gemini API key'}
              className="input"
              required
            />
            <small className="hint">
              Your API key is sent securely to the backend and used only for processing your request.
            </small>
          </div>

          <div className="form-group">
            <label htmlFor="instruction-text" className="label">
              Cleaning Instructions *
            </label>
            <input
              type="text"
              id="instruction-text"
              value={instructionText}
              onChange={(e) => setInstructionText(e.target.value)}
              placeholder="Describe how you want to clean the file (e.g., remove rows where balance < 100, keep columns name/email)"
              className="input"
              required
            />
            <small className="hint">
              Use natural language. The AI agent will interpret your request into filters, column ordering, and renames.
            </small>
          </div>

          <button
            type="submit"
            className={`submit-button ${loading ? 'loading' : ''}`}
            disabled={loading}
          >
            {loading ? (
              <>
                <span className="spinner"></span>
                Processing...
              </>
            ) : (
              <>
                <span>🔍</span>
                Filter & Clean File
              </>
            )}
          </button>
        </form>

        {error && (
          <div className="alert alert-error">
            <span className="alert-icon">⚠️</span>
            <span>{error}</span>
          </div>
        )}

        {result && result.success && (
          <div className="alert alert-success">
            <span className="alert-icon">✅</span>
            <div className="result-content">
              <p><strong>{result.message}</strong></p>
              {result.agentSummary && (
                <p className="agent-summary">🧠 Agent summary: {result.agentSummary}</p>
              )}
              {result.agentPlan && (
                <div className="agent-plan">
                  <h3>Agent Plan</h3>
                  {result.agentPlan.filters && result.agentPlan.filters.length > 0 && (
                    <div className="plan-section">
                      <p><strong>Filters:</strong></p>
                      <ul>
                        {result.agentPlan.filters.map((filter, idx) => (
                          <li key={idx}>
                            {filter.action || 'remove'} rows where <code>{filter.column} {filter.operator} {String(filter.value)}</code>
                            {filter.description ? ` – ${filter.description}` : ''}
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}
                  {result.agentPlan.column_positions && Object.keys(result.agentPlan.column_positions).length > 0 && (
                    <div className="plan-section">
                      <p><strong>Column order:</strong></p>
                      <ul>
                        {Object.entries(result.agentPlan.column_positions)
                          .sort(([, posA], [, posB]) => posA - posB)
                          .map(([col, pos]) => (
                            <li key={col}>{col} → position {pos}</li>
                          ))}
                      </ul>
                    </div>
                  )}
                  {result.agentPlan.column_mapping && Object.keys(result.agentPlan.column_mapping).length > 0 && (
                    <div className="plan-section">
                      <p><strong>Renamed columns:</strong></p>
                      <ul>
                        {Object.entries(result.agentPlan.column_mapping).map(([source, target]) => (
                          <li key={source}>{source} → {target}</li>
                        ))}
                      </ul>
                    </div>
                  )}
                  {result.agentPlan.notes && result.agentPlan.notes.length > 0 && (
                    <div className="plan-section">
                      <p><strong>Agent notes:</strong></p>
                      <ul>
                        {result.agentPlan.notes.map((note, idx) => (
                          <li key={idx}>{note}</li>
                        ))}
                      </ul>
                    </div>
                  )}
                </div>
              )}
              {result.agentWarnings && result.agentWarnings.length > 0 && (
                <div className="agent-warnings">
                  <p><strong>Agent warnings:</strong></p>
                  <ul>
                    {result.agentWarnings.map((warning, idx) => (
                      <li key={idx}>⚠️ {warning}</li>
                    ))}
                  </ul>
                </div>
              )}
              {result.rowsInfo && (
                <div className="rows-info">
                  {result.rowsInfo.rows_removed !== null && (
                    <p>Rows removed: <strong>{result.rowsInfo.rows_removed}</strong></p>
                  )}
                  {result.rowsInfo.rows_remaining !== null && (
                    <p>Rows remaining: <strong>{result.rowsInfo.rows_remaining}</strong></p>
                  )}
                </div>
              )}
              {result.outputFile && (
                <button
                  onClick={() => handleDownload(result.outputFile)}
                  className="download-button"
                >
                  📥 Download Filtered File
                </button>
              )}
              {result.output && (
                <details className="output-details">
                  <summary>Processing Output</summary>
                  <pre className="output-text">{result.output}</pre>
                </details>
              )}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

export default App;

