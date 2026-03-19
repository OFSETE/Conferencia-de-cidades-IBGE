const form = document.getElementById("upload-form");
const fileInput = document.getElementById("file-input");
const processBtn = document.getElementById("process-btn");
const fileName = document.getElementById("file-name");
const fileDrop = document.getElementById("file-drop");

const uploadProgress = document.getElementById("upload-progress");
const uploadProgressBar = document.getElementById("upload-progress-bar");
const uploadProgressText = document.getElementById("upload-progress-text");

const progressWrapper = document.getElementById("progress-wrapper");
const progressFill = document.getElementById("progress-fill");
const statusText = document.getElementById("status-text");
const statsContainer = document.getElementById("stats");
const downloadLink = document.getElementById("download-link");

const API_BASE = window.location.protocol === "file:" ? "http://127.0.0.1:8000" : "";

let pollTimer = null;

async function checkBackend() {
  try {
    const response = await fetch(`${API_BASE}/api/health`);
    if (!response.ok) {
      throw new Error("Backend indisponivel");
    }
  } catch (error) {
    progressWrapper.classList.remove("hidden");
    statusText.textContent = "Backend offline. Inicie a API (uvicorn backend.main:app --reload) e recarregue a pagina.";
  }
}

function resetUi() {
  uploadProgress.classList.add("hidden");
  uploadProgressText.classList.add("hidden");
  progressWrapper.classList.add("hidden");
  statsContainer.classList.add("hidden");
  downloadLink.classList.add("hidden");
  uploadProgressBar.style.width = "0%";
  progressFill.style.width = "0%";
  statusText.textContent = "Aguardando...";
  statsContainer.innerHTML = "";
}

function updateSelectedFileName() {
  const selected = fileInput.files && fileInput.files.length > 0 ? fileInput.files[0].name : "Nenhum arquivo escolhido";
  fileName.textContent = selected;
}

function renderStats(stats) {
  statsContainer.innerHTML = `
    <div>Total de linhas: <strong>${stats.total_linhas ?? 0}</strong></div>
    <div>Validas: <strong>${stats.validas ?? 0}</strong></div>
    <div>Corrigidas: <strong>${stats.corrigidas ?? 0}</strong></div>
    <div>Removidas: <strong>${stats.removidas ?? 0}</strong></div>
    <div>Duplicadas: <strong>${stats.duplicadas ?? 0}</strong></div>
  `;
  statsContainer.classList.remove("hidden");
}

function startPolling(jobId) {
  if (pollTimer) {
    clearInterval(pollTimer);
  }

  pollTimer = setInterval(async () => {
    try {
      const response = await fetch(`${API_BASE}/api/jobs/${jobId}`);
      const data = await response.json();

      progressWrapper.classList.remove("hidden");
      progressFill.style.width = `${Math.max(0, Math.min(100, data.progress || 0))}%`;
      statusText.textContent = data.message || "Processando...";

      if (data.status === "completed") {
        clearInterval(pollTimer);
        pollTimer = null;

        renderStats(data.stats || {});
        downloadLink.href = `${API_BASE}/api/jobs/${jobId}/download`;
        downloadLink.classList.remove("hidden");
        processBtn.disabled = false;
      }

      if (data.status === "failed") {
        clearInterval(pollTimer);
        pollTimer = null;

        statusText.textContent = `Erro: ${data.error || "Falha inesperada"}`;
        processBtn.disabled = false;
      }
    } catch (error) {
      clearInterval(pollTimer);
      pollTimer = null;
      statusText.textContent = "Erro ao consultar status do processamento.";
      processBtn.disabled = false;
    }
  }, 1000);
}

function uploadWithProgress(file) {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    const formData = new FormData();
    formData.append("file", file);

    xhr.open("POST", `${API_BASE}/api/process`);

    xhr.upload.onprogress = (event) => {
      if (!event.lengthComputable) {
        return;
      }
      const pct = Math.round((event.loaded / event.total) * 100);
      uploadProgressBar.style.width = `${pct}%`;
      uploadProgress.classList.remove("hidden");
      uploadProgressText.classList.remove("hidden");
      uploadProgressText.textContent = `Enviando arquivo... ${pct}%`;
    };

    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) {
        resolve(JSON.parse(xhr.responseText));
      } else {
        reject(new Error("Falha no upload do arquivo"));
      }
    };

    xhr.onerror = () => reject(new Error("Erro de rede no upload"));
    xhr.send(formData);
  });
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  resetUi();

  const file = fileInput.files[0];
  if (!file) {
    statusText.textContent = "Selecione um arquivo .xlsx";
    progressWrapper.classList.remove("hidden");
    return;
  }

  processBtn.disabled = true;

  try {
    const result = await uploadWithProgress(file);
    uploadProgressText.textContent = "Upload finalizado.";
    startPolling(result.job_id);
  } catch (error) {
    progressWrapper.classList.remove("hidden");
    statusText.textContent = error.message || "Erro ao enviar arquivo";
    processBtn.disabled = false;
  }
});

fileInput.addEventListener("change", updateSelectedFileName);

fileDrop.addEventListener("keydown", (event) => {
  if (event.key === "Enter" || event.key === " ") {
    event.preventDefault();
    fileInput.click();
  }
});

checkBackend();
