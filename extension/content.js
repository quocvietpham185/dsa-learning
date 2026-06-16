// Content script for ALS Extension running on LeetCode/NeetCode.

(function() {
  console.log("ALS Content Script loaded.");

  // Inject Monaco Editor scraper script in page context
  const inlineScript = document.createElement("script");
  inlineScript.textContent = `
    window.addEventListener("message", (event) => {
      if (event.data && event.data.type === "ALS_REQUEST_CODE") {
        try {
          let code = "";
          if (window.monaco && window.monaco.editor) {
            const models = window.monaco.editor.getModels();
            if (models && models.length > 0) {
              code = models[0].getValue();
            }
          }
          window.postMessage({ type: "ALS_RESPONSE_CODE", code: code }, "*");
        } catch (e) {
          console.error("[ALS] Monaco extraction error:", e);
        }
      }
    });
  `;
  (document.head || document.documentElement).appendChild(inlineScript);

  // Helper: Extract problem details from URL
  function getProblemDetails() {
    const url = window.location.href;
    let slug = "";
    let platform = "";

    if (url.includes("leetcode.com")) {
      platform = "LEETCODE";
      const match = url.match(/problems\/([a-zA-Z0-9-]+)/);
      if (match) slug = match[1];
    } else if (url.includes("neetcode.io")) {
      platform = "NEETCODE";
      const match = url.match(/problems\/([a-zA-Z0-9-]+)/);
      if (match) slug = match[1];
    }
    return { slug, platform };
  }

  // Get Backend URL from storage
  function getBackendUrl() {
    return new Promise((resolve) => {
      chrome.storage.local.get(["backendUrl"], (result) => {
        resolve(result.backendUrl || "http://localhost:8000");
      });
    });
  }

  // Scrape code from Monaco Editor via page postMessage
  function getCodeFromMonaco() {
    return new Promise((resolve) => {
      const handleResponse = (event) => {
        if (event.data && event.data.type === "ALS_RESPONSE_CODE") {
          window.removeEventListener("message", handleResponse);
          resolve(event.data.code);
        }
      };
      window.addEventListener("message", handleResponse);
      window.postMessage({ type: "ALS_REQUEST_CODE" }, "*");
      
      setTimeout(() => {
        window.removeEventListener("message", handleResponse);
        resolve("");
      }, 1000);
    });
  }

  // Initialize page processing
  let checkAttempts = 0;
  function init() {
    const { slug, platform } = getProblemDetails();
    if (!slug) {
      // Try again shortly if the page is still loading
      if (checkAttempts++ < 10) {
        setTimeout(init, 1000);
      }
      return;
    }
    console.log(`[ALS] Found active problem: ${slug} on ${platform}`);
    checkProblemStatus(slug, platform);
  }

  // Contact backend to check unlock status
  async function checkProblemStatus(slug, platform) {
    const backendUrl = await getBackendUrl();
    try {
      const resp = await fetch(`${backendUrl}/api/v1/practice/check-status?slug=${slug}&platform=${platform}`);
      if (resp.status === 403) {
        showLockedOverlay(slug);
        return;
      }
      if (!resp.ok) {
        console.warn("[ALS] Backend returned error status:", resp.status);
        return;
      }
      const data = await resp.json();
      if (!data.is_unlocked) {
        showLockedOverlay(slug);
      } else {
        createALSWidget(slug, data);
      }
    } catch (e) {
      console.warn("[ALS] Could not connect to backend, running in passive mode:", e);
      // Run passive widget so the user can still trigger AI if they have local server issues
      createALSWidget(slug, { is_unlocked: true, recall_theory_markdown: "Backend connection offline. Theory not available." });
    }
  }

  // Show a overlay blocking input if locked
  function showLockedOverlay(slug) {
    const overlay = document.createElement("div");
    overlay.id = "als-locked-overlay";
    overlay.style.cssText = `
      position: fixed;
      top: 0;
      left: 0;
      width: 100vw;
      height: 100vh;
      background: rgba(10, 10, 12, 0.92);
      backdrop-filter: blur(8px);
      z-index: 99999;
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      color: #ffffff;
      font-family: system-ui, -apple-system, sans-serif;
      padding: 20px;
      text-align: center;
    `;
    overlay.innerHTML = `
      <div style="font-size: 64px; margin-bottom: 20px; filter: drop-shadow(0 0 10px rgba(239, 68, 68, 0.4));">🔒</div>
      <h1 style="font-size: 28px; margin-bottom: 10px; font-weight: 700; color: #ef4444;">Topic is Locked!</h1>
      <p style="font-size: 16px; color: #a1a1aa; max-width: 450px; line-height: 1.6; margin-bottom: 24px;">
        Practice problems for this topic are currently locked. You must complete the Theory and Quiz sections on the web dashboard to unlock this practice challenge.
      </p>
      <div style="display: flex; gap: 12px;">
        <button id="als-close-overlay-btn" style="background: rgba(255,255,255,0.1); border: 1px solid rgba(255,255,255,0.2); color: white; padding: 10px 20px; border-radius: 8px; cursor: pointer;">Ignore & Bypass</button>
        <a href="http://localhost:5173" target="_blank" style="background: linear-gradient(135deg, #ef4444, #ec4899); border: none; color: white; padding: 10px 24px; border-radius: 8px; font-weight: 600; text-decoration: none; box-shadow: 0 4px 12px rgba(239,68,68,0.3);">Go to Web App Dashboard</a>
      </div>
    `;
    document.body.appendChild(overlay);

    overlay.querySelector("#als-close-overlay-btn").addEventListener("click", () => {
      overlay.remove();
    });
  }

  // Create the main floating widget
  function createALSWidget(slug, problemInfo) {
    if (document.getElementById("als-widget-root")) return;

    const widgetContainer = document.createElement("div");
    widgetContainer.id = "als-widget-root";
    document.body.appendChild(widgetContainer);

    const shadow = widgetContainer.attachShadow({ mode: "open" });

    // CSS Styling
    const style = document.createElement("style");
    style.textContent = `
      :host {
        font-family: system-ui, -apple-system, sans-serif;
        color: #e4e4e7;
      }
      .floating-badge {
        position: fixed;
        bottom: 20px;
        right: 20px;
        z-index: 999999;
        background: linear-gradient(135deg, #6366f1, #a855f7);
        border: 1px solid rgba(255, 255, 255, 0.2);
        color: #ffffff;
        padding: 12px 18px;
        border-radius: 50px;
        font-weight: 600;
        cursor: pointer;
        box-shadow: 0 8px 32px rgba(99, 102, 241, 0.4);
        display: flex;
        align-items: center;
        gap: 8px;
        transition: transform 0.3s ease, box-shadow 0.3s ease;
      }
      .floating-badge:hover {
        transform: translateY(-2px) scale(1.05);
        box-shadow: 0 12px 40px rgba(99, 102, 241, 0.6);
      }
      .badge-logo {
        font-size: 18px;
      }

      .drawer {
        position: fixed;
        top: 0;
        right: -420px;
        width: 380px;
        height: 100vh;
        background: rgba(18, 18, 22, 0.95);
        backdrop-filter: blur(16px);
        border-left: 1px solid rgba(255, 255, 255, 0.08);
        box-shadow: -10px 0 40px rgba(0, 0, 0, 0.5);
        z-index: 999998;
        transition: right 0.4s cubic-bezier(0.16, 1, 0.3, 1);
        display: flex;
        flex-direction: column;
        padding: 24px;
        box-sizing: border-box;
      }
      .drawer.open {
        right: 0;
      }

      .drawer-header {
        display: flex;
        justify-content: space-between;
        align-items: center;
        margin-bottom: 20px;
        border-bottom: 1px solid rgba(255, 255, 255, 0.08);
        padding-bottom: 12px;
      }
      .drawer-title {
        font-size: 20px;
        font-weight: 700;
        background: linear-gradient(to right, #a5b4fc, #e9d5ff);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
      }
      .close-btn {
        background: none;
        border: none;
        color: #a1a1aa;
        font-size: 20px;
        cursor: pointer;
        transition: color 0.2s;
      }
      .close-btn:hover {
        color: #ffffff;
      }

      .tab-bar {
        display: flex;
        gap: 6px;
        background: rgba(255, 255, 255, 0.04);
        padding: 4px;
        border-radius: 8px;
        margin-bottom: 18px;
      }
      .tab-btn {
        flex: 1;
        background: none;
        border: none;
        color: #a1a1aa;
        padding: 8px;
        border-radius: 6px;
        cursor: pointer;
        font-size: 13px;
        font-weight: 500;
        transition: background 0.2s, color 0.2s;
      }
      .tab-btn.active {
        background: rgba(255, 255, 255, 0.08);
        color: #ffffff;
        box-shadow: 0 2px 4px rgba(0, 0, 0, 0.2);
      }

      .tab-content {
        flex: 1;
        overflow-y: auto;
        display: none;
        padding-right: 4px;
      }
      .tab-content.active {
        display: flex;
        flex-direction: column;
      }

      /* Scrollbar */
      .tab-content::-webkit-scrollbar {
        width: 6px;
      }
      .tab-content::-webkit-scrollbar-track {
        background: transparent;
      }
      .tab-content::-webkit-scrollbar-thumb {
        background: rgba(255, 255, 255, 0.1);
        border-radius: 10px;
      }

      /* Theory Tab */
      .theory-markdown {
        line-height: 1.6;
        font-size: 14px;
      }
      .theory-markdown h1, .theory-markdown h2, .theory-markdown h3 {
        color: #ffffff;
        margin-top: 16px;
        margin-bottom: 8px;
      }
      .theory-markdown h1 { font-size: 18px; border-bottom: 1px solid rgba(255,255,255,0.08); padding-bottom: 6px; }
      .theory-markdown h2 { font-size: 15px; }
      .theory-markdown h3 { font-size: 14px; }
      .theory-markdown pre.code-block {
        background: #18181b;
        padding: 12px;
        border-radius: 8px;
        overflow-x: auto;
        border: 1px solid rgba(255,255,255,0.05);
      }
      .theory-markdown code.inline-code {
        background: rgba(255, 255, 255, 0.08);
        padding: 2px 6px;
        border-radius: 4px;
        font-family: monospace;
        font-size: 12px;
      }
      .theory-markdown ul {
        padding-left: 20px;
        margin-bottom: 12px;
      }

      /* Actions */
      .action-btn {
        background: linear-gradient(135deg, #4f46e5, #7c3aed);
        border: none;
        color: white;
        padding: 12px;
        border-radius: 8px;
        font-weight: 600;
        cursor: pointer;
        display: flex;
        align-items: center;
        justify-content: center;
        gap: 8px;
        transition: opacity 0.2s, transform 0.2s;
        margin-bottom: 14px;
      }
      .action-btn:hover {
        transform: translateY(-1px);
        opacity: 0.95;
      }
      .action-btn:active {
        transform: translateY(1px);
      }

      .btn-secondary {
        background: rgba(255, 255, 255, 0.08);
        border: 1px solid rgba(255,255,255,0.05);
        color: #e4e4e7;
      }

      .status-text {
        font-size: 12px;
        color: #a1a1aa;
        text-align: center;
        margin-top: -6px;
        margin-bottom: 12px;
      }

      .output-area {
        background: #09090b;
        border: 1px solid rgba(255, 255, 255, 0.08);
        border-radius: 8px;
        padding: 16px;
        font-size: 13px;
        line-height: 1.5;
        flex: 1;
        overflow-y: auto;
        min-height: 200px;
      }

      /* Visualizer elements */
      .vis-input {
        background: #18181b;
        border: 1px solid rgba(255, 255, 255, 0.1);
        border-radius: 6px;
        color: white;
        padding: 8px 12px;
        font-family: monospace;
        margin-bottom: 12px;
        font-size: 12px;
      }
      .vis-step-desc {
        font-weight: 500;
        margin-bottom: 12px;
        color: #a78bfa;
      }
      .vis-array-container {
        display: flex;
        flex-wrap: wrap;
        gap: 12px;
        justify-content: center;
        margin-top: 20px;
        margin-bottom: 20px;
      }
      .vis-array-element {
        position: relative;
        width: 44px;
        height: 44px;
        background: #27272a;
        border: 1px solid rgba(255, 255, 255, 0.1);
        border-radius: 6px;
        display: flex;
        align-items: center;
        justify-content: center;
        font-weight: 700;
        font-size: 16px;
        color: white;
      }
      .vis-array-element.vis-highlight {
        border-color: #f59e0b;
        background: rgba(245, 158, 11, 0.15);
        box-shadow: 0 0 10px rgba(245, 158, 11, 0.3);
      }
      .vis-pointer-badge {
        position: absolute;
        bottom: -20px;
        left: 50%;
        transform: translateX(-50%);
        font-size: 10px;
        background: #7c3aed;
        color: white;
        padding: 1px 4px;
        border-radius: 3px;
        white-space: nowrap;
      }
      .vis-controls {
        display: flex;
        gap: 8px;
        margin-top: auto;
        padding-top: 12px;
      }
      .vis-ctrl-btn {
        flex: 1;
        background: rgba(255, 255, 255, 0.08);
        border: 1px solid rgba(255, 255, 255, 0.05);
        color: white;
        padding: 8px;
        border-radius: 6px;
        cursor: pointer;
        font-size: 12px;
      }
      .vis-ctrl-btn:hover {
        background: rgba(255, 255, 255, 0.12);
      }
      .vis-ctrl-btn:disabled {
        opacity: 0.4;
        cursor: not-allowed;
      }
    `;
    shadow.appendChild(style);

    // HTML Structure
    const layout = document.createElement("div");
    layout.innerHTML = `
      <div class="floating-badge" id="als-badge">
        <span class="badge-logo">🌱</span>
        <span>ALS Theory Recall</span>
      </div>

      <div class="drawer" id="als-drawer">
        <div class="drawer-header">
          <div class="drawer-title">ALS Assistant</div>
          <button class="close-btn" id="als-close-btn">&times;</button>
        </div>

        <div class="tab-bar">
          <button class="tab-btn active" data-tab="theory">Recall Theory</button>
          <button class="tab-btn" data-tab="ai">Ask AI Coach</button>
          <button class="tab-btn" data-tab="visualize">Visualize</button>
        </div>

        <!-- Theory Tab -->
        <div class="tab-content active" id="tab-theory">
          <div class="theory-markdown" id="theory-content"></div>
        </div>

        <!-- AI Explain Tab -->
        <div class="tab-content" id="tab-ai">
          <button class="action-btn" id="btn-explain-code">Explain My Code 🧠</button>
          <div class="status-text" id="ai-status">Ready to analyze code</div>
          <div class="output-area" id="ai-output">
            Click 'Explain My Code' to analyze your editor submission.
          </div>
        </div>

        <!-- Visualize Tab -->
        <div class="tab-content" id="tab-visualize">
          <label style="font-size: 12px; font-weight: 500; margin-bottom: 6px; display: block; color: #a1a1aa;">Custom Test Case Input:</label>
          <input type="text" class="vis-input" id="vis-input-case" value="[2, 7, 11, 15], target = 9">
          
          <button class="action-btn btn-secondary" id="btn-visualize-code">Generate Trace Steps 🔍</button>
          <div class="status-text" id="vis-status">Ready to visualize</div>
          <div class="output-area" id="visualizer-output">
            Input a test case and click 'Generate Trace Steps' to render step-by-step pointers animation.
          </div>
          
          <div class="vis-controls" id="vis-controls" style="display: none;">
            <button class="vis-ctrl-btn" id="vis-btn-prev" disabled>Prev</button>
            <span id="vis-step-label" style="align-self: center; font-size: 12px; color: #a1a1aa;">Step 0/0</span>
            <button class="vis-ctrl-btn" id="vis-btn-next" disabled>Next</button>
          </div>
        </div>
      </div>
    `;
    shadow.appendChild(layout);

    // Setup interactive events
    const badge = shadow.getElementById("als-badge");
    const drawer = shadow.getElementById("als-drawer");
    const closeBtn = shadow.getElementById("als-close-btn");

    badge.addEventListener("click", () => {
      drawer.classList.add("open");
      badge.style.display = "none";
    });

    closeBtn.addEventListener("click", () => {
      drawer.classList.remove("open");
      badge.style.display = "flex";
    });

    // Populate Theory
    const theoryContentEl = shadow.getElementById("theory-content");
    theoryContentEl.innerHTML = renderMarkdown(problemInfo.recall_theory_markdown || "# Theory not loaded.");

    // Tab Switching
    const tabBtns = shadow.querySelectorAll(".tab-btn");
    const tabContents = shadow.querySelectorAll(".tab-content");
    tabBtns.forEach(btn => {
      btn.addEventListener("click", () => {
        tabBtns.forEach(b => b.classList.remove("active"));
        tabContents.forEach(c => c.classList.remove("active"));
        
        btn.classList.add("active");
        shadow.getElementById(`tab-${btn.dataset.tab}`).classList.add("active");
      });
    });

    // AI Explain Button Handler
    const btnExplain = shadow.getElementById("btn-explain-code");
    const aiOutput = shadow.getElementById("ai-output");
    const aiStatus = shadow.getElementById("ai-status");

    btnExplain.addEventListener("click", async () => {
      aiStatus.textContent = "Extracting code from Monaco...";
      const code = await getCodeFromMonaco();
      if (!code) {
        aiStatus.textContent = "Error";
        aiOutput.textContent = "Could not find code in Monaco editor. Make sure your editor is visible and contains code.";
        return;
      }

      aiStatus.textContent = "Fetching AI Explanation (sequential fallback)...";
      aiOutput.textContent = "Streaming analysis...";
      
      const backendUrl = await getBackendUrl();
      try {
        const response = await fetch(`${backendUrl}/api/v1/ai/explain`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            problem_slug: slug,
            submitted_code: code,
            status: "ATTEMPTING"
          })
        });

        if (!response.ok) {
          throw new Error(`Server returned ${response.status}`);
        }

        const data = await response.json();
        aiStatus.textContent = `Success (${data.cache_hit ? "Cache Hit" : "Fresh Generation"})`;
        
        const explanationHtml = renderMarkdown(data.explanation_markdown) + 
          `<hr style="border:0; border-top: 1px solid rgba(255,255,255,0.08); margin: 16px 0;">` +
          `<p style="color: #a78bfa; font-size:12px;">Complexity analysis: time <strong>${data.time_complexity}</strong>, space <strong>${data.space_complexity}</strong></p>`;
        
        aiOutput.innerHTML = explanationHtml;
      } catch (e) {
        aiStatus.textContent = "Error calling AI Router";
        aiOutput.textContent = `Failed to get explanation: ${e.message}. Ensure backend is running and keys/mock rules are set.`;
      }
    });

    // AI Visualize Button Handler
    const btnVisualize = shadow.getElementById("btn-visualize-code");
    const visOutput = shadow.getElementById("visualizer-output");
    const visStatus = shadow.getElementById("vis-status");
    const visInputCase = shadow.getElementById("vis-input-case");
    const visControls = shadow.getElementById("vis-controls");
    const btnPrev = shadow.getElementById("vis-btn-prev");
    const btnNext = shadow.getElementById("vis-btn-next");
    const stepLabel = shadow.getElementById("vis-step-label");

    let visualizationSteps = [];
    let currentStepIndex = 0;

    btnVisualize.addEventListener("click", async () => {
      visStatus.textContent = "Extracting code...";
      const code = await getCodeFromMonaco();
      if (!code) {
        visStatus.textContent = "Error";
        visOutput.textContent = "Could not locate Monaco Editor code.";
        return;
      }

      visStatus.textContent = "Calling AI Visualize Router...";
      visOutput.textContent = "Simulating execution steps...";
      visControls.style.display = "none";
      visualizationSteps = [];

      const backendUrl = await getBackendUrl();
      try {
        const response = await fetch(`${backendUrl}/api/v1/ai/visualize`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            problem_slug: slug,
            submitted_code: code,
            test_case_input: visInputCase.value
          })
        });

        if (!response.ok) {
          throw new Error(`Server returned ${response.status}`);
        }

        const data = await response.json();
        visStatus.textContent = "Trace generated successfully.";
        visualizationSteps = data.steps || [];
        currentStepIndex = 0;

        if (visualizationSteps.length > 0) {
          visControls.style.style = "flex";
          visControls.style.display = "flex";
          renderStep();
        } else {
          visOutput.textContent = "No visualization steps were generated by the model.";
        }
      } catch (e) {
        visStatus.textContent = "Visualizer Error";
        visOutput.textContent = `Could not generate visualization: ${e.message}`;
      }
    });

    function renderStep() {
      if (!visualizationSteps || visualizationSteps.length === 0) return;
      const step = visualizationSteps[currentStepIndex];
      
      // Render visualization content
      visOutput.innerHTML = "";
      
      const stepDesc = document.createElement("div");
      stepDesc.className = "vis-step-desc";
      stepDesc.textContent = `Step ${step.step_index + 1}: ${step.description}`;
      visOutput.appendChild(stepDesc);
      
      const state = step.structure_state;
      if (state && state.array && Array.isArray(state.array)) {
        const arrayContainer = document.createElement("div");
        arrayContainer.className = "vis-array-container";
        
        state.array.forEach((val, idx) => {
          const elementNode = document.createElement("div");
          elementNode.className = "vis-array-element";
          elementNode.textContent = val;
          
          if (state.highlights && state.highlights.includes(idx)) {
            elementNode.classList.add("vis-highlight");
          }
          
          if (state.pointers) {
            const ptrLabels = [];
            for (const [ptrName, indices] of Object.entries(state.pointers)) {
              if (Array.isArray(indices) && indices.includes(idx)) {
                ptrLabels.push(ptrName);
              }
            }
            if (ptrLabels.length > 0) {
              const ptrBadge = document.createElement("div");
              ptrBadge.className = "vis-pointer-badge";
              ptrBadge.textContent = ptrLabels.join(", ");
              elementNode.appendChild(ptrBadge);
            }
          }
          arrayContainer.appendChild(elementNode);
        });
        visOutput.appendChild(arrayContainer);
      }

      // Render Variables dictionary
      if (step.variables && Object.keys(step.variables).length > 0) {
        const varBox = document.createElement("div");
        varBox.style.cssText = "background: #18181b; padding: 10px; border-radius: 6px; border: 1px solid rgba(255,255,255,0.05); font-family: monospace; font-size:11px; margin-top:10px;";
        varBox.innerHTML = `<strong>Variables:</strong><br>${JSON.stringify(step.variables, null, 2).replace(/\n/g, "<br>").replace(/ /g, "&nbsp;")}`;
        visOutput.appendChild(varBox);
      }

      // Update Controls
      stepLabel.textContent = `Step ${currentStepIndex + 1}/${visualizationSteps.length}`;
      btnPrev.disabled = currentStepIndex === 0;
      btnNext.disabled = currentStepIndex === visualizationSteps.length - 1;
    }

    btnPrev.addEventListener("click", () => {
      if (currentStepIndex > 0) {
        currentStepIndex--;
        renderStep();
      }
    });

    btnNext.addEventListener("click", () => {
      if (currentStepIndex < visualizationSteps.length - 1) {
        currentStepIndex++;
        renderStep();
      }
    });
  }

  // Helper: Markdown parser
  function renderMarkdown(md) {
    if (!md) return "";
    let html = md;
    
    // Code blocks
    html = html.replace(/```(python|javascript|json|html|css)?\n([\s\S]*?)```/g, (match, lang, code) => {
      return `<pre class="code-block"><code class="language-${lang || ''}">${escapeHTML(code.trim())}</code></pre>`;
    });
    // Inline code
    html = html.replace(/`([^`]+)`/g, '<code class="inline-code">$1</code>');
    // Headers
    html = html.replace(/^### (.*$)/gim, '<h3>$1</h3>');
    html = html.replace(/^## (.*$)/gim, '<h2>$1</h2>');
    html = html.replace(/^# (.*$)/gim, '<h1>$1</h1>');
    // Bullet points
    html = html.replace(/^\s*-\s+(.*$)/gim, '<li>$1</li>');
    html = html.replace(/(<li>.*<\/li>)/gs, '<ul>$1</ul>');
    // Bold
    html = html.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
    // Newlines
    html = html.replace(/\n/g, '<br>');
    return html;
  }

  function escapeHTML(str) {
    return str.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  }

  // --- SUBMISSION HOOK & POLLING ---
  document.addEventListener("click", async (e) => {
    const btn = e.target.closest("button");
    if (!btn) return;
    
    // Look for standard Submit selectors on LeetCode/NeetCode
    const isSubmit = btn.getAttribute("data-cy") === "submit-code-btn" || 
                     btn.textContent.trim() === "Submit" || 
                     btn.querySelector("span")?.textContent.trim() === "Submit";
    
    if (isSubmit) {
      console.log("[ALS] Submit button detected, scraping code and polling result...");
      const code = await getCodeFromMonaco();
      startSubmissionPolling(code);
    }
  });

  function startSubmissionPolling(code) {
    let attempts = 0;
    const maxAttempts = 30; // poll for 30s max
    const interval = setInterval(async () => {
      attempts++;
      if (attempts > maxAttempts) {
        clearInterval(interval);
        console.warn("[ALS] Polling submission result timed out.");
        return;
      }

      let status = null;
      let statusText = "";

      // 1. Selectors for LeetCode result
      const leetcodeStatusEl = document.querySelector('[data-e2e-locator="submission-result"]') || 
                               document.querySelector('.status__1cll') || 
                               document.querySelector('[data-cy="submission-result-status"]');
      
      if (leetcodeStatusEl) {
        statusText = leetcodeStatusEl.textContent.trim();
      }

      // 2. Selectors for NeetCode result
      if (!statusText) {
        const neetcodeSuccess = document.querySelector('.text-green-500') || document.querySelector('.text-success');
        if (neetcodeSuccess && (neetcodeSuccess.textContent.includes("Correct") || neetcodeSuccess.textContent.includes("Success"))) {
          statusText = "Accepted";
        } else {
          const neetcodeFail = document.querySelector('.text-red-500') || document.querySelector('.text-danger');
          if (neetcodeFail && (neetcodeFail.textContent.includes("Incorrect") || neetcodeFail.textContent.includes("Failed"))) {
            statusText = "Wrong Answer";
          }
        }
      }

      // 3. Fallback: Search the DOM for key terms
      if (!statusText) {
        const els = Array.from(document.querySelectorAll('span, div, h3, h4, p'));
        for (const el of els) {
          const txt = el.textContent.trim();
          if (txt === "Accepted" || txt === "Success") {
            statusText = "Accepted";
            break;
          } else if (txt === "Wrong Answer" || txt === "Time Limit Exceeded" || txt === "Runtime Error" || txt === "Compile Error" || txt === "Memory Limit Exceeded") {
            statusText = txt;
            break;
          }
        }
      }

      if (statusText) {
        if (statusText.toLowerCase().includes("accepted") || statusText.toLowerCase().includes("success")) {
          status = "SOLVED";
        } else if (statusText.toLowerCase().includes("wrong") || 
                   statusText.toLowerCase().includes("limit") || 
                   statusText.toLowerCase().includes("error") ||
                   statusText.toLowerCase().includes("fail")) {
          status = "FAILED";
        }
      }

      if (status) {
        clearInterval(interval);
        console.log(`[ALS] Submission result resolved: ${status} (${statusText})`);
        await logSubmissionToBackend(status, code);
      }
    }, 1000);
  }

  async function logSubmissionToBackend(status, code) {
    const { slug } = getProblemDetails();
    if (!slug) return;

    const backendUrl = await getBackendUrl();
    try {
      const resp = await fetch(`${backendUrl}/api/v1/practice/session`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          problem_slug: slug,
          status: status,
          submitted_code: code,
          language: "python"
        })
      });

      if (!resp.ok) {
        console.warn("[ALS] Failed to log session to backend. Status:", resp.status);
        return;
      }

      const data = await resp.json();
      console.log("[ALS] Successfully logged submission:", data);
      
      // Notify user inside Shadow DOM if open
      const root = document.getElementById("als-widget-root");
      if (root && root.shadowRoot) {
        const widgetShadow = root.shadowRoot;
        if (status === "SOLVED") {
          const banner = document.createElement("div");
          banner.style.cssText = `
            position: fixed;
            top: 20px;
            left: 50%;
            transform: translateX(-50%);
            background: linear-gradient(135deg, #10b981, #059669);
            color: white;
            padding: 12px 24px;
            border-radius: 8px;
            box-shadow: 0 10px 25px rgba(16,185,129,0.3);
            font-weight: 600;
            z-index: 9999999;
            animation: slideDown 0.3s ease;
          `;
          banner.textContent = data.topic_completed 
            ? `🎉 Topic Completed! Next Topic: ${data.next_topic_unlocked_slug.replace('-', ' ').toUpperCase()}`
            : `✅ Problem Solved Logged!`;
          document.body.appendChild(banner);
          
          setTimeout(() => {
            banner.remove();
          }, 4000);
        }
      }
    } catch (e) {
      console.warn("[ALS] Network error logging submission:", e);
    }
  }

  // Run initial loading
  init();
})();
