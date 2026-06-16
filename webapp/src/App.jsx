import React, { useState, useEffect } from 'react';
import './App.css';

const BACKEND_URL = 'http://localhost:8000';

// Simple lightweight Markdown renderer component for React
const Markdown = ({ content }) => {
  if (!content) return null;
  const parts = content.split(/(```[\s\S]*?```)/g);
  return (
    <div className="theory-markdown-container">
      {parts.map((part, idx) => {
        if (part.startsWith('```')) {
          const lines = part.split('\n');
          const lang = lines[0].replace('```', '').trim();
          const code = lines.slice(1, -1).join('\n');
          return (
            <pre key={idx} className="code-block">
              <code className={`language-${lang}`}>{code}</code>
            </pre>
          );
        }
        
        const lines = part.split('\n');
        return lines.map((line, lIdx) => {
          let cleanLine = line;
          if (cleanLine.startsWith('### ')) {
            return <h3 key={`${idx}-${lIdx}`}>{cleanLine.replace('### ', '')}</h3>;
          }
          if (cleanLine.startsWith('## ')) {
            return <h2 key={`${idx}-${lIdx}`}>{cleanLine.replace('## ', '')}</h2>;
          }
          if (cleanLine.startsWith('# ')) {
            return <h1 key={`${idx}-${lIdx}`}>{cleanLine.replace('# ', '')}</h1>;
          }
          if (cleanLine.trim().startsWith('- ')) {
            return <li key={`${idx}-${lIdx}`}>{cleanLine.trim().replace('- ', '')}</li>;
          }
          if (cleanLine.trim() === '') {
            return <div key={`${idx}-${lIdx}`} style={{ height: '8px' }} />;
          }
          const inlineParts = cleanLine.split(/`([^`]+)`/g);
          if (inlineParts.length > 1) {
            return (
              <p key={`${idx}-${lIdx}`}>
                {inlineParts.map((sub, sIdx) => 
                  sIdx % 2 === 1 ? <code key={sIdx} className="inline-code">{sub}</code> : sub
                )}
              </p>
            );
          }
          return <p key={`${idx}-${lIdx}`}>{cleanLine}</p>;
        });
      })}
    </div>
  );
};

// Static visual example visualizer component
const TheoryVisualizer = ({ visualExample }) => {
  const [stepIndex, setStepIndex] = useState(0);
  
  if (!visualExample) return null;
  
  const steps = visualExample.steps || [];
  const array = visualExample.initial_state || [];
  const currentStep = steps[stepIndex] || {};
  
  return (
    <div className="visualizer-card glass-panel">
      <div className="vis-card-title">
        <span>⚙️ Practice Simulation Visualizer</span>
      </div>
      <div className="vis-step-info">
        {currentStep.description || 'Initial setup of visualization values.'}
      </div>
      <div className="vis-box-array">
        {array.map((val, idx) => {
          const isHighlight = currentStep.highlights && currentStep.highlights.includes(idx);
          
          const ptrs = [];
          if (currentStep.pointers) {
            for (const [name, valIdx] of Object.entries(currentStep.pointers)) {
              if (valIdx === idx) {
                ptrs.push(name);
              }
            }
          }
          
          return (
            <div 
              key={idx} 
              className={`vis-box-element ${isHighlight ? 'highlight' : ''}`}
            >
              {val}
              {ptrs.length > 0 && (
                <span className="vis-box-ptr">{ptrs.join(', ')}</span>
              )}
            </div>
          );
        })}
      </div>
      
      {steps.length > 0 && (
        <div className="vis-player-controls">
          <button 
            className="vis-player-btn"
            disabled={stepIndex === 0} 
            onClick={() => setStepIndex(prev => prev - 1)}
          >
            Prev
          </button>
          <span style={{ fontSize: '13px', color: '#a1a1aa' }}>
            Step {stepIndex + 1} / {steps.length}
          </span>
          <button 
            className="vis-player-btn"
            disabled={stepIndex === steps.length - 1} 
            onClick={() => setStepIndex(prev => prev + 1)}
          >
            Next
          </button>
        </div>
      )}
    </div>
  );
};

function App() {
  const [roadmap, setRoadmap] = useState([]);
  const [stats, setStats] = useState(null);
  const [selectedTopic, setSelectedTopic] = useState(null);
  const [theoryData, setTheoryData] = useState(null);
  const [quizData, setQuizData] = useState(null);
  const [quizAnswers, setQuizAnswers] = useState({});
  const [quizResult, setQuizResult] = useState(null);
  const [practiceProblems, setPracticeProblems] = useState([]);
  
  // RAG and Spaced Repetition Review queue state
  const [uploadFile, setUploadFile] = useState(null);
  const [ingestStatus, setIngestStatus] = useState('');
  const [dueCards, setDueCards] = useState([]);
  const [activeReviewCard, setActiveReviewCard] = useState(null);
  const [isReviewRevealed, setIsReviewRevealed] = useState(false);
  const [activeTab, setActiveTab] = useState('theory'); // 'theory', 'quiz', 'practice'

  useEffect(() => {
    fetchRoadmap();
    fetchStats();
    fetchDueCards();
  }, []);

  const fetchRoadmap = async () => {
    try {
      const resp = await fetch(`${BACKEND_URL}/api/v1/roadmap`);
      const data = await resp.json();
      setRoadmap(data.roadmap || []);
    } catch (e) {
      console.error('Failed to fetch roadmap:', e);
    }
  };

  const fetchStats = async () => {
    try {
      const resp = await fetch(`${BACKEND_URL}/api/v1/dashboard/stats`);
      const data = await resp.json();
      setStats(data);
    } catch (e) {
      console.error('Failed to fetch stats:', e);
    }
  };

  const fetchDueCards = async () => {
    try {
      const resp = await fetch(`${BACKEND_URL}/api/v1/spaced-repetition/due`);
      const data = await resp.json();
      setDueCards(data.due_cards || []);
      if (data.due_cards && data.due_cards.length > 0) {
        setActiveReviewCard(data.due_cards[0]);
      } else {
        setActiveReviewCard(null);
      }
    } catch (e) {
      console.error('Failed to fetch due cards:', e);
    }
  };

  const selectTopic = async (topic) => {
    setSelectedTopic(topic);
    setTheoryData(null);
    setQuizData(null);
    setQuizAnswers({});
    setQuizResult(null);
    setPracticeProblems([]);
    setActiveTab('theory');
    
    // Fetch Theory Content
    try {
      const theoryResp = await fetch(`${BACKEND_URL}/api/v1/topics/${topic.topic_slug}/theory`);
      if (theoryResp.ok) {
        const tData = await theoryResp.json();
        setTheoryData(tData);
      }
    } catch (e) {
      console.error('Error fetching theory content:', e);
    }

    // Fetch Practice Problems
    try {
      const practiceResp = await fetch(`${BACKEND_URL}/api/v1/topics/${topic.topic_slug}/practice-problems`);
      if (practiceResp.ok) {
        const pData = await practiceResp.json();
        setPracticeProblems(pData.problems || []);
      }
    } catch (e) {
      console.error('Error fetching practice problems:', e);
    }
  };

  const loadQuiz = async () => {
    if (!selectedTopic) return;
    try {
      const quizResp = await fetch(`${BACKEND_URL}/api/v1/topics/${selectedTopic.topic_slug}/quiz`);
      if (quizResp.ok) {
        const qData = await quizResp.json();
        setQuizData(qData);
        setQuizAnswers({});
        setQuizResult(null);
      }
    } catch (e) {
      console.error('Error loading quiz:', e);
    }
  };

  const handleSelectOption = (questionId, index) => {
    setQuizAnswers(prev => ({
      ...prev,
      [questionId]: index
    }));
  };

  const handleSubmitQuiz = async () => {
    if (!quizData) return;
    const answersPayload = Object.entries(quizAnswers).map(([qid, val]) => ({
      question_id: parseInt(qid),
      selected_index: val
    }));

    try {
      const resp = await fetch(`${BACKEND_URL}/api/v1/topics/${selectedTopic.topic_slug}/quiz/submit`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ answers: answersPayload })
      });
      if (resp.ok) {
        const result = await resp.json();
        setQuizResult(result);
        
        // Refresh progress tracking
        fetchRoadmap();
        fetchStats();
      }
    } catch (e) {
      console.error('Error submitting quiz:', e);
    }
  };

  const handleFileChange = (e) => {
    setUploadFile(e.target.files[0]);
  };

  const handleUploadDocument = async (e) => {
    e.preventDefault();
    if (!uploadFile) return;
    
    setIngestStatus('Uploading and parsing document chunks...');
    const formData = new FormData();
    formData.append('file', uploadFile);

    try {
      const resp = await fetch(`${BACKEND_URL}/api/v1/admin/ingest`, {
        method: 'POST',
        body: formData
      });
      const res = await resp.json();
      if (resp.ok) {
        setIngestStatus(`Success: ${res.message}`);
        setUploadFile(null);
        fetchStats();
      } else {
        setIngestStatus(`Error: ${res.detail || 'Could not ingest file.'}`);
      }
    } catch (err) {
      setIngestStatus(`Network error: ${err.message}`);
    }
  };

  const handleReviewRating = async (qualityScore) => {
    if (!activeReviewCard) return;
    
    try {
      const resp = await fetch(`${BACKEND_URL}/api/v1/spaced-repetition/review`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          card_id: activeReviewCard.card_id,
          quality_score: qualityScore
        })
      });
      
      if (resp.ok) {
        setIsReviewRevealed(false);
        fetchDueCards();
        fetchStats();
      }
    } catch (e) {
      console.error('Failed to submit card review:', e);
    }
  };

  return (
    <div className="app-container">
      {/* Side bar Dashboard metrics */}
      <div className="sidebar">
        <div className="stats-card glass-panel">
          <div className="brand-section">
            <span style={{ fontSize: '28px' }}>🌱</span>
            <h1 className="brand-title">ALS</h1>
          </div>
          <p style={{ fontSize: '12px', color: 'var(--text-muted)', marginBottom: '16px' }}>
            Algorithm Learning System
          </p>
          
          <div className="stat-group">
            <div className="stat-item">
              <span className="stat-label">Total Syllabus Topics:</span>
              <span className="stat-value">{stats?.total_topics ?? 20}</span>
            </div>
            <div className="stat-item">
              <span className="stat-label">Completed Units:</span>
              <span className="stat-value">{stats?.completed_topics ?? 0}</span>
            </div>
            <div className="stat-item">
              <span className="stat-label">Current Active Unit:</span>
              <span className="stat-value" style={{ color: 'var(--color-primary)' }}>
                {stats?.current_topic ? stats.current_topic.replace('-', ' ').toUpperCase() : 'Big O'}
              </span>
            </div>
          </div>
        </div>

        {/* Spaced Repetition Due Card Deck */}
        <div className="stats-card glass-panel" style={{ marginTop: '0px' }}>
          <div className="srs-deck-title">
            <span>📚 Spaced Repetition Queue</span>
            {dueCards.length > 0 && (
              <span className="due-badge">{dueCards.length} DUE</span>
            )}
          </div>
          
          {activeReviewCard ? (
            <div className="srs-card-container">
              <span className={`srs-card-type srs-type-${activeReviewCard.card_type.toLowerCase()}`}>
                {activeReviewCard.card_type}
              </span>
              <h4 className="srs-card-title">{activeReviewCard.title}</h4>
              
              {!isReviewRevealed ? (
                <button 
                  className="btn-primary" 
                  style={{ width: '100%', padding: '8px 12px', fontSize: '12px' }}
                  onClick={() => setIsReviewRevealed(true)}
                >
                  Reveal Card Info
                </button>
              ) : (
                <div>
                  <p style={{ fontSize: '11px', color: 'var(--text-secondary)', marginBottom: '10px' }}>
                    Rate your retrieval quality (0-5 scale):
                  </p>
                  <div className="srs-rating-row">
                    {[0, 1, 2, 3, 4, 5].map((val) => (
                      <button 
                        key={val} 
                        className="srs-rate-btn" 
                        onClick={() => handleReviewRating(val)}
                        title={`${val === 0 ? 'Complete Blackout' : val === 5 ? 'Perfect Recall' : 'Review score ' + val}`}
                      >
                        {val}
                      </button>
                    ))}
                  </div>
                </div>
              )}
            </div>
          ) : (
            <p style={{ fontSize: '13px', color: 'var(--text-muted)', textAlign: 'center', padding: '16px 0' }}>
              ✓ All spaced cards are cleared!
            </p>
          )}
        </div>

        {/* Weaknesses suggestions */}
        {stats?.weak_topics && stats.weak_topics.length > 0 && (
          <div className="stats-card glass-panel" style={{ borderLeft: '4px solid var(--color-error)' }}>
            <h4 style={{ fontSize: '14px', color: 'var(--color-error)', marginBottom: '10px', display: 'flex', gap: '6px' }}>
              ⚠️ Focus Required
            </h4>
            {stats.weak_topics.map((t, idx) => (
              <div key={idx} style={{ fontSize: '12px', marginBottom: '8px' }}>
                <strong>{t.topic_name}:</strong>
                <p style={{ color: 'var(--text-secondary)', marginTop: '2px' }}>{t.reason}</p>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Main panel displays */}
      <div className="main-content">
        {!selectedTopic ? (
          <>
            {/* 1. Roadmap Node Timeline */}
            <div className="roadmap-header">
              <h2 style={{ fontSize: '28px', color: '#fff' }}>Algorithm roadmap</h2>
              <p className="roadmap-subtitle">
                Clear quizzes and log LeetCode practice sessions to unlock successive topics.
              </p>
            </div>

            <div className="roadmap-tree">
              {roadmap.map((item, idx) => {
                let statusClass = 'node-status-locked';
                if (item.theory_status === 'COMPLETED' && item.practice_status === 'COMPLETED') {
                  statusClass = 'node-status-completed';
                } else if (item.theory_status !== 'LOCKED') {
                  statusClass = 'node-status-unlocked';
                }

                return (
                  <div key={item.topic_slug} className="roadmap-node-container">
                    <div 
                      className={`roadmap-node-card glass-panel ${statusClass}`}
                      onClick={() => statusClass !== 'node-status-locked' && selectTopic(item)}
                    >
                      <div className="node-icon-wrapper">
                        {statusClass === 'node-status-completed' ? '✓' : 
                         statusClass === 'node-status-unlocked' ? '🌱' : '🔒'}
                      </div>
                      <div className="node-details">
                        <span className="node-seq">Unit {item.sequence_order}</span>
                        <h3 className="node-title">{item.name}</h3>
                        <p className="node-desc">
                          {statusClass === 'node-status-locked' 
                            ? 'Complete previous unit to unlock.' 
                            : statusClass === 'node-status-completed'
                            ? 'Practice and theory fully completed!'
                            : 'Study theory & submit practice questions.'}
                        </p>
                        
                        <span className={`node-progress-badge progress-badge-${statusClass.replace('node-status-', '')}`}>
                          {statusClass.replace('node-status-', '').toUpperCase()}
                        </span>
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>

            {/* 2. Admin Document upload ingestion section (RAG CLI replacement) */}
            <div className="stats-card glass-panel" style={{ marginTop: '20px' }}>
              <h3 style={{ fontSize: '16px', color: '#fff', marginBottom: '12px' }}>
                📂 Local RAG Document Ingestion
              </h3>
              <p style={{ fontSize: '13px', color: 'var(--text-secondary)', marginBottom: '16px', lineHeight: '1.5' }}>
                Upload textbooks or algorithm guides (.pdf, .txt, .md). The system will split the text into chunks and index them into SQLite FTS5 database to support AI query context expansion.
              </p>
              
              <form onSubmit={handleUploadDocument} style={{ display: 'flex', gap: '12px', alignItems: 'center' }}>
                <input 
                  type="file" 
                  accept=".pdf,.txt,.md" 
                  onChange={handleFileChange}
                  style={{ fontSize: '12px', color: '#fff' }}
                />
                <button 
                  type="submit" 
                  className="btn-primary" 
                  disabled={!uploadFile}
                  style={{ padding: '8px 16px', fontSize: '12px' }}
                >
                  Upload & Chunk
                </button>
              </form>
              
              {ingestStatus && (
                <div style={{ marginTop: '12px', fontSize: '12px', color: 'var(--color-primary)' }}>
                  {ingestStatus}
                </div>
              )}
            </div>
          </>
        ) : (
          /* Topic detail panel view */
          <div className="glass-panel detail-view animate-slide-up">
            <button className="detail-nav-back" onClick={() => { setSelectedTopic(null); fetchRoadmap(); }}>
              ← Return to Roadmap
            </button>
            
            <div className="detail-header">
              <div>
                <h2 style={{ fontSize: '26px', color: '#fff' }}>{selectedTopic.name}</h2>
                <p style={{ fontSize: '14px', color: 'var(--text-secondary)', marginTop: '4px' }}>
                  Progress Status: {selectedTopic.theory_status === 'COMPLETED' && selectedTopic.practice_status === 'COMPLETED' ? 'Completed' : 'Unlocked'}
                </p>
              </div>

              {/* Navigation within unit */}
              <div className="tab-bar">
                <button 
                  className={`tab-btn ${activeTab === 'theory' ? 'active' : ''}`}
                  onClick={() => setActiveTab('theory')}
                >
                  Theory Material
                </button>
                <button 
                  className={`tab-btn ${activeTab === 'quiz' ? 'active' : ''}`}
                  onClick={() => { setActiveTab('quiz'); loadQuiz(); }}
                >
                  Unit Quiz
                </button>
                <button 
                  className={`tab-btn ${activeTab === 'practice' ? 'active' : ''}`}
                  onClick={() => setActiveTab('practice')}
                  disabled={selectedTopic.practice_status === 'LOCKED' && !quizResult?.passed}
                >
                  Practice Problems
                </button>
              </div>
            </div>

            {/* Theory Material Tab content */}
            {activeTab === 'theory' && (
              <div>
                {theoryData ? (
                  <>
                    <Markdown content={theoryData.content_markdown} />
                    
                    {/* Visualizer player for example logic */}
                    {theoryData.visual_example && (
                      <TheoryVisualizer visualExample={theoryData.visual_example} />
                    )}
                  </>
                ) : (
                  <p style={{ color: 'var(--text-muted)' }}>Retrieving theory content...</p>
                )}
                
                <div style={{ marginTop: '24px', display: 'flex', justifyContent: 'flex-end' }}>
                  <button className="btn-primary" onClick={() => { setActiveTab('quiz'); loadQuiz(); }}>
                    Proceed to Quiz →
                  </button>
                </div>
              </div>
            )}

            {/* Unit Quiz Tab content */}
            {activeTab === 'quiz' && (
              <div className="quiz-section glass-panel">
                <h3 className="quiz-title">Unlock Practice Quiz</h3>
                
                {quizData ? (
                  <div>
                    <p className="quiz-progress-text">
                      Answer all questions correctly to unlock the coding practice challenges.
                    </p>
                    
                    {quizData.questions.map((q, idx) => (
                      <div key={q.question_id} className="quiz-question-card">
                        <div className="quiz-question-text">
                          {idx + 1}. {q.question_text}
                        </div>
                        
                        <div className="quiz-options-list">
                          {q.options.map((opt, optIdx) => {
                            const isSelected = quizAnswers[q.question_id] === optIdx;
                            return (
                              <div 
                                key={optIdx} 
                                className={`quiz-option-item ${isSelected ? 'selected' : ''}`}
                                onClick={() => handleSelectOption(q.question_id, optIdx)}
                              >
                                <input 
                                  type="radio" 
                                  className="quiz-radio"
                                  checked={isSelected}
                                  onChange={() => {}}
                                />
                                <span style={{ fontSize: '13px' }}>{opt}</span>
                              </div>
                            );
                          })}
                        </div>

                        {/* If quiz has been submitted and reviewed */}
                        {quizResult && quizResult.details && (
                          <div style={{ marginTop: '12px' }}>
                            {quizResult.details.find(d => d.question_id === q.question_id)?.correct ? (
                              <span style={{ color: 'var(--color-success)', fontSize: '13px', fontWeight: 'bold' }}>
                                ✓ Correct
                              </span>
                            ) : (
                              <div>
                                <span style={{ color: 'var(--color-error)', fontSize: '13px', fontWeight: 'bold' }}>
                                  ✗ Incorrect (Correct: {q.options[quizResult.details.find(d => d.question_id === q.question_id)?.correct_index]})
                                </span>
                                <p style={{ fontSize: '12px', color: 'var(--text-secondary)', marginTop: '4px' }}>
                                  {quizResult.details.find(d => d.question_id === q.question_id)?.explanation}
                                </p>
                              </div>
                            )}
                          </div>
                        )}
                      </div>
                    ))}
                    
                    {!quizResult ? (
                      <button 
                        className="btn-primary" 
                        onClick={handleSubmitQuiz}
                        disabled={Object.keys(quizAnswers).length < quizData.questions.length}
                      >
                        Submit Answers
                      </button>
                    ) : (
                      <div>
                        <div 
                          className="vis-step-info" 
                          style={{ borderLeftColor: quizResult.passed ? 'var(--color-success)' : 'var(--color-error)' }}
                        >
                          <strong>{quizResult.message}</strong>
                        </div>
                        
                        <div style={{ display: 'flex', gap: '12px', marginTop: '16px' }}>
                          <button className="btn-secondary" onClick={loadQuiz}>
                            Retake Quiz
                          </button>
                          {quizResult.passed && (
                            <button className="btn-primary" onClick={() => setActiveTab('practice')}>
                              Proceed to Practice Problems →
                            </button>
                          )}
                        </div>
                      </div>
                    )}
                  </div>
                ) : (
                  <p style={{ color: 'var(--text-muted)' }}>Retrieving quiz details...</p>
                )}
              </div>
            )}

            {/* Practice Problems Tab content */}
            {activeTab === 'practice' && (
              <div className="practice-problems-section glass-panel">
                <h3 style={{ fontSize: '18px', color: '#fff' }}>LeetCode & NeetCode Exercises</h3>
                <p style={{ fontSize: '13px', color: 'var(--text-secondary)', marginTop: '4px', lineHeight: '1.5' }}>
                  Solve the challenges mapped to this topic. To log a solution, open the link, write the algorithm code, and use the browser extension helper. 100% completion unlocks the next roadmap section automatically.
                </p>
                
                <div className="practice-list">
                  {practiceProblems.length > 0 ? (
                    practiceProblems.map((problem) => (
                      <div key={problem.slug} className="practice-item">
                        <div className="practice-info">
                          <span className="practice-status-indicator">
                            {problem.solved ? '✅' : '⏳'}
                          </span>
                          <div>
                            <a 
                              href={problem.url} 
                              target="_blank" 
                              rel="noreferrer" 
                              className="practice-title-link"
                            >
                              {problem.title}
                            </a>
                            <div style={{ display: 'flex', gap: '6px', alignItems: 'center', marginTop: '4px' }}>
                              <span className="difficulty-badge" style={{ fontSize: '9px', background: 'rgba(255,255,255,0.05)', color: 'var(--text-muted)' }}>
                                {problem.platform}
                              </span>
                              <span className={`difficulty-badge diff-${problem.difficulty}`}>
                                {problem.difficulty}
                              </span>
                            </div>
                          </div>
                        </div>
                        
                        <div>
                          <span style={{ fontSize: '12px', fontWeight: 'bold', color: problem.solved ? 'var(--color-success)' : 'var(--color-warning)' }}>
                            {problem.solved ? 'SOLVED' : 'INCOMPLETE'}
                          </span>
                        </div>
                      </div>
                    ))
                  ) : (
                    <p style={{ color: 'var(--text-muted)' }}>No practice problems are defined for this topic.</p>
                  )}
                </div>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

export default App;
