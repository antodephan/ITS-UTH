const canvas = document.getElementById("overlay");
const ctx = canvas.getContext("2d");
const logEl = document.getElementById("log");
const video = document.getElementById("video");
const videoUpload = document.getElementById("videoUpload");
const btnDeleteVideo = document.getElementById("btnDeleteVideo");
const violationList = document.getElementById("violationList");

let mode = "light"; // light | stop | bigrect
let running = false; // Bắt đầu ở trạng thái dừng
let drawing = false;
let sx = 0,
  sy = 0,
  ex = 0,
  ey = 0;

// Xử lý tải video
videoUpload.addEventListener("change", async (e) => {
  const file = e.target.files[0];
  if (!file) return;
  const formData = new FormData();
  formData.append("video", file);
  const res = await fetch("/upload_video", {
    method: "POST",
    body: formData,
  });
  const data = await res.json();
  if (data.ok) {
    canvas.width = data.width;
    canvas.height = data.height;
    video.width = data.width;
    video.height = data.height;
    log(`Đã tải video. Kích thước: ${data.width}x${data.height}`);
    running = true;
    document.getElementById("btnToggle").innerText = "Tạm dừng";
    drawGuide();
    updateViolations();
  } else {
    log("Lỗi khi tải video: " + data.error);
  }
});

// Xử lý xóa video
btnDeleteVideo.addEventListener("click", async () => {
  const res = await fetch("/delete_video", { method: "POST" });
  const data = await res.json();
  if (data.ok) {
    canvas.width = 960;
    canvas.height = 540;
    video.width = 960;
    video.height = 540;
    running = false;
    document.getElementById("btnToggle").innerText = "Tạm dừng";
    violationList.innerHTML = "";
    clearCanvas();
    log("Đã xóa video và reset trạng thái.");
  } else {
    log("Lỗi khi xóa video.");
  }
});

// Cập nhật danh sách vi phạm
async function updateViolations() {
  const res = await fetch("/get_violations");
  const data = await res.json();
  violationList.innerHTML = "";
  data.violations.forEach((v) => {
    const div = document.createElement("div");
    div.className = "violation";
    div.innerHTML = `
      <p><strong>Loại xe:</strong> ${v.type}</p>
      <p><strong>Biển số:</strong> ${v.plate}</p>
      <p><strong>Thời gian:</strong> ${v.time}</p>
      <img src="data:image/jpeg;base64,${v.image}" alt="Vi phạm">
    `;
    violationList.appendChild(div);
  });
  if (running) {
    setTimeout(updateViolations, 1000); // Cập nhật mỗi giây
  }
}

document.querySelectorAll('input[name="mode"]').forEach((r) => {
  r.addEventListener("change", (e) => {
    mode = e.target.value;
    drawGuide();
  });
});

document.getElementById("btnClear").onclick = async () => {
  await fetch("/clear", { method: "POST" });
  clearCanvas();
  log("Đã xóa lựa chọn.");
};

document.getElementById("btnToggle").onclick = async () => {
  const res = await fetch("/toggle", { method: "POST" });
  const data = await res.json();
  running = data.running;
  document.getElementById("btnToggle").innerText = running
    ? "Tạm dừng"
    : "Tiếp tục";
  if (running) updateViolations();
};

// Vẽ khung trong lúc kéo
canvas.addEventListener("mousedown", (e) => {
  if (mode === "stop") {
    const y = e.offsetY | 0;
    fetch("/set_stopline", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ y }),
    }).then(() => {
      drawGuide();
      log(`Set stop line y=${y}`);
    });
    return;
  }
  drawing = true;
  sx = e.offsetX | 0;
  sy = e.offsetY | 0;
  ex = sx;
  ey = sy;
});

canvas.addEventListener("mousemove", (e) => {
  if (!drawing) return;
  ex = e.offsetX | 0;
  ey = e.offsetY | 0;
  drawGuide();
  drawRect(sx, sy, ex, ey, true);
});

canvas.addEventListener("mouseup", (e) => {
  if (!drawing) return;
  drawing = false;
  ex = e.offsetX | 0;
  ey = e.offsetY | 0;
  const payload = { x1: sx, y1: sy, x2: ex, y2: ey };

  if (mode === "light") {
    fetch("/set_light_roi", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    })
      .then((r) => r.json())
      .then((d) => {
        drawGuide();
        log("Set light ROI " + JSON.stringify(d.light_roi));
      });
  } else if (mode === "bigrect") {
    fetch("/set_bigrect", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    })
      .then((r) => r.json())
      .then((d) => {
        drawGuide();
        log("Set big rect " + JSON.stringify(d.big_rect));
      });
  }
});

function drawRect(x1, y1, x2, y2, dashed = false) {
  ctx.save();
  if (dashed) ctx.setLineDash([6, 4]);
  ctx.strokeStyle = "red";
  ctx.lineWidth = 2;
  ctx.strokeRect(
    Math.min(x1, x2),
    Math.min(y1, y2),
    Math.abs(x2 - x1),
    Math.abs(y2 - y1)
  );
  ctx.restore();
}

function drawLineY(y) {
  ctx.save();
  ctx.strokeStyle = "yellow";
  ctx.lineWidth = 2;
  ctx.beginPath();
  ctx.moveTo(0, y);
  ctx.lineTo(canvas.width, y);
  ctx.stroke();
  ctx.restore();
}

async function drawGuide() {
  clearCanvas();
  const res = await fetch("/status");
  const st = await res.json();

  if (st.light_roi) {
    const [x1, y1, x2, y2] = st.light_roi;
    drawRect(x1, y1, x2, y2, false);
  }
  if (st.stop_line_y !== null) {
    drawLineY(st.stop_line_y);
  }
  if (st.big_rect) {
    const [[x1, y1], [x2, y2]] = st.big_rect;
    ctx.save();
    ctx.strokeStyle = "blue";
    ctx.lineWidth = 2;
    ctx.strokeRect(x1, y1, x2 - x1, y2 - y1);
    ctx.restore();
  }
}

function clearCanvas() {
  ctx.clearRect(0, 0, canvas.width, canvas.height);
}

function log(msg) {
  logEl.textContent =
    `[${new Date().toLocaleTimeString()}] ${msg}\n` + logEl.textContent;
}

drawGuide();
