// Popup script for ALS Extension

document.addEventListener("DOMContentLoaded", async () => {
  const backendInput = document.getElementById("backend-url");
  const saveBtn = document.getElementById("save-btn");
  const connStatus = document.getElementById("connection-status");
  const statsContainer = document.getElementById("stats-container");
  const activeTopicEl = document.getElementById("stat-active-topic");
  const completedTopicsEl = document.getElementById("stat-completed-topics");
  const dueReviewsEl = document.getElementById("stat-due-reviews");

  // Load saved backend URL
  chrome.storage.local.get(["backendUrl"], (result) => {
    const savedUrl = result.backendUrl || "http://localhost:8000";
    backendInput.value = savedUrl;
    checkConnection(savedUrl);
  });

  // Save button handler
  saveBtn.addEventListener("click", () => {
    let url = backendInput.value.trim();
    if (url.endsWith("/")) {
      url = url.slice(0, -1);
    }
    chrome.storage.local.set({ backendUrl: url }, () => {
      saveBtn.textContent = "Saved ✓";
      saveBtn.style.background = "linear-gradient(135deg, #10b981, #059669)";
      checkConnection(url);
      
      setTimeout(() => {
        saveBtn.textContent = "Save Server Settings";
        saveBtn.style.background = "";
      }, 1500);
    });
  });

  // Check backend server connection and retrieve stats
  async function checkConnection(url) {
    connStatus.textContent = "Checking...";
    connStatus.className = "status-badge status-disconnected";
    statsContainer.style.display = "none";

    try {
      // 1. Health check
      const healthResp = await fetch(`${url}/health`, { timeout: 3000 });
      if (!healthResp.ok) {
        throw new Error("Offline");
      }
      
      connStatus.textContent = "Connected";
      connStatus.className = "status-badge status-connected";
      
      // 2. Fetch Dashboard stats
      const statsResp = await fetch(`${url}/api/v1/dashboard/stats`);
      if (statsResp.ok) {
        const stats = await statsResp.json();
        
        activeTopicEl.textContent = formatSlug(stats.current_topic || "None");
        completedTopicsEl.textContent = stats.total_completed_topics ?? 0;
        dueReviewsEl.textContent = stats.spaced_repetition_due_count ?? 0;
        statsContainer.style.display = "block";
      }
    } catch (e) {
      console.warn("[ALS] Connection check failed:", e);
      connStatus.textContent = "Offline";
      connStatus.className = "status-badge status-disconnected";
    }
  }

  function formatSlug(slug) {
    if (!slug) return "-";
    return slug
      .split("-")
      .map(word => word.charAt(0).toUpperCase() + word.slice(1))
      .join(" ");
  }
});
