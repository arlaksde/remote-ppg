// Data untuk simulasi
let chartData = [];
let chartLabels = [];
let isMonitoring = false;
let isPiMode = false;
let heartRateChart = null;

// Data vital
let bpm = 0;
let respiration = 0;
let signalQuality = 0;

// Device detail data
let deviceDetailChart = null;
let currentDeviceId = null;
let deviceUsageChart = null;

//refresh
let refreshInterval = null;

// Event listener untuk tombol "Lihat Data"
document.querySelectorAll(".view-btn").forEach((button) => {
  button.addEventListener("click", function (e) {
    e.stopPropagation();
    const deviceCard = this.closest(".device-item");
    const deviceId = deviceCard.dataset.deviceId;
    showDeviceDetail(deviceId);
  });
});

// Event listener untuk klik card perangkat
document.querySelectorAll(".device-item").forEach((card) => {
  card.addEventListener("click", function (e) {
    if (!e.target.closest(".view-btn")) {
      const deviceId = this.dataset.deviceId;
      showDeviceDetail(deviceId);
    }
  });
});

// Fungsi untuk menampilkan detail perangkat
function showDeviceDetail(deviceId) {
  currentDeviceId = deviceId;

  // Sembunyikan daftar perangkat, tampilkan detail
  document.querySelector(".device-list").style.display = "none";
  document.getElementById("device-detail").style.display = "block";
  document.getElementById("detail-device-id").textContent = deviceId;

  // Load data perangkat
  loadDeviceData(deviceId);
  startAutoRefresh(deviceId);
}

// Event listener untuk tombol kembali
document
  .getElementById("back-to-devices")
  .addEventListener("click", function () {
    document.querySelector(".device-list").style.display = "flex";
    document.getElementById("device-detail").style.display = "none";

    if (refreshInterval) {
      clearInterval(refreshInterval);
    }

    // Hentikan pembaruan data
    if (deviceDetailChart) {
      deviceDetailChart.destroy();
      deviceDetailChart = null;
    }
  });

// Fungsi untuk memuat data perangkat
async function loadDeviceData(deviceId) {
  try {
    const response = await fetch(`/api/device/${deviceId}`);
    const data = await response.json();

    // Update UI
    updateDeviceDetailUI(data);

    // Inisialisasi grafik
    initDeviceDetailChart(data.history);
  } catch (error) {
    console.error("Error loading device data:", error);
    alert("Gagal memuat data perangkat");
  }
}

// Fungsi untuk memperbarui UI detail perangkat
function updateDeviceDetailUI(data) {
  const statsContainer = document.querySelector(
    "#device-detail .stats-container"
  );

  statsContainer.innerHTML = `
        <div class="stat-card">
            <h3><i class="fas fa-heart"></i> Detak Jantung</h3>
            <div class="stat-value">${
              data.current.bpm
            }<span class="stat-unit">BPM</span></div>
            <div class="progress-container">
                <div class="progress-bar">
                    <div class="progress-fill" style="width: ${calculateBpmProgress(
                      data.current.bpm
                    )}%;"></div>
                </div>
                <div class="progress-labels">
                    <span>40</span>
                    <span>180</span>
                </div>
            </div>
            <p style="text-align: center; margin-top: 15px;" id="heart-status">${getHeartStatus(
              data.current.bpm
            )}</p>
        </div>

        <div class="stat-card">
            <h3><i class="fas fa-lungs"></i> Laju Pernapasan</h3>
            <div class="stat-value">${
              data.current.respiration
            }<span class="stat-unit">/min</span></div>
            <div class="progress-container">
                <div class="progress-bar">
                    <div class="progress-fill" style="width: ${calculateRespirationProgress(
                      data.current.respiration
                    )}%;"></div>
                </div>
                <div class="progress-labels">
                    <span>6</span>
                    <span>30</span>
                </div>
            </div>
            <p style="text-align: center; margin-top: 15px;" id="breath-status">${getRespirationStatus(
              data.current.respiration
            )}</p>
        </div>

        <div class="stat-card">
            <h3><i class="fas fa-signal"></i> Kualitas Sinyal</h3>
            <div class="quality-indicator">
                <span id="signal-percentage">${
                  data.current.signal_quality
                }%</span>
                <div class="quality-bar">
                    <div class="quality-fill" id="quality-fill" style="width: ${
                      data.current.signal_quality
                    }%"></div>
                </div>
            </div>
            <p style="margin-top: 15px; text-align: center;" id="signal-status">${getSignalStatus(
              data.current.signal_quality
            )}</p>
        </div>
    `;
}

// Fungsi pembantu untuk status
function calculateBpmProgress(bpm) {
  return Math.min(100, Math.max(0, (bpm - 40) / 1.4));
}

function getHeartStatus(bpm) {
  if (bpm < 60) return "Rendah";
  if (bpm > 100) return "Tinggi";
  return "Normal";
}

// Inisialisasi grafik
function initChart() {
  const ctx = document.getElementById("bpmChart").getContext("2d");
  heartRateChart = new Chart(ctx, {
    type: "line",
    data: {
      labels: chartLabels,
      datasets: [
        {
          label: "Detak Jantung (BPM)",
          data: chartData,
          borderColor: "rgba(255, 99, 132, 1)",
          borderWidth: 2,
          fill: false,
        },
      ],
    },
    options: {
      responsive: true,
      animation: false,
      scales: {
        x: { display: false },
        y: {
          min: 40,
          max: 160,
          title: {
            display: true,
            text: "BPM",
          },
        },
      },
    },
  });
}

function initDeviceDetailChart(history) {
  const ctx = document.getElementById("device-detail-chart").getContext("2d");

  if (deviceDetailChart) {
    deviceDetailChart.destroy();
  }

  const labels = history.map((item) => {
    const date = new Date(item.timestamp);
    return `${date.getHours()}:${date
      .getMinutes()
      .toString()
      .padStart(2, "0")}`;
  });

  deviceDetailChart = new Chart(ctx, {
    type: "line",
    data: {
      labels: labels,
      datasets: [
        {
          label: "Detak Jantung (BPM)",
          data: history.map((item) => item.bpm),
          borderColor: "#FF64C8",
          backgroundColor: "rgba(255, 100, 200, 0.1)",
          tension: 0.3,
          fill: true,
        },
        {
          label: "Pernapasan (/min)",
          data: history.map((item) => item.respiration),
          borderColor: "#00E396",
          backgroundColor: "rgba(0, 227, 150, 0.1)",
          tension: 0.3,
          fill: true,
        },
      ],
    },
    options: {
      responsive: true,
      interaction: {
        mode: "index",
        intersect: false,
      },
      scales: {
        y: {
          beginAtZero: false,
          title: {
            display: true,
            text: "Nilai",
          },
        },
        x: {
          title: {
            display: true,
            text: "Waktu",
          },
        },
      },
    },
  });
}

// Fungsi untuk memulai pembaruan data real-time
function startDeviceDataUpdates(deviceId) {
  if (deviceDataInterval) clearInterval(deviceDataInterval);

  deviceDataInterval = setInterval(async () => {
    if (document.getElementById("device-detail").style.display === "block") {
      await loadDeviceData(deviceId);
    }
  }, 5000); // Update setiap 5 detik
}
// Navigasi halaman
document.getElementById("home-link").addEventListener("click", function (e) {
  e.preventDefault();
  showPage("home-page");
  this.classList.add("active");
  document.getElementById("monitor-link").classList.remove("active");
  document.getElementById("devices-link").classList.remove("active");
});

document.getElementById("monitor-link").addEventListener("click", function (e) {
  e.preventDefault();
  showPage("monitoring-page");
  this.classList.add("active");
  document.getElementById("home-link").classList.remove("active");
  document.getElementById("devices-link").classList.remove("active");
});

document.getElementById("devices-link").addEventListener("click", function (e) {
  e.preventDefault();
  showPage("devices-page");
  this.classList.add("active");
  document.getElementById("home-link").classList.remove("active");
  document.getElementById("monitor-link").classList.remove("active");
});

document
  .getElementById("start-monitoring")
  .addEventListener("click", function () {
    showPage("monitoring-page");
    document.getElementById("monitor-link").classList.add("active");
    document.getElementById("home-link").classList.remove("active");
    document.getElementById("devices-link").classList.remove("active");
  });

// Mode sumber data (hanya webcam)
document.getElementById("webcam-btn").addEventListener("click", function () {
  this.classList.add("active");
  isPiMode = false;
  resetMonitoring();

  // Mulai monitoring webcam otomatis saat tombol diklik
  if (!isMonitoring) {
    isMonitoring = true;
    document.getElementById("start-camera").style.display = "none";
    document.getElementById("stop-camera").style.display = "inline-block";
    startRealWebcamMonitoring();
  }
});

// Fungsi untuk menampilkan halaman
function showPage(pageId) {
  // Sembunyikan semua halaman
  document.getElementById("home-page").style.display = "none";
  document.getElementById("monitoring-page").style.display = "none";
  document.getElementById("devices-page").style.display = "none";

  // Tampilkan halaman yang dipilih
  document.getElementById(pageId).style.display = "block";
}

// Perbaiki inisialisasi event listeners
document.addEventListener("DOMContentLoaded", function () {
  // Navigasi
  document.getElementById("home-link").addEventListener("click", function (e) {
    e.preventDefault();
    showPage("home-page");

    document.getElementById("stop-camera").style.display = "none";
  });

  document
    .getElementById("monitor-link")
    .addEventListener("click", function (e) {
      e.preventDefault();
      showPage("monitoring-page");
    });

  document
    .getElementById("devices-link")
    .addEventListener("click", function (e) {
      e.preventDefault();
      showPage("devices-page");
    });

  // Tombol mulai monitoring
  document
    .getElementById("start-monitoring")
    .addEventListener("click", function () {
      showPage("monitoring-page");
    });

  // Mode sumber data (HAPUS pi-btn)
  document.getElementById("webcam-btn").addEventListener("click", function () {
    this.classList.add("active");
    isPiMode = false;
    resetMonitoring();
  });

  // Mulai kamera
  document
    .getElementById("start-camera")
    .addEventListener("click", function () {
      isMonitoring = true;
      this.style.display = "none";
      document.getElementById("stop-camera").style.display = "inline-block";
      startRealWebcamMonitoring();
    });

  // Berhenti monitoring
  document.getElementById("stop-camera").addEventListener("click", function () {
    stopMonitoring();
  });

  // Inisialisasi chart
  if (document.getElementById("bpmChart")) {
    initChart();
  }
});

function startAutoRefresh(deviceId) {
  // Simpan ID sekarang
  currentDeviceId = deviceId;

  // Hentikan polling sebelumnya
  if (refreshInterval) {
    clearInterval(refreshInterval);
  }

  // Mulai polling setiap 3 detik
  refreshInterval = setInterval(() => {
    loadDeviceData(currentDeviceId);
  }, 3000); // 3000 ms = 3 detik
}

// Fungsi untuk mengatur ulang monitoring
function resetMonitoring() {
  stopMonitoring();
  document.getElementById("stat-value").innerHTML =
    '-<span class="stat-unit">BPM</span>';
  document.getElementById("heart-status").textContent = "-";
  document.querySelector(".progress-fill").style.width = "0%";
  document.getElementById("signal-percentage").textContent = "0%";
  document.getElementById("quality-fill").style.width = "0%";
  document.getElementById("signal-status").textContent =
    "Sinyal tidak terdeteksi";
  document.querySelectorAll(".stat-value")[1].innerHTML =
    '-<span class="stat-unit">/min</span>';
  document.getElementById("breath-status").textContent = "-";
  document.getElementById("signal-status").textContent =
    "Sinyal tidak terdeteksi";

  // Reset chart
  chartData = [];
  chartLabels = [];
  if (heartRateChart) {
    heartRateChart.data.labels = chartLabels;
    heartRateChart.data.datasets[0].data = chartData;
    heartRateChart.update();
  }
}

// Fungsi untuk memulai monitoring dengan Raspberry Pi
function startPiMonitoring() {
  isMonitoring = true;
  document.getElementById("start-camera").style.display = "none";
  document.getElementById("stop-camera").style.display = "inline-block";

  // Tampilkan placeholder untuk Pi
  const videoPlaceholder = document.querySelector(".video-placeholder");
  videoPlaceholder.innerHTML = `
        <div style="text-align: center;">
            <i class="fas fa-microchip fa-5x" style="color: #d81b60; margin-bottom: 20px;"></i>
            <h3>Terhubung ke Raspberry Pi</h3>
            <p>Menerima data dari perangkat PI-001</p>
            <div style="margin-top: 20px; display: inline-block; padding: 10px 20px; background: rgba(52, 152, 219, 0.2); border-radius: 10px;">
                <i class="fas fa-circle" style="color: #2ecc71; font-size: 0.8rem;"></i> 
                <span>Status: Terhubung</span>
            </div>
        </div>
    `;

  // Mulai simulasi data dari Pi
  simulatePiData();
}

// Fungsi untuk simulasi data dari Raspberry Pi
function simulatePiData() {
  if (!isMonitoring || !isPiMode) return;

  // Simulasi data
  bpm = Math.floor(Math.random() * 60) + 60; // 60-120 BPM
  respiration = Math.floor(Math.random() * 10) + 12; // 12-22 per menit
  signalQuality = Math.floor(Math.random() * 40) + 60; // 60-100%

  updateVitalsUI();
  updateChart();

  setTimeout(simulatePiData, 1000);
}

// Fungsi untuk memulai monitoring dengan kamera web
document.getElementById("start-camera").addEventListener("click", function () {
  isMonitoring = true;
  this.style.display = "none";
  document.getElementById("stop-camera").style.display = "inline-block";

  startRealWebcamMonitoring();
});

// Fungsi untuk menghentikan monitoring
document.getElementById("stop-camera").addEventListener("click", function () {
  stopMonitoring();
});

function stopMonitoring() {
  isMonitoring = false;

  const startBtn = document.getElementById("start-camera");
  const stopBtn = document.getElementById("stop-camera");

  if (startBtn) startBtn.style.display = "inline-block";
  if (stopBtn) stopBtn.style.display = "none";

  const videoPlaceholder = document.querySelector(".video-placeholder");
  if (videoPlaceholder) {
    videoPlaceholder.innerHTML =
      '<i class="fas fa-video fa-5x" style="color: rgba(255,255,255,0.1);"></i>';
  }

  const faceOverlay = document.querySelector(".face-overlay");
  const roiLeft = document.getElementById("roi-left");
  const roiRight = document.getElementById("roi-right");

  if (faceOverlay) faceOverlay.style.display = "none";
  if (roiLeft) roiLeft.style.display = "none";
  if (roiRight) roiRight.style.display = "none";
}

// Fungsi untuk memperbarui UI dengan data vital
function updateVitalsUI() {
  document.querySelector(".stat-value").innerHTML =
    bpm + '<span class="stat-unit">BPM</span>';

  // Update progress bar
  const progress = ((bpm - 40) / 140) * 100;
  document.querySelector(".progress-fill").style.width = progress + "%";

  // Update status
  const statusEl = document.getElementById("heart-status");
  if (bpm < 60) {
    statusEl.textContent = "Rendah";
    statusEl.style.color = "#e74c3c";
  } else if (bpm > 100) {
    statusEl.textContent = "Tinggi";
    statusEl.style.color = "#e74c3c";
  } else {
    statusEl.textContent = "Normal";
    statusEl.style.color = "#2ecc71";
  }

  // Update pernapasan
  document.querySelectorAll(".stat-value")[1].innerHTML =
    respiration + '<span class="stat-unit">/min</span>';
  const respProgress = ((respiration - 6) / 24) * 100;
  document.querySelectorAll(".progress-fill")[1].style.width =
    respProgress + "%";

  const breathStatus = document.getElementById("breath-status");
  if (respiration < 12) {
    breathStatus.textContent = "Lambat";
    breathStatus.style.color = "#e74c3c";
  } else if (respiration > 20) {
    breathStatus.textContent = "Cepat";
    breathStatus.style.color = "#e74c3c";
  } else {
    breathStatus.textContent = "Normal";
    breathStatus.style.color = "#2ecc71";
  }

  // Update kualitas sinyal
  document.getElementById("signal-percentage").textContent =
    signalQuality + "%";
  document.getElementById("quality-fill").style.width = signalQuality + "%";

  const signalStatus = document.getElementById("signal-status");
  if (signalQuality < 40) {
    signalStatus.textContent = "Sinyal buruk - posisikan wajah dengan baik";
    signalStatus.style.color = "#e74c3c";
  } else if (signalQuality < 70) {
    signalStatus.textContent =
      "Sinyal cukup - tetap diam untuk hasil lebih baik";
    signalStatus.style.color = "#f39c12";
  } else {
    signalStatus.textContent = "Sinyal baik - pengukuran akurat";
    signalStatus.style.color = "#2ecc71";
  }
}

// Fungsi untuk memperbarui grafik
function updateChart() {
  const now = new Date();
  const timeLabel =
    now.getHours() + ":" + now.getMinutes() + ":" + now.getSeconds();

  // Tambahkan data baru
  chartData.push(bpm);
  chartLabels.push(timeLabel);

  // Batasi jumlah data yang ditampilkan
  if (chartData.length > 20) {
    chartData.shift();
    chartLabels.shift();
  }

  // Perbarui grafik jika sudah diinisialisasi
  if (heartRateChart) {
    heartRateChart.data.labels = chartLabels;
    heartRateChart.data.datasets[0].data = chartData;
    heartRateChart.update();
  }
}

// Inisialisasi grafik detak jantung
function initChart() {
  const ctx = document.getElementById("bpmChart").getContext("2d");

  // Gradient untuk chart line
  const gradient = ctx.createLinearGradient(0, 0, 0, 400);
  gradient.addColorStop(0, "rgba(255, 100, 200, 0.6)"); // Pink cerah
  gradient.addColorStop(1, "rgba(255, 100, 200, 0.1)"); // Pink transparan

  heartRateChart = new Chart(ctx, {
    type: "line",
    data: {
      labels: chartLabels,
      datasets: [
        {
          label: "Detak Jantung (BPM)",
          data: chartData,
          borderColor: "#FF64C8", // Pink neon
          backgroundColor: gradient,
          borderWidth: 3,
          pointBackgroundColor: "#FF64C8",
          pointBorderColor: "#FFFFFF",
          pointBorderWidth: 2,
          pointRadius: 4,
          pointHoverRadius: 6,
          fill: true,
          tension: 0.3, // Kurva lebih smooth
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      animation: {
        duration: 0, // Nonaktifkan animasi untuk real-time
      },
      scales: {
        x: {
          display: false,
          grid: {
            display: false,
          },
        },
        y: {
          min: 40,
          max: 160,
          grid: {
            color: "rgba(255, 255, 255, 0.1)",
          },
          ticks: {
            color: "rgba(255, 255, 255, 0.7)",
            font: {
              size: 12,
              weight: "bold",
            },
          },
          title: {
            display: true,
            text: "BPM",
            color: "rgba(255, 255, 255, 0.7)",
            font: {
              size: 14,
              weight: "bold",
            },
          },
        },
      },
      plugins: {
        legend: {
          labels: {
            color: "rgba(255, 255, 255, 0.7)",
            font: {
              size: 14,
              weight: "bold",
            },
          },
        },
        tooltip: {
          backgroundColor: "rgba(0, 0, 0, 0.8)",
          titleColor: "#FF64C8",
          bodyColor: "#FFFFFF",
          titleFont: {
            size: 14,
            weight: "bold",
          },
          bodyFont: {
            size: 12,
          },
          padding: 12,
          displayColors: false,
        },
      },
    },
  });
}

// Fungsi untuk memulai monitoring dengan Raspberry Pi
function startPiMonitoring() {
  isMonitoring = true;
  document.getElementById("start-camera").style.display = "none";
  document.getElementById("stop-camera").style.display = "inline-block";

  // Tampilkan placeholder untuk Pi tanpa video
  const videoPlaceholder = document.querySelector(".video-placeholder");
  videoPlaceholder.innerHTML = `
        <div style="text-align: center; padding: 20px;">
            <i class="fas fa-microchip fa-5x" style="color: #d81b60; margin-bottom: 20px;"></i>
            <h3>Terhubung ke Raspberry Pi</h3>
            <p>Menerima data dari perangkat PI-001</p>
            <div class="connection-status">
                <i class="fas fa-circle" id="pi-connection-icon" style="color: #2ecc71;"></i> 
                <span id="pi-connection-text">Status: Terhubung</span>
            </div>
            <div style="margin-top: 30px;">
                <h4>Data Terbaru:</h4>
                <div id="pi-data" style="font-size: 1.2rem; margin-top: 10px;">
                    <p>BPM: <span id="pi-bpm">-</span></p>
                    <p>Pernapasan: <span id="pi-respiration">-</span>/min</p>
                    <p>Kualitas Sinyal: <span id="pi-quality">-</span>%</p>
                </div>
            </div>
        </div>
    `;

  // Mulai mengambil data dari Pi
  fetchPiData();
}

// Fungsi untuk mengambil data dari server
async function fetchPiData() {
  if (!isMonitoring || !isPiMode) return;

  try {
    const response = await fetch("/api/latest/PI-001");
    const data = await response.json();

    if (data.status === "online") {
      // Update data vital
      bpm = data.data.bpm;
      respiration = data.data.respiration;
      signalQuality = data.data.signal_quality;

      // Update tampilan
      document.getElementById("pi-bpm").textContent = bpm.toFixed(1);
      document.getElementById("pi-respiration").textContent =
        respiration.toFixed(1);
      document.getElementById("pi-quality").textContent =
        signalQuality.toFixed(1);

      updateVitalsUI();
      updateChart();

      // Update last active time
      document.getElementById("last-active").textContent = "Baru saja";
      document.querySelector(
        "#devices-page .device-card .device-status"
      ).className = "device-status status-online";
      document.querySelector(
        "#devices-page .device-card .device-status"
      ).textContent = "Online";
    } else {
      // Handle offline device
      document.getElementById("pi-connection-icon").style.color = "#e74c3c";
      document.getElementById("pi-connection-text").textContent =
        "Status: Offline";
      document.getElementById("last-active").textContent = "> 30 detik lalu";
      document.querySelector(
        "#devices-page .device-card .device-status"
      ).className = "device-status status-offline";
      document.querySelector(
        "#devices-page .device-card .device-status"
      ).textContent = "Offline";
    }
  } catch (error) {
    console.error("Error fetching data:", error);
    document.getElementById("pi-connection-icon").style.color = "#e74c3c";
    document.getElementById("pi-connection-text").textContent = "Status: Error";
  }

  if (isMonitoring && isPiMode) {
    setTimeout(fetchPiData, 1000);
  }
}

// Fungsi untuk memulai monitoring dengan kamera web
function startRealWebcamMonitoring() {
  // Hanya jalankan jika dalam mode webcam
  if (!isMonitoring || isPiMode) return;

  const video = document.createElement("video");
  video.setAttribute("autoplay", true);
  video.setAttribute("playsinline", true);
  video.style.width = "100%";
  video.style.height = "100%";
  video.id = "real-video";

  const placeholder = document.querySelector(".video-placeholder");
  placeholder.innerHTML = `
        <div style="position: relative; width:100%; height:100%;">
            <video id="real-video" autoplay playsinline style="width:100%; height:100%;"></video>
            <canvas id="overlay-canvas" style="position:absolute; top:0; left:0; width:100%; height:100%; pointer-events: none;"></canvas>
        </div>
    `;

  const videoElement = document.getElementById("real-video");
  const overlayCanvas = document.getElementById("overlay-canvas");
  const overlayCtx = overlayCanvas.getContext("2d");

  // Buat canvas untuk capture frame
  const captureCanvas = document.createElement("canvas");
  const captureCtx = captureCanvas.getContext("2d");

  let processingInterval = null;

  navigator.mediaDevices
    .getUserMedia({ video: true })
    .then((stream) => {
      videoElement.srcObject = stream;
      videoElement.play();

      videoElement.addEventListener("loadedmetadata", () => {
        captureCanvas.width = videoElement.videoWidth;
        captureCanvas.height = videoElement.videoHeight;
        overlayCanvas.width = videoElement.videoWidth;
        overlayCanvas.height = videoElement.videoHeight;

        // Mulai pemrosesan
        processingInterval = setInterval(processVideoFrame, 125);
      });
    })
    .catch((err) => {
      console.error("Error accessing webcam:", err);
      alert("Tidak dapat mengakses kamera. Pastikan Anda memberikan izin.");
      stopMonitoring();
    });

  function processVideoFrame() {
    if (!isMonitoring || isPiMode) {
      clearInterval(processingInterval);
      return;
    }

    // Capture frame dari video
    captureCtx.drawImage(
      videoElement,
      0,
      0,
      captureCanvas.width,
      captureCanvas.height
    );
    const frameData = captureCanvas.toDataURL("image/jpeg", 0.5);

    // Kirim ke server untuk diproses
    fetch("/api/webcam", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ frame: frameData }),
    })
      .then((response) => response.json())
      .then((data) => {
        if (data.error) {
          console.error("Server error:", data.error);
          return;
        }

        // Update data vital
        if (data.face_detected) {
          bpm = data.bpm;
          respiration = data.respiration;
          signalQuality = data.signal_quality;

          updateVitalsUI();
          updateChart();
        } else {
          document.getElementById("signal-status").textContent =
            "Wajah tidak terdeteksi";
          document.getElementById("signal-status").style.color = "#e74c3c";
        }

        // Update frame dengan overlay
        if (data.frame) {
          const img = new Image();
          img.src = data.frame;
          img.onload = () => {
            overlayCtx.clearRect(
              0,
              0,
              overlayCanvas.width,
              overlayCanvas.height
            );
            overlayCtx.drawImage(
              img,
              0,
              0,
              overlayCanvas.width,
              overlayCanvas.height
            );
          };
        }
      })
      .catch((error) => {
        console.error("Error processing frame:", error);
      });
  }
}

// Event listener untuk tombol tambah perangkat
document
  .querySelector(".add-device-btn")
  .addEventListener("click", function () {
    document.getElementById("add-device-modal").style.display = "block";
  });

// Event listener untuk menutup modal
document.querySelector(".close-modal").addEventListener("click", function () {
  document.getElementById("add-device-modal").style.display = "none";
});

// Event listener untuk form tambah perangkat
document
  .getElementById("add-device-form")
  .addEventListener("submit", async function (e) {
    e.preventDefault();

    const deviceData = {
      id: document.getElementById("device-id").value,
      name: document.getElementById("device-name").value,
      location: document.getElementById("device-location").value,
      description: document.getElementById("device-description").value,
      apiEndpoint: document.getElementById("api-endpoint").value,
    };

    try {
      const response = await fetch("/api/devices", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify(deviceData),
      });

      if (response.ok) {
        alert("Perangkat berhasil ditambahkan!");
        document.getElementById("add-device-modal").style.display = "none";
        this.reset();

        // Refresh daftar perangkat
        refreshDeviceList();
      } else {
        const error = await response.json();
        alert(`Gagal menambahkan perangkat: ${error.message}`);
      }
    } catch (error) {
      console.error("Error adding device:", error);
      alert("Terjadi kesalahan saat menambahkan perangkat");
    }
  });

// Fungsi untuk memuat ulang daftar perangkat
async function refreshDeviceList() {
  try {
    const response = await fetch("/api/devices");
    const devices = await response.json();

    const deviceList = document.querySelector(".device-list");
    deviceList.innerHTML = ""; // Kosongkan dulu

    devices.forEach((device) => {
      const deviceCard = document.createElement("div");
      deviceCard.className = "device-card device-item";
      deviceCard.dataset.deviceId = device.id;

      deviceCard.innerHTML = `
                <i class="fas fa-raspberry-pi fa-3x" style="color: #d81b60; margin-bottom: 15px;"></i>
                <h4>${device.name}</h4>
                <p><strong>ID:</strong> ${device.id}</p>
                <p><strong>Lokasi:</strong> ${device.location}</p>
                <p><strong>Terakhir Aktif:</strong> <span class="last-active">-</span></p>
                <div class="device-status status-unknown">Unknown</div>
                <button class="btn view-btn">
                    <i class="fas fa-chart-line"></i> Lihat Data
                </button>
            `;

      deviceList.appendChild(deviceCard);
    });

    // Tambahkan card untuk tambah perangkat baru
    const addCard = document.createElement("div");
    addCard.className = "device-card add-device-btn";
    addCard.innerHTML = `
            <i class="fas fa-plus-circle fa-3x" style="color: #3498db; margin-bottom: 15px;"></i>
            <h4>Tambah Perangkat Baru</h4>
            <p>Hubungkan perangkat Raspberry Pi baru ke sistem</p>
        `;

    deviceList.appendChild(addCard);

    // Tambahkan event listener baru
    addCard.addEventListener("click", function () {
      document.getElementById("add-device-modal").style.display = "block";
    });

    // Tambahkan event listener untuk card perangkat baru
    document.querySelectorAll(".device-item").forEach((card) => {
      card.addEventListener("click", function (e) {
        if (!e.target.closest(".view-btn")) {
          const deviceId = this.dataset.deviceId;
          showDeviceDetail(deviceId);
        }
      });
    });

    document.querySelectorAll(".view-btn").forEach((button) => {
      button.addEventListener("click", function (e) {
        e.stopPropagation();
        const deviceCard = this.closest(".device-item");
        const deviceId = deviceCard.dataset.deviceId;
        showDeviceDetail(deviceId);
      });
    });
  } catch (error) {
    console.error("Error refreshing device list:", error);
  }
}
// Fungsi pembantu untuk status pernapasan
function calculateRespirationProgress(respiration) {
  return Math.min(100, Math.max(0, (respiration - 6) / 0.24));
}

function getRespirationStatus(respiration) {
  if (respiration < 12) return "Lambat";
  if (respiration > 20) return "Cepat";
  return "Normal";
}

// Fungsi pembantu untuk status sinyal
function getSignalStatus(signalQuality) {
  if (signalQuality < 40) return "Sinyal buruk - posisikan wajah dengan baik";
  if (signalQuality < 70)
    return "Sinyal cukup - tetap diam untuk hasil lebih baik";
  return "Sinyal baik - pengukuran akurat";
}

// Tambahkan fungsi navigasi
function showPage(pageId) {
  // Sembunyikan semua halaman
  document.getElementById("home-page").style.display = "none";
  document.getElementById("monitoring-page").style.display = "none";
  document.getElementById("devices-page").style.display = "none";

  // Tampilkan halaman yang dipilih
  document.getElementById(pageId).style.display = "block";
}

// Event listener untuk navigasi
document
  .getElementById("home-link")
  .addEventListener("click", () => showPage("home-page"));
document
  .getElementById("monitor-link")
  .addEventListener("click", () => showPage("monitoring-page"));
document
  .getElementById("devices-link")
  .addEventListener("click", () => showPage("devices-page"));

// Theme Switcher
const themeButtons = document.querySelectorAll(".theme-btn");
const body = document.body;
const themeClasses = [
  "medical-theme",
  "cyberpunk-theme",
  "professional-health-theme",
];

// Set default theme
body.classList.add("medical-theme");

themeButtons.forEach((button) => {
  button.addEventListener("click", () => {
    const theme = button.dataset.theme;

    // Remove all theme classes
    body.classList.remove("medical-theme", "cyberpunk-theme", "nature-theme");

    // Add selected theme
    body.classList.add(`${theme}-theme`);

    // Update active button
    themeButtons.forEach((btn) => btn.classList.remove("active"));
    button.classList.add("active");

    // Save to localStorage
    localStorage.setItem("theme", theme);
  });
});

// Load saved theme
const savedTheme = localStorage.getItem("theme");
if (savedTheme) {
  body.classList.remove("medical-theme");
  body.classList.add(`${savedTheme}-theme`);

  themeButtons.forEach((button) => {
    button.classList.remove("active");
    if (button.dataset.theme === savedTheme) {
      button.classList.add("active");
    }
  });
}

document.querySelectorAll(".theme-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    // Hapus class 'active' dari semua tombol
    document
      .querySelectorAll(".theme-btn")
      .forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");

    // Ambil tema dari data-theme
    const theme = btn.getAttribute("data-theme");

    // Ubah class pada body
    document.body.className = ""; // Reset tema lama
    document.body.classList.add(`${theme}-theme`);
  });
});

// Idle Animation
let idleTimer;
let isIdle = false;

function startIdleAnimation() {
  if (!isIdle) {
    body.classList.add("idle-animation");
    isIdle = true;
  }
}

function resetIdleTimer() {
  clearTimeout(idleTimer);

  if (isIdle) {
    body.classList.remove("idle-animation");
    isIdle = false;
  }

  idleTimer = setTimeout(startIdleAnimation, 30000); // 30 seconds
}

// Initialize idle timer
resetIdleTimer();

// Reset timer on user interaction
["mousemove", "keydown", "click", "scroll"].forEach((event) => {
  document.addEventListener(event, resetIdleTimer);
});

window.onload = () => {
  // initChart();

  // Inisialisasi tombol webcam
  document.getElementById("webcam-btn").addEventListener("click", function () {
    this.classList.add("active");
    isPiMode = false;
    resetMonitoring();

    if (!isMonitoring) {
      isMonitoring = true;
      document.getElementById("start-camera").style.display = "none";
      document.getElementById("stop-camera").style.display = "inline-block";
      startRealWebcamMonitoring();
    }
  });

  // Event listener untuk tombol tambah perangkat
  document
    .querySelector(".add-device-btn")
    .addEventListener("click", function () {
      document.getElementById("add-device-modal").style.display = "block";
    });

  // Event listener untuk menutup modal
  document.querySelector(".close-modal").addEventListener("click", function () {
    document.getElementById("add-device-modal").style.display = "none";
  });
};

// Tambahkan efek paralaks pada team section
function initTeamEffects() {
  const teamSection = document.querySelector(".team-section");
  if (!teamSection) return;

  window.addEventListener("scroll", () => {
    const scrollPos = window.scrollY;
    const teamPos = teamSection.offsetTop;
    const windowHeight = window.innerHeight;

    if (scrollPos > teamPos - windowHeight * 0.8) {
      const offset = (scrollPos - teamPos + windowHeight * 0.8) * 0.1;
      document.querySelectorAll(".team-member").forEach((card, index) => {
        const delay = index * 100;
        setTimeout(() => {
          card.style.transform = `translateY(${-offset}px)`;
          card.style.opacity = 1 - offset * 0.01;
        }, delay);
      });
    }
  });
}

// Panggil fungsi saat halaman dimuat
document.addEventListener("DOMContentLoaded", initTeamEffects);

// Variabel untuk animasi roket
let rocketVisible = false;
const rocket = document.getElementById("rocket");
const rocketContainer = document.getElementById("rocket-container");
let particles = [];

// Fungsi untuk memperbarui UI dengan data vital - DIMODIFIKASI
function updateVitalsUI() {
  document.querySelector(".stat-value").innerHTML =
    bpm + '<span class="stat-unit">BPM</span>';

  // Update progress bar
  const progress = ((bpm - 40) / 140) * 100;
  document.querySelector(".progress-fill").style.width = progress + "%";

  // Update status
  const statusEl = document.getElementById("heart-status");
  if (bpm < 60) {
    statusEl.textContent = "Rendah";
    statusEl.style.color = "#e74c3c";
    hideRocket();
  } else if (bpm > 100) {
    statusEl.textContent = "Tinggi";
    statusEl.style.color = "#e74c3c";
    showRocket();
  } else {
    statusEl.textContent = "Normal";
    statusEl.style.color = "#2ecc71";
    hideRocket();
  }

  // Update pernapasan
  document.querySelectorAll(".stat-value")[1].innerHTML =
    respiration + '<span class="stat-unit">/min</span>';
  const respProgress = ((respiration - 6) / 24) * 100;
  document.querySelectorAll(".progress-fill")[1].style.width =
    respProgress + "%";

  const breathStatus = document.getElementById("breath-status");
  if (respiration < 12) {
    breathStatus.textContent = "Lambat";
    breathStatus.style.color = "#e74c3c";
  } else if (respiration > 20) {
    breathStatus.textContent = "Cepat";
    breathStatus.style.color = "#e74c3c";
  } else {
    breathStatus.textContent = "Normal";
    breathStatus.style.color = "#2ecc71";
  }

  // Update kualitas sinyal
  document.getElementById("signal-percentage").textContent =
    signalQuality + "%";
  document.getElementById("quality-fill").style.width = signalQuality + "%";

  const signalStatus = document.getElementById("signal-status");
  if (signalQuality < 40) {
    signalStatus.textContent = "Sinyal buruk - posisikan wajah dengan baik";
    signalStatus.style.color = "#e74c3c";
  } else if (signalQuality < 70) {
    signalStatus.textContent =
      "Sinyal cukup - tetap diam untuk hasil lebih baik";
    signalStatus.style.color = "#f39c12";
  } else {
    signalStatus.textContent = "Sinyal baik - pengukuran akurat";
    signalStatus.style.color = "#2ecc71";
  }
}

// Fungsi untuk menampilkan roket
function showRocket() {
  if (!rocketVisible) {
    rocketVisible = true;
    rocket.style.opacity = "1";
    rocket.style.bottom = "0px";

    // Tampilkan pesan
    const message = rocket.querySelector(".rocket-message");
    message.style.opacity = "1";

    // Mulai animasi partikel
    createParticles();
  }
}

// Fungsi untuk menyembunyikan roket
function hideRocket() {
  if (rocketVisible) {
    rocketVisible = false;
    rocket.style.opacity = "0";
    rocket.style.bottom = "-50px";

    // Sembunyikan pesan
    const message = rocket.querySelector(".rocket-message");
    message.style.opacity = "0";
  }
}

// Fungsi untuk membuat partikel
function createParticles() {
  if (!rocketVisible) return;

  // Hapus partikel lama
  particles.forEach((p) => {
    if (p.parentNode === rocketContainer) {
      rocketContainer.removeChild(p);
    }
  });
  particles = [];

  // Buat 5 partikel baru
  for (let i = 0; i < 5; i++) {
    const particle = document.createElement("div");
    particle.classList.add("particle");

    // Atur posisi acak
    const left = Math.random() * 40;
    const size = Math.random() * 6 + 2;
    const tx = (Math.random() - 0.5) * 100;
    const ty = Math.random() * 100 + 50;

    particle.style.left = `${left}px`;
    particle.style.width = `${size}px`;
    particle.style.height = `${size}px`;
    particle.style.setProperty("--tx", `${tx}px`);
    particle.style.setProperty("--ty", `${ty}px`);

    rocketContainer.appendChild(particle);
    particles.push(particle);

    // Hapus partikel setelah animasi selesai
    setTimeout(() => {
      if (particle.parentNode === rocketContainer) {
        rocketContainer.removeChild(particle);
      }
    }, 1500);
  }

  // Buat lebih banyak partikel setiap 300ms
  setTimeout(createParticles, 300);
}

// Fungsi untuk memperbarui grafik - DIMODIFIKASI
function updateChart() {
  const now = new Date();
  const timeLabel =
    now.getHours() + ":" + now.getMinutes() + ":" + now.getSeconds();

  // Tambahkan data baru
  chartData.push(bpm);
  chartLabels.push(timeLabel);

  // Batasi jumlah data yang ditampilkan
  if (chartData.length > 20) {
    chartData.shift();
    chartLabels.shift();
  }

  // Perbarui grafik jika sudah diinisialisasi
  if (heartRateChart) {
    heartRateChart.data.labels = chartLabels;
    heartRateChart.data.datasets[0].data = chartData;
    heartRateChart.update();
  }

  // Update rocket position based on BPM
  if (bpm > 100) {
    const maxBpm = 180;
    const minBpm = 100;
    const percentage = Math.min(1, (bpm - minBpm) / (maxBpm - minBpm));
    const containerHeight = rocketContainer.clientHeight;
    const rocketHeight = 60;
    const maxTop = containerHeight - rocketHeight;
    const rocketTop = maxTop * percentage;

    rocket.style.bottom = `${rocketTop}px`;
  }
}

// Simulasi data untuk demo
function simulateData() {
  if (!isMonitoring) return;

  // Generate random BPM between 50-160
  bpm = Math.floor(Math.random() * 110) + 50;
  respiration = Math.floor(Math.random() * 15) + 10;
  signalQuality = Math.floor(Math.random() * 40) + 60;

  updateVitalsUI();
  updateChart();

  setTimeout(simulateData, 2000);
}

// Inisialisasi saat halaman dimuat
window.onload = () => {
  initChart();

  // Mulai simulasi data
  setTimeout(() => {
    isMonitoring = true;
    simulateData();
  }, 1000);
};
