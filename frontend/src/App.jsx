import React, { useEffect, useRef, useState } from 'react';

const suggestions = [
    "Summarize my documents.",
    "What are the main topics in these documents?",
    "What is the capital of Japan?",
];

function App() {
    const [question, setQuestion] = useState('');
    const [mode, setMode] = useState('auto');
    const [messages, setMessages] = useState([]);
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState('');
    const [documents, setDocuments] = useState([]);
    const [documentsLoading, setDocumentsLoading] = useState(true);
    const [documentBusy, setDocumentBusy] = useState(false);
    const [documentError, setDocumentError] = useState('');
    const fileInput = useRef(null);
    const [connection, setConnection] = useState('Checking backend');
    const bottom = useRef(null);
    const input = useRef(null);

    const readResponse = async (response) => {
        const result = await response.json();
        if (!response.ok) {
            throw new Error(typeof result.detail === 'string' ? result.detail : 'The request failed. Please try again.');
        }
        return result;
    };

    const refreshDocuments = async (signal) => {
        const result = await readResponse(await fetch('/api/documents', { signal }));
        setDocuments(result.documents);
    };

    useEffect(() => {
        const controller = new AbortController();
        refreshDocuments(controller.signal)
            .catch(error => {
                if (error.name !== 'AbortError') setDocumentError('Could not load documents. Check the backend and refresh this page.');
            })
            .finally(() => {
                if (!controller.signal.aborted) setDocumentsLoading(false);
            });
        fetch('/api/health', { signal: controller.signal })
            .then(response => {
                if (!response.ok) throw new Error('Backend unavailable');
                return response.json();
            })
            .then(() => setConnection('Backend connected'))
            .catch(error => {
                if (error.name !== 'AbortError') setConnection('Start the backend to chat');
            });
        return () => controller.abort();
    }, []);

    useEffect(() => {
        bottom.current?.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    }, [messages, loading]);

    const uploadDocument = async (event) => {
        const file = event.target.files?.[0];
        if (!file || documentBusy || loading) return;
        if (!file.name.toLowerCase().endsWith('.pdf') || file.size > 10 * 1024 * 1024) {
            setDocumentError('Choose a PDF no larger than 10 MB.');
            event.target.value = '';
            return;
        }
        setDocumentBusy(true);
        setDocumentError('');
        try {
            const form = new FormData();
            form.append('file', file);
            await readResponse(await fetch('/api/documents', { method: 'POST', body: form }));
            await refreshDocuments();
            setConnection('Backend connected');
        } catch (error) {
            setDocumentError(error.message === 'Failed to fetch' ? 'Cannot reach the backend. Start it on port 8000.' : error.message);
        } finally {
            setDocumentBusy(false);
            if (fileInput.current) fileInput.current.value = '';
        }
    };

    const removeDocument = async (document) => {
        if (documentBusy || loading || !window.confirm(`Remove ${document.name} from the knowledge base?`)) return;
        setDocumentBusy(true);
        setDocumentError('');
        try {
            await readResponse(await fetch(`/api/documents/${encodeURIComponent(document.id)}`, { method: 'DELETE' }));
            await refreshDocuments();
        } catch (error) {
            setDocumentError(error.message === 'Failed to fetch' ? 'Cannot reach the backend. Please try again.' : error.message);
        } finally {
            setDocumentBusy(false);
        }
    };

    const askQuestion = async (event) => {
        event.preventDefault();
        const text = question.trim();
        if (!text || loading || documentBusy || documentsLoading || (mode === 'documents' && documents.length === 0)) return;

        setMessages(previous => [...previous, { role: 'user', text }]);
        setQuestion('');
        setError('');
        setLoading(true);

        try {
            const response = await fetch('/api/ask', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ question: text, mode }),
            });
            const result = await response.json();
            if (!response.ok) {
                throw new Error(typeof result.detail === 'string' ? result.detail : 'Could not answer. Please try again.');
            }
            if (typeof result.answer !== 'string' || !result.answer.trim()) {
                throw new Error('The model returned no answer. Please try again.');
            }
            setMessages(previous => [...previous, { role: 'assistant', text: result.answer }]);
            setConnection('Backend connected');
        } catch (error) {
            setError(error.message === 'Failed to fetch' ? 'Cannot reach the backend. Start it on port 8000 and try again.' : error.message);
            setQuestion(text);
        } finally {
            setLoading(false);
            input.current?.focus();
        }
    };

    return (
        <div className="app">
            <aside className="sidebar">
                <div className="brand"><span className="brand-icon" aria-hidden="true">H</span><div>Hareesh RAG<small>Your document assistant</small></div></div>
                <div className="section-title">KNOWLEDGE BASE <span>{documents.length}</span></div>
                <input ref={fileInput} className="sr-only" type="file" accept=".pdf,application/pdf" aria-label="Choose a PDF to upload" disabled={loading || documentBusy || documentsLoading} onChange={uploadDocument} />
                <button className="upload-button" disabled={loading || documentBusy || documentsLoading} onClick={() => fileInput.current?.click()}>+ Upload document</button>
                <p className="upload-note">PDF files · Up to 10 MB</p>
                {documentBusy && <p className="document-progress" role="status">Updating documents… Indexing a new PDF can take longer on first use.</p>}
                {documentError && <p className="error document-error" role="alert">{documentError}</p>}
                <div className="document-list">
                    {documentsLoading && <p className="empty-documents">Loading documents…</p>}
                    {!documentsLoading && documents.length === 0 && <p className="empty-documents">No documents yet. Upload a PDF for grounded answers, or ask a general question.</p>}
                    {documents.map(document => (
                        <div className="document-card" key={document.id}>
                            <span className="file-icon" aria-hidden="true">PDF</span>
                            <div className="document-info"><strong>{document.name}</strong><span>{document.status === 'ready' ? `Ready · ${document.chunks || 0} chunks` : 'Available · indexes on first question'}</span></div>
                            <button className="remove-document" aria-label={`Remove ${document.name}`} disabled={loading || documentBusy} onClick={() => removeDocument(document)}>Remove</button>
                        </div>
                    ))}
                </div>
                <p className="sidebar-note">Questions search the documents listed here. Removing a document removes its searchable content.</p>
                <div className="sidebar-footer"><span className="status-dot" aria-hidden="true"></span><span role="status">{connection}</span></div>
            </aside>

            <main className="main">
                <header className="header"><div><h1>Hareesh RAG Application</h1><p>Find answers in your documents.</p></div><button className="clear-button" disabled={loading || documentBusy || messages.length === 0} onClick={() => { setMessages([]); setError(''); setQuestion(''); }}>Clear chat</button></header>

                <div className="conversation" role="log" aria-label="Chat messages" aria-live="polite">
                    {messages.length === 0 && (
                        <div className="welcome"><div className="welcome-icon" aria-hidden="true">✦</div><span className="eyebrow">YOUR KNOWLEDGE, ONE QUESTION AWAY</span><h2>What would you like to know?</h2><p>{documents.length ? 'Ask a question about your documents.' : 'Ask a general question, or upload a PDF for grounded answers.'}<br />I'll help you find the answer.</p><div className="suggestions">{suggestions.map(text => <button key={text} disabled={loading || documentBusy || documentsLoading || (mode === 'documents' && documents.length === 0)} onClick={() => { setQuestion(text); input.current?.focus(); }}>{text}<span aria-hidden="true">↗</span></button>)}</div></div>
                    )}
                    {messages.map((message, index) => <article className={`message ${message.role}`} key={index}><div className="avatar" aria-hidden="true">{message.role === 'user' ? 'You' : 'H'}</div><div className="message-body"><strong>{message.role === 'user' ? 'You' : 'Hareesh RAG'}</strong><p>{message.text}</p></div></article>)}
                    {loading && <div className="loading-message" role="status"><span className="spinner" aria-hidden="true"></span>Searching your documents… First use may take longer while local models load.</div>}
                    <div ref={bottom}></div>
                </div>

                <div className="composer-area">
                    {error && <p className="error" role="alert">{error}</p>}
                    <div className="answer-mode">
                        <label htmlFor="answer-mode">Answer source</label>
                        <select id="answer-mode" value={mode} disabled={loading || documentBusy} onChange={event => setMode(event.target.value)}>
                            <option value="auto">Auto</option>
                            <option value="documents">Documents only</option>
                            <option value="general">General knowledge</option>
                        </select>
                        <span>{mode === 'documents' ? 'Only your PDFs. No general-knowledge fallback.' : 'General knowledge uses the model, not live web search.'}</span>
                    </div>
                    <form className="composer" onSubmit={askQuestion}>
                        <label className="sr-only" htmlFor="question">Your question</label>
                        <textarea id="question" ref={input} value={question} maxLength={2000} rows={2} disabled={documentBusy || documentsLoading} placeholder="Ask something about your documents…" onChange={event => setQuestion(event.target.value)} onKeyDown={event => { if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) { event.preventDefault(); event.currentTarget.form.requestSubmit(); } }} />
                        <button className="send-button" type="submit" disabled={loading || documentBusy || documentsLoading || (mode === 'documents' && documents.length === 0) || !question.trim()} aria-label="Send question">{loading ? '…' : '↑'}</button>
                    </form>
                    <p className="composer-note">Enter to send · Shift + Enter for a new line · Each question is answered independently.</p>
                </div>
            </main>
        </div>
    );
}

export default App;
