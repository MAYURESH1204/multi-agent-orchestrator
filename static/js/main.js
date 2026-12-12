// =========================================================
// 1. STATE, ROSTER & OFFICE PROPS
// =========================================================

const GRID_COLS = 12;
const GRID_ROWS = 12;
const BASE_TILE_WIDTH = 76;
const BASE_TILE_HEIGHT = 38;

const MENTION_ROSTER = [
  { handle: "@sophia", id: "planner", title: "Planner & System Architect" },
  { handle: "@alex", id: "suggestor", title: "Research & Edge-Case Optimizer" },
  { handle: "@jack", id: "developer", title: "Lead Full-Stack Developer" },
  { handle: "@marcus", id: "reviewer", title: "Principal QA & Code Humanizer" },
  { handle: "@admin", id: "admin", title: "SysOp & Infrastructure" },
];

const OFFICE_PROPS = [
  // Back-wall bookshelves
  { type: "bookshelf", x: 1.4, y: 0.7 },
  { type: "bookshelf", x: 5.2, y: 0.7 },
  { type: "bookshelf", x: 8.2, y: 0.7 },
  { type: "server", x: 10.3, y: 0.9 },
  { type: "server", x: 11.1, y: 0.9 },

  // Colorful cubicle partitions (blue, green, orange)
  { type: "partition", x: 5.5, y: 2.3, color: "blue", hasBoard: true },
  { type: "partition", x: 8.5, y: 2.3, color: "green", hasBoard: true },
  { type: "partition", x: 8.6, y: 6.4, color: "orange", hasBoard: true },

  // Agent wooden workstations
  { type: "desk", x: 4, y: 3, owner: "planner", label: "SOPHIA PC" },
  { type: "desk", x: 7, y: 3, owner: "developer", label: "JACK PC" },
  { type: "desk", x: 10, y: 3, owner: "reviewer", label: "MARCUS PC" },
  { type: "desk", x: 4, y: 7, owner: "admin", label: "ADMIN PC" },
  { type: "desk", x: 7, y: 7, owner: "suggestor", label: "ALEX PC" },

  // Printer & break area
  { type: "printer", x: 2, y: 5, label: "LASER PRINTER" },
  { type: "coffee_counter", x: 1.2, y: 8.8 },
  { type: "water_cooler", x: 1.2, y: 10.6 },
  { type: "round_table", x: 3.1, y: 9.8 },

  // Lush potted plants (including central tall ficus)
  { type: "plant", x: 5.6, y: 5.3, tall: true },
  { type: "plant", x: 1.3, y: 2.2, tall: false },
  { type: "plant", x: 10.9, y: 4.8, tall: false },
  { type: "plant", x: 10.4, y: 9.6, tall: true },
  { type: "plant", x: 2.0, y: 11.0, tall: false },
];

let officeState = {
  agents: {
    planner: {
      id: "planner",
      name: "Sophia",
      role: "Planner",
      sprite: "planner.png",
      color: "#ec4899",
      state: "idle",
      current_task: "Standby",
      bubble_text: "",
      x: 4,
      y: 3,
      targetX: 4,
      targetY: 3,
      desk: { x: 4, y: 3 },
      roamTimer: 90,
      desktopReady: false,
    },
    developer: {
      id: "developer",
      name: "Jack",
      role: "Developer",
      sprite: "developer.png",
      color: "#38bdf8",
      state: "idle",
      current_task: "Standby",
      bubble_text: "",
      x: 7,
      y: 3,
      targetX: 7,
      targetY: 3,
      desk: { x: 7, y: 3 },
      roamTimer: 120,
      desktopReady: false,
    },
    reviewer: {
      id: "reviewer",
      name: "Marcus",
      role: "QA Reviewer",
      sprite: "reviewer.png",
      color: "#4ade80",
      state: "idle",
      current_task: "Standby",
      bubble_text: "",
      x: 10,
      y: 3,
      targetX: 10,
      targetY: 3,
      desk: { x: 10, y: 3 },
      roamTimer: 150,
      desktopReady: false,
    },
    admin: {
      id: "admin",
      name: "Admin",
      role: "SysOp",
      sprite: "developer.png",
      color: "#f59e0b",
      state: "idle",
      current_task: "Monitoring",
      bubble_text: "",
      x: 4,
      y: 7,
      targetX: 4,
      targetY: 7,
      desk: { x: 4, y: 7 },
      roamTimer: 110,
      desktopReady: false,
    },
    suggestor: {
      id: "suggestor",
      name: "Alex",
      role: "Suggestor",
      sprite: "planner.png",
      color: "#a855f7",
      state: "idle",
      current_task: "Standby",
      bubble_text: "",
      x: 7,
      y: 7,
      targetX: 7,
      targetY: 7,
      desk: { x: 7, y: 7 },
      roamTimer: 135,
      desktopReady: false,
    },
  },
  desktops: {},
  printer: { has_new: false, latest_file: null, queue: [] },
  logs: ["[SYSTEM] Multi-Agent Studio Ready."],
};

let pipelineProgress = 15;
let pipelineLabel = "PIPELINE // READY";
let agentConfigsCache = {};
let activeDesktopAgentId = null;

let lastEventId = 0;
let camX = 0,
  camY = 24,
  camZoom = 1.05;
let isDragging = false,
  dragMoved = false,
  dragStartX = 0,
  dragStartY = 0;
let showBubbles = true;
let frameCount = 0;
let clickableRegions = [];

const spriteCache = {};
let canvas, ctx;

// =========================================================
// 2. ISOMETRIC MATH & PIXEL-ART DRAWING ENGINE
// =========================================================

function toIso(x, y) {
  const tw = BASE_TILE_WIDTH * camZoom;
  const th = BASE_TILE_HEIGHT * camZoom;
  const originX = canvas.width / 2 + camX;
  const originY = 175 + camY;
  return {
    x: originX + (x - y) * (tw / 2),
    y: originY + (x + y) * (th / 2),
  };
}

function s(val) {
  return val * camZoom;
}

function drawIsoBox(isoX, isoY, w, d, h, topColor, leftColor, rightColor, outlineColor = "#18181b") {
  const sw = s(w),
    sd = s(d),
    sh = s(h);

  // Top face
  ctx.fillStyle = topColor;
  ctx.beginPath();
  ctx.moveTo(isoX, isoY - sh);
  ctx.lineTo(isoX + sw, isoY + sw / 2 - sh);
  ctx.lineTo(isoX + sw - sd, isoY + sw / 2 + sd / 2 - sh);
  ctx.lineTo(isoX - sd, isoY + sd / 2 - sh);
  ctx.closePath();
  ctx.fill();
  if (outlineColor) {
    ctx.strokeStyle = outlineColor;
    ctx.lineWidth = 1.3;
    ctx.stroke();
  }

  // Left face
  ctx.fillStyle = leftColor;
  ctx.beginPath();
  ctx.moveTo(isoX - sd, isoY + sd / 2 - sh);
  ctx.lineTo(isoX + sw - sd, isoY + sw / 2 + sd / 2 - sh);
  ctx.lineTo(isoX + sw - sd, isoY + sw / 2 + sd / 2);
  ctx.lineTo(isoX - sd, isoY + sd / 2);
  ctx.closePath();
  ctx.fill();
  if (outlineColor) {
    ctx.strokeStyle = outlineColor;
    ctx.stroke();
  }

  // Right face
  ctx.fillStyle = rightColor;
  ctx.beginPath();
  ctx.moveTo(isoX + sw - sd, isoY + sw / 2 + sd / 2 - sh);
  ctx.lineTo(isoX + sw, isoY + sw / 2 - sh);
  ctx.lineTo(isoX + sw, isoY + sw / 2);
  ctx.lineTo(isoX + sw - sd, isoY + sw / 2 + sd / 2);
  ctx.closePath();
  ctx.fill();
  if (outlineColor) {
    ctx.strokeStyle = outlineColor;
    ctx.stroke();
  }
}

function drawWallsAndFloor() {
  const top = toIso(0, 0);
  const left = toIso(0, GRID_ROWS);
  const right = toIso(GRID_COLS, 0);
  const wallH = s(136);
  const trimH = s(12);

  // Left Wall (warm cream studio plaster)
  ctx.fillStyle = "#dfd9c8";
  ctx.beginPath();
  ctx.moveTo(top.x, top.y);
  ctx.lineTo(left.x, left.y);
  ctx.lineTo(left.x, left.y - wallH);
  ctx.lineTo(top.x, top.y - wallH);
  ctx.closePath();
  ctx.fill();
  ctx.strokeStyle = "#18181b";
  ctx.lineWidth = 2;
  ctx.stroke();

  // Left baseboard trim
  ctx.fillStyle = "#475569";
  ctx.beginPath();
  ctx.moveTo(top.x, top.y);
  ctx.lineTo(left.x, left.y);
  ctx.lineTo(left.x, left.y - trimH);
  ctx.lineTo(top.x, top.y - trimH);
  ctx.closePath();
  ctx.fill();

  // Right Wall (slightly shaded warm stone)
  ctx.fillStyle = "#c9c3b2";
  ctx.beginPath();
  ctx.moveTo(top.x, top.y);
  ctx.lineTo(right.x, right.y);
  ctx.lineTo(right.x, right.y - wallH);
  ctx.lineTo(top.x, top.y - wallH);
  ctx.closePath();
  ctx.fill();
  ctx.strokeStyle = "#18181b";
  ctx.stroke();

  // Right baseboard trim
  ctx.fillStyle = "#334155";
  ctx.beginPath();
  ctx.moveTo(top.x, top.y);
  ctx.lineTo(right.x, right.y);
  ctx.lineTo(right.x, right.y - trimH);
  ctx.lineTo(top.x, top.y - trimH);
  ctx.closePath();
  ctx.fill();

  // Sunlit Windows on Left Wall
  [
    [1.8, 4.3],
    [6.2, 8.7],
  ].forEach(([y1, y2]) => {
    const p1 = toIso(0, y1);
    const p2 = toIso(0, y2);
    const winBottom = s(34);
    const winTop = s(114);

    // Frame
    ctx.fillStyle = "#f8fafc";
    ctx.beginPath();
    ctx.moveTo(p1.x, p1.y - winBottom);
    ctx.lineTo(p2.x, p2.y - winBottom);
    ctx.lineTo(p2.x, p2.y - winTop);
    ctx.lineTo(p1.x, p1.y - winTop);
    ctx.closePath();
    ctx.fill();
    ctx.strokeStyle = "#1e293b";
    ctx.lineWidth = 2;
    ctx.stroke();

    // Sky-lit glass pane
    const grad = ctx.createLinearGradient(p1.x, p1.y - winTop, p2.x, p2.y - winBottom);
    grad.addColorStop(0, "#e0f2fe");
    grad.addColorStop(0.55, "#bae6fd");
    grad.addColorStop(1, "#fef9c3");
    ctx.fillStyle = grad;
    const pad = s(4);
    ctx.beginPath();
    ctx.moveTo(p1.x - pad * 0.5, p1.y - winBottom - pad);
    ctx.lineTo(p2.x + pad * 0.5, p2.y - winBottom - pad * 0.6);
    ctx.lineTo(p2.x + pad * 0.5, p2.y - winTop + pad * 0.6);
    ctx.lineTo(p1.x - pad * 0.5, p1.y - winTop + pad);
    ctx.closePath();
    ctx.fill();

    // Window mullion bar
    const midX = (p1.x + p2.x) / 2;
    const midY = (p1.y + p2.y) / 2;
    ctx.strokeStyle = "#f8fafc";
    ctx.lineWidth = s(3);
    ctx.beginPath();
    ctx.moveTo(midX, midY - winBottom);
    ctx.lineTo(midX, midY - winTop);
    ctx.stroke();
  });

  // Sunlit Window on Right Wall
  {
    const p1 = toIso(2.3, 0);
    const p2 = toIso(4.8, 0);
    const winBottom = s(36);
    const winTop = s(114);
    ctx.fillStyle = "#f8fafc";
    ctx.beginPath();
    ctx.moveTo(p1.x, p1.y - winBottom);
    ctx.lineTo(p2.x, p2.y - winBottom);
    ctx.lineTo(p2.x, p2.y - winTop);
    ctx.lineTo(p1.x, p1.y - winTop);
    ctx.closePath();
    ctx.fill();
    ctx.strokeStyle = "#1e293b";
    ctx.lineWidth = 2;
    ctx.stroke();

    ctx.fillStyle = "#bae6fd";
    ctx.beginPath();
    ctx.moveTo(p1.x + s(3), p1.y - winBottom - s(3));
    ctx.lineTo(p2.x - s(3), p2.y - winBottom - s(3));
    ctx.lineTo(p2.x - s(3), p2.y - winTop + s(3));
    ctx.lineTo(p1.x + s(3), p1.y - winTop + s(3));
    ctx.closePath();
    ctx.fill();

    // Wall-mounted AC unit on far right wall
    const ac1 = toIso(8.8, 0);
    const ac2 = toIso(10.5, 0);
    ctx.fillStyle = "#f1f5f9";
    ctx.beginPath();
    ctx.moveTo(ac1.x, ac1.y - s(92));
    ctx.lineTo(ac2.x, ac2.y - s(92));
    ctx.lineTo(ac2.x, ac2.y - s(110));
    ctx.lineTo(ac1.x, ac1.y - s(110));
    ctx.closePath();
    ctx.fill();
    ctx.strokeStyle = "#1e293b";
    ctx.lineWidth = 1.5;
    ctx.stroke();
  }

  // Floor Tiles (slate-blue/teal-gray checkered office tiles like Image 3)
  const tw = BASE_TILE_WIDTH * camZoom;
  const th = BASE_TILE_HEIGHT * camZoom;
  for (let sum = 0; sum < GRID_COLS + GRID_ROWS; sum++) {
    for (let x = 0; x <= sum; x++) {
      const y = sum - x;
      if (x < GRID_COLS && y < GRID_ROWS) {
        const iso = toIso(x, y);
        ctx.beginPath();
        ctx.moveTo(iso.x, iso.y);
        ctx.lineTo(iso.x + tw / 2, iso.y + th / 2);
        ctx.lineTo(iso.x, iso.y + th);
        ctx.lineTo(iso.x - tw / 2, iso.y + th / 2);
        ctx.closePath();

        if (x <= 3 && y >= 7) {
          // Cozy break-area rug zone
          ctx.fillStyle = (x + y) % 2 === 0 ? "#475569" : "#3f4d60";
        } else {
          ctx.fillStyle = (x + y) % 2 === 0 ? "#4f6270" : "#586c7b";
        }
        ctx.fill();
        ctx.strokeStyle = "#394854";
        ctx.lineWidth = 1;
        ctx.stroke();
      }
    }
  }

  // Soft sunlit beams falling onto the floor from left windows
  [2.5, 6.8].forEach((wy) => {
    const src = toIso(0.2, wy);
    const dst = toIso(3.5, wy + 0.5);
    ctx.fillStyle = "rgba(254, 249, 195, 0.10)";
    ctx.beginPath();
    ctx.moveTo(src.x, src.y);
    ctx.lineTo(src.x + s(50), src.y + s(24));
    ctx.lineTo(dst.x + s(60), dst.y + s(28));
    ctx.lineTo(dst.x, dst.y);
    ctx.closePath();
    ctx.fill();
  });
}

function drawCeilingLights() {
  [
    [1.6, 2.2],
    [7.5, 1.5],
  ].forEach(([lx, ly]) => {
    const p = toIso(lx, ly);
    ctx.save();
    ctx.translate(p.x, p.y - s(132));
    ctx.fillStyle = "#64748b";
    ctx.fillRect(-s(28), -s(4), s(56), s(8));
    ctx.fillStyle = "#fef9c3";
    ctx.fillRect(-s(25), s(1), s(50), s(4));
    ctx.strokeStyle = "#18181b";
    ctx.lineWidth = 1.2;
    ctx.strokeRect(-s(28), -s(4), s(56), s(8));
    ctx.restore();
  });
}

function drawTooltipBadge(x, y, text, bgColor, borderColor, textColor) {
  ctx.font = `bold ${Math.max(9, Math.round(s(9)))}px 'JetBrains Mono', monospace`;
  const w = ctx.measureText(text).width + s(16);
  const h = s(20);
  const floatY = y + Math.sin(frameCount * 0.1) * 2.5;

  ctx.fillStyle = bgColor;
  ctx.fillRect(x - w / 2, floatY - h, w, h);
  ctx.strokeStyle = borderColor;
  ctx.lineWidth = 1.8;
  ctx.strokeRect(x - w / 2, floatY - h, w, h);

  ctx.fillStyle = textColor;
  ctx.textAlign = "center";
  ctx.fillText(text, x, floatY - s(6));
}

function drawBookshelf(prop) {
  const iso = toIso(prop.x, prop.y);
  // Shelf frame
  drawIsoBox(iso.x, iso.y + s(6), 34, 14, 48, "#a16a3e", "#7c4e2a", "#5e391d");

  // Colorful books & binders on 3 shelves
  const bookColors = ["#ef4444", "#3b82f6", "#22c55e", "#facc15", "#f8fafc", "#a855f7"];
  for (let shelf = 0; shelf < 3; shelf++) {
    const sy = iso.y - s(8 + shelf * 13);
    for (let b = 0; b < 6; b++) {
      ctx.fillStyle = bookColors[(shelf * 3 + b) % bookColors.length];
      ctx.fillRect(iso.x - s(8) + s(b * 5), sy + s(b * 1.8), s(4), s(9));
      ctx.strokeStyle = "#18181b";
      ctx.lineWidth = 0.8;
      ctx.strokeRect(iso.x - s(8) + s(b * 5), sy + s(b * 1.8), s(4), s(9));
    }
  }
}

function drawPartition(prop) {
  const iso = toIso(prop.x, prop.y);
  const palette = {
    blue: { top: "#60a5fa", left: "#2563eb", right: "#1d4ed8" },
    green: { top: "#86efac", left: "#22c55e", right: "#15803d" },
    orange: { top: "#fdba74", left: "#f97316", right: "#c2410c" },
  }[prop.color || "blue"];

  // Standing partition divider wall
  drawIsoBox(iso.x, iso.y + s(6), 10, 62, 54, palette.top, palette.left, palette.right);

  if (prop.hasBoard) {
    // Pinned whiteboard/chart on left face of divider
    ctx.fillStyle = "#f8fafc";
    ctx.beginPath();
    ctx.moveTo(iso.x - s(46), iso.y + s(18) - s(42));
    ctx.lineTo(iso.x - s(16), iso.y + s(32) - s(42));
    ctx.lineTo(iso.x - s(16), iso.y + s(32) - s(22));
    ctx.lineTo(iso.x - s(46), iso.y + s(18) - s(22));
    ctx.closePath();
    ctx.fill();
    ctx.strokeStyle = "#1e293b";
    ctx.lineWidth = 1.2;
    ctx.stroke();

    // Mini colorful chart bars on whiteboard
    ctx.fillStyle = "#38bdf8";
    ctx.fillRect(iso.x - s(40), iso.y - s(12), s(4), s(7));
    ctx.fillStyle = "#22c55e";
    ctx.fillRect(iso.x - s(33), iso.y - s(11), s(4), s(9));
    ctx.fillStyle = "#f97316";
    ctx.fillRect(iso.x - s(26), iso.y - s(7), s(4), s(6));
  }
}

function drawWorkstation(prop) {
  const iso = toIso(prop.x, prop.y);
  const agent = officeState.agents[prop.owner];
  const isWorkingHere = agent && agent.state === "busy" && !agent.isMoving;
  const ready = agent && agent.desktopReady;

  // Soft floor shadow
  ctx.fillStyle = "rgba(15, 23, 42, 0.28)";
  ctx.beginPath();
  ctx.ellipse(iso.x, iso.y + s(14), s(28), s(14), 0, 0, Math.PI * 2);
  ctx.fill();

  // Office swivel chair behind desk
  drawIsoBox(iso.x - s(12), iso.y - s(2), 13, 13, 12, "#334155", "#1e293b", "#0f172a");
  drawIsoBox(iso.x - s(16), iso.y - s(14), 5, 13, 14, "#475569", "#334155", "#1e293b");

  // Sitting agent sprite behind desk if busy
  if (isWorkingHere) {
    drawAgentSprite(agent, iso.x - s(6), iso.y + s(4), true);
  }

  // Wooden desk legs & drawer pedestal
  drawIsoBox(iso.x - s(14), iso.y + s(12), 5, 5, 16, "#784926", "#5e371b", "#452611");
  drawIsoBox(iso.x + s(18), iso.y + s(4), 14, 18, 16, "#b47642", "#945b2d", "#74441f");

  // Wooden desk tabletop (warm oak with dark pixel outline)
  drawIsoBox(iso.x + s(6), iso.y - s(8), 34, 24, 5, "#e2a76f", "#c2844c", "#9c6232");

  // Isometric Monitor on stand
  drawIsoBox(iso.x + s(2), iso.y - s(12), 4, 8, 5, "#cbd5e1", "#94a3b8", "#64748b");
  drawIsoBox(iso.x + s(1), iso.y - s(16), 5, 22, 16, "#334155", "#1e293b", "#0f172a");

  // Glowing isometric screen polygon
  const screenColor = isWorkingHere
    ? frameCount % 20 < 10
      ? "#38bdf8"
      : "#4ade80"
    : ready
      ? "#22c55e"
      : "#bae6fd";

  ctx.fillStyle = screenColor;
  ctx.beginPath();
  ctx.moveTo(iso.x - s(19), iso.y - s(21));
  ctx.lineTo(iso.x - s(2), iso.y - s(12));
  ctx.lineTo(iso.x - s(2), iso.y - s(25));
  ctx.lineTo(iso.x - s(19), iso.y - s(34));
  ctx.closePath();
  ctx.fill();

  // Mini code/UI lines on monitor screen
  ctx.strokeStyle = isWorkingHere || ready ? "#052e16" : "#0284c7";
  ctx.lineWidth = 1.2;
  ctx.beginPath();
  ctx.moveTo(iso.x - s(16), iso.y - s(29));
  ctx.lineTo(iso.x - s(5), iso.y - s(23));
  ctx.moveTo(iso.x - s(16), iso.y - s(25));
  ctx.lineTo(iso.x - s(8), iso.y - s(21));
  ctx.stroke();

  // Keyboard & coffee mug on desk
  drawIsoBox(iso.x + s(6), iso.y - s(4), 6, 12, 1.5, "#f1f5f9", "#cbd5e1", "#94a3b8");
  drawIsoBox(iso.x + s(16), iso.y + s(2), 4, 4, 4, "#f8fafc", "#ef4444", "#b91c1c");

  // Clickable hitbox
  clickableRegions.push({
    type: "desktop",
    agentId: prop.owner,
    x: iso.x - s(32),
    y: iso.y - s(56),
    w: s(66),
    h: s(74),
  });

  if (ready) {
    drawTooltipBadge(
      iso.x,
      iso.y - s(44),
      `✔ ${prop.label} READY`,
      "#064e3b",
      "#4ade80",
      "#ecfdf5",
    );
  }
}

function drawPrinter(prop) {
  const iso = toIso(prop.x, prop.y);
  const printer = officeState.printer || {};
  const hasNew = printer.has_new;

  ctx.fillStyle = "rgba(15, 23, 42, 0.28)";
  ctx.beginPath();
  ctx.ellipse(iso.x, iso.y + s(16), s(38), s(20), 0, 0, Math.PI * 2);
  ctx.fill();

  if (hasNew) {
    const pulse = 0.5 + Math.sin(frameCount * 0.1) * 0.25;
    ctx.fillStyle = `rgba(250,204,21,${pulse})`;
    ctx.beginPath();
    ctx.ellipse(iso.x, iso.y + s(8), s(48), s(26), 0, 0, Math.PI * 2);
    ctx.fill();
  }

  drawIsoBox(iso.x + s(10), iso.y - s(2), 34, 28, 26, "#f8fafc", "#dbe4ee", "#94a3b8");
  drawIsoBox(iso.x + s(10), iso.y + s(5), 24, 9, 3, "#d1d5db", "#9ca3af", "#6b7280");
  drawIsoBox(iso.x + s(10), iso.y - s(26), 32, 24, 6, "#475569", "#334155", "#1e293b");

  // Animated paper output
  const paperTravel = hasNew ? Math.min(20, (frameCount * 1.5) % 34) : 4;
  ctx.fillStyle = "#ffffff";
  ctx.fillRect(iso.x - s(8), iso.y - s(10) + s(paperTravel), s(16), s(12));
  ctx.strokeStyle = "#18181b";
  ctx.lineWidth = 1;
  ctx.strokeRect(iso.x - s(8), iso.y - s(10) + s(paperTravel), s(16), s(12));

  if (hasNew && printer.latest_file) {
    drawTooltipBadge(
      iso.x,
      iso.y - s(54),
      `📄 ${printer.latest_file.filename}`,
      "#713f12",
      "#fde047",
      "#fff7ae",
    );
  } else {
    drawTooltipBadge(
      iso.x,
      iso.y - s(46),
      "🖨️ LASER PRINTER",
      "rgba(15,23,42,0.92)",
      "#475569",
      "#e2e8f0",
    );
  }

  clickableRegions.push({
    type: "printer",
    x: iso.x - s(46),
    y: iso.y - s(66),
    w: s(92),
    h: s(88),
  });
}

function drawPlant(prop) {
  const iso = toIso(prop.x, prop.y);
  // Shadow
  ctx.fillStyle = "rgba(15, 23, 42, 0.25)";
  ctx.beginPath();
  ctx.ellipse(iso.x, iso.y + s(10), s(16), s(8), 0, 0, Math.PI * 2);
  ctx.fill();

  // Terracotta pot
  drawIsoBox(iso.x + s(4), iso.y + s(2), 14, 14, 14, "#b45309", "#9a3412", "#7c2d12");

  if (prop.tall) {
    // Trunk
    ctx.strokeStyle = "#5c3c24";
    ctx.lineWidth = s(4);
    ctx.beginPath();
    ctx.moveTo(iso.x, iso.y - s(8));
    ctx.lineTo(iso.x, iso.y - s(38));
    ctx.stroke();

    // Multi-cluster leafy foliage with dark pixel outlines
    const clusters = [
      [0, -44, 14, "#15803d"],
      [-10, -34, 11, "#16a34a"],
      [10, -34, 11, "#16a34a"],
      [-5, -26, 9, "#22c55e"],
      [6, -42, 10, "#4ade80"],
    ];
    clusters.forEach(([ox, oy, r, col]) => {
      ctx.fillStyle = col;
      ctx.beginPath();
      ctx.arc(iso.x + s(ox), iso.y + s(oy), s(r), 0, Math.PI * 2);
      ctx.fill();
      ctx.strokeStyle = "#14532d";
      ctx.lineWidth = 1.4;
      ctx.stroke();
    });
  } else {
    [
      [-6, -16, 8, "#15803d"],
      [6, -16, 8, "#16a34a"],
      [0, -22, 9, "#22c55e"],
    ].forEach(([ox, oy, r, col]) => {
      ctx.fillStyle = col;
      ctx.beginPath();
      ctx.arc(iso.x + s(ox), iso.y + s(oy), s(r), 0, Math.PI * 2);
      ctx.fill();
      ctx.strokeStyle = "#14532d";
      ctx.lineWidth = 1.2;
      ctx.stroke();
    });
  }
}

function drawSimpleProp(prop) {
  const iso = toIso(prop.x, prop.y);
  if (prop.type === "coffee_counter") {
    drawIsoBox(iso.x + s(6), iso.y + s(2), 26, 20, 20, "#cbd5e1", "#64748b", "#475569");
    drawIsoBox(iso.x, iso.y - s(16), 12, 12, 14, "#ef4444", "#b91c1c", "#7f1d1d");
  } else if (prop.type === "water_cooler") {
    drawIsoBox(iso.x + s(4), iso.y + s(2), 14, 14, 24, "#f8fafc", "#cbd5e1", "#94a3b8");
    ctx.fillStyle = "#38bdf8";
    ctx.beginPath();
    ctx.arc(iso.x, iso.y - s(29), s(7), 0, Math.PI * 2);
    ctx.fill();
    ctx.strokeStyle = "#18181b";
    ctx.lineWidth = 1.2;
    ctx.stroke();
  } else if (prop.type === "round_table") {
    drawIsoBox(iso.x, iso.y + s(4), 6, 6, 12, "#78350f", "#451a03", "#290e02");
    ctx.fillStyle = "#d99b66";
    ctx.beginPath();
    ctx.ellipse(iso.x, iso.y - s(10), s(22), s(12), 0, 0, Math.PI * 2);
    ctx.fill();
    ctx.strokeStyle = "#18181b";
    ctx.lineWidth = 1.5;
    ctx.stroke();
  } else if (prop.type === "server") {
    drawIsoBox(iso.x + s(6), iso.y + s(2), 20, 20, 52, "#334155", "#1e293b", "#0f172a");
    ctx.fillStyle = frameCount % 20 < 10 ? "#4ade80" : "#38bdf8";
    ctx.fillRect(iso.x - s(6), iso.y - s(36), s(5), s(3));
    ctx.fillRect(iso.x - s(6), iso.y - s(28), s(5), s(3));
  }
}

function drawAgentSprite(agent, screenX, screenY, isSitting) {
  const drawW = s(38),
    drawH = s(56);
  const bob = agent.isMoving ? Math.abs(Math.sin(frameCount * 0.25)) * s(5) : 0;
  const sit = isSitting ? s(8) : 0;

  if (!spriteCache[agent.sprite]) {
    const img = new Image();
    img.src = "/static/assets/" + agent.sprite;
    img.onerror = () => {
      img.failed = true;
    };
    spriteCache[agent.sprite] = img;
  }

  const img = spriteCache[agent.sprite];
  const destX = screenX - drawW / 2;
  const destY = screenY - drawH + s(12) - bob + sit;

  if (img && img.complete && !img.failed && img.width > 0) {
    let sx = 0,
      sw = img.width;
    if (img.width > 100) {
      sw = img.width / 8;
      sx = sw;
    }
    ctx.drawImage(img, sx, 0, sw, img.height, destX, destY, drawW, drawH);
  } else {
    ctx.fillStyle = agent.color;
    ctx.fillRect(screenX - s(9), destY + s(20), s(18), s(22));
    ctx.fillStyle = "#fde047";
    ctx.fillRect(screenX - s(8), destY + s(4), s(16), s(16));
  }

  // Crisp Nameplate
  const tagW = s(54),
    tagH = s(13);
  ctx.fillStyle = "rgba(15, 23, 42, 0.92)";
  ctx.fillRect(screenX - tagW / 2, destY - s(14), tagW, tagH);
  ctx.strokeStyle = agent.color;
  ctx.lineWidth = 1;
  ctx.strokeRect(screenX - tagW / 2, destY - s(14), tagW, tagH);

  ctx.fillStyle = agent.color;
  ctx.font = `bold ${Math.max(8, Math.round(s(8.5)))}px 'JetBrains Mono', monospace`;
  ctx.textAlign = "center";
  ctx.fillText(agent.name.toUpperCase(), screenX, destY - s(4.5));

  if (showBubbles && agent.bubble_text) {
    drawTooltipBadge(
      screenX,
      destY - s(17),
      agent.bubble_text,
      "#ffffff",
      "#0f172a",
      "#0f172a",
    );
  }
}

// =========================================================
// 3. PHYSICS, RELAY HANDOFF WALKING & RENDER LOOP
// =========================================================

const WALKWAY_SPOTS = [
  [2.5, 6.2],
  [3.0, 9.0],
  [5.2, 8.8],
  [6.2, 5.8],
  [8.6, 8.8],
  [9.2, 5.2],
  [2.2, 8.2],
];

function updateAgents() {
  frameCount++;

  Object.values(officeState.agents).forEach((ag) => {
    if (ag.state === "busy") {
      ag.targetX = ag.desk.x;
      ag.targetY = ag.desk.y;
    } else if (ag.state === "handoff_to_sug") {
      ag.targetX = 6;
      ag.targetY = 7;
    } else if (ag.state === "handoff_to_dev") {
      ag.targetX = 6;
      ag.targetY = 3;
    } else if (ag.state === "handoff_to_rev") {
      ag.targetX = 9;
      ag.targetY = 3;
    } else if (ag.state === "walk_printer") {
      ag.targetX = 3;
      ag.targetY = 5;
    } else {
      const dist = Math.hypot(ag.targetX - ag.x, ag.targetY - ag.y);
      if (dist < 0.1) {
        ag.roamTimer--;
        if (ag.roamTimer <= 0) {
          const spot = WALKWAY_SPOTS[Math.floor(Math.random() * WALKWAY_SPOTS.length)];
          ag.targetX = spot[0];
          ag.targetY = spot[1];
          ag.roamTimer = Math.floor(Math.random() * 180) + 90;
        }
      }
    }

    const dx = ag.targetX - ag.x;
    const dy = ag.targetY - ag.y;
    const d = Math.hypot(dx, dy);

    if (d > 0.05) {
      const speed = ag.state === "idle" ? 0.024 : 0.055;
      ag.x += (dx / d) * speed;
      ag.y += (dy / d) * speed;
      ag.isMoving = true;
    } else {
      ag.x = ag.targetX;
      ag.y = ag.targetY;
      ag.isMoving = false;
    }
  });
}

function renderCanvas() {
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  clickableRegions = [];

  drawWallsAndFloor();

  const renderList = [];
  OFFICE_PROPS.forEach((p) =>
    renderList.push({ depth: p.x + p.y, type: "prop", data: p }),
  );

  Object.values(officeState.agents).forEach((ag) => {
    const isSitting = ag.state === "busy" && !ag.isMoving;
    if (!isSitting) {
      renderList.push({ depth: ag.x + ag.y + 0.15, type: "agent", data: ag });
    }
  });

  renderList.sort((a, b) => a.depth - b.depth);

  renderList.forEach((item) => {
    if (item.type === "prop") {
      const p = item.data;
      if (p.type === "desk") drawWorkstation(p);
      else if (p.type === "printer") drawPrinter(p);
      else if (p.type === "bookshelf") drawBookshelf(p);
      else if (p.type === "partition") drawPartition(p);
      else if (p.type === "plant") drawPlant(p);
      else drawSimpleProp(p);
    } else {
      const ag = item.data;
      const iso = toIso(ag.x, ag.y);
      drawAgentSprite(ag, iso.x, iso.y, false);
    }
  });

  drawCeilingLights();
}

function gameLoop() {
  updateAgents();
  renderCanvas();
  requestAnimationFrame(gameLoop);
}

// =========================================================
// 4. MODALS: DESKTOP VIEWER, PRINTER VIEWER & AGENT TUNING
// =========================================================

function openDesktopModal(agentId) {
  const d = officeState.desktops[agentId];
  if (!d) return;

  activeDesktopAgentId = agentId;
  if (officeState.agents[agentId]) {
    officeState.agents[agentId].desktopReady = false;
  }

  document.getElementById("desktop-modal-title").textContent =
    `🖥️ ${d.owner.toUpperCase()} // VIRTUAL DESKTOP`;
  document.getElementById("desktop-modal-role").textContent = `Role: ${d.role}`;
  document.getElementById("desktop-modal-file").textContent =
    `File: ${d.active_file}`;
  document.getElementById("desktop-modal-time").textContent =
    `Updated: ${d.updated_at}`;
  document.getElementById("desktop-modal-code").textContent = d.content;

  const dlLink = document.getElementById("download-desktop-link");
  if (dlLink) {
    dlLink.href = `/download/desktop/${encodeURIComponent(agentId)}`;
  }

  document.getElementById("desktop-modal").style.display = "flex";
  updateHUD();
}

function openPrinterModal() {
  fetch("/api/printer/ack", { method: "POST" });
  officeState.printer.has_new = false;

  const listEl = document.getElementById("printer-file-list");
  listEl.innerHTML = "";

  const queue = officeState.printer.queue || [];
  if (queue.length === 0) {
    listEl.innerHTML =
      '<div style="color:#64748b;font-family:JetBrains Mono,monospace;font-size:12px;">Print queue empty.</div>';
  } else {
    queue.forEach((item, idx) => {
      const div = document.createElement("div");
      div.className = `print-file-item ${idx === 0 ? "active" : ""}`;
      div.innerHTML = `<strong>📄 ${item.filename}</strong><br><small>${item.author} • ${item.timestamp}</small>`;
      div.addEventListener("click", () => {
        document
          .querySelectorAll(".print-file-item")
          .forEach((el) => el.classList.remove("active"));
        div.classList.add("active");
        selectPrintedFile(item);
      });
      listEl.appendChild(div);
    });
    selectPrintedFile(queue[0]);
  }

  document.getElementById("printer-modal").style.display = "flex";
  updateHUD();
}

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function selectPrintedFile(item) {
  document.getElementById("printer-file-name").textContent =
    `File: ${item.filename}`;
  document.getElementById("printer-file-author").textContent =
    `Pipeline: ${item.author}`;
  document.getElementById("printer-file-code").textContent = item.content;
  document.getElementById("download-printer-link").href =
    `/download/${encodeURIComponent(item.filename)}`;
}

// =========================================================
// 5. BACKEND POLLING, @MENTIONS & UI BINDINGS
// =========================================================

async function pollServer() {
  try {
    const res = await fetch(`/api/poll?since=${lastEventId}`);
    const data = await res.json();

    officeState.desktops = data.desktops || officeState.desktops;
    officeState.printer = data.printer || officeState.printer;

    if (data.events && data.events.length > 0) {
      const chatHist = document.getElementById("chat-history");

      data.events.forEach((ev) => {
        lastEventId = Math.max(lastEventId, ev.id);

        const div = document.createElement("div");
        div.className = `chat-msg ${ev.type}`;
        div.innerHTML = `<strong>[${escapeHtml(ev.sender)}]</strong> ${escapeHtml(ev.message)}`;
        chatHist.appendChild(div);
        chatHist.scrollTop = chatHist.scrollHeight;

        officeState.logs.unshift(`[${ev.sender}] ${ev.message}`);

        const stageMatch = (ev.message || "").match(/\[STAGE (\d+)\/(\d+)\]/i);
        if (stageMatch) {
          const cur = parseInt(stageMatch[1], 10);
          const tot = Math.max(1, parseInt(stageMatch[2], 10));
          pipelineProgress = Math.round((cur / tot) * 90);
          pipelineLabel = `STAGE ${cur}/${tot} // ACTIVE`;
        } else if (ev.type === "complete") {
          pipelineProgress = 100;
          pipelineLabel = "DELIVERABLE READY";
        } else if (ev.type === "user") {
          pipelineProgress = 15;
          pipelineLabel = "ADMIN // ROUTING";
        }

        if (ev.agent_states) {
          Object.entries(ev.agent_states).forEach(([agId, st]) => {
            const ag = officeState.agents[agId];
            if (ag) {
              if (st.state) ag.state = st.state;
              if (st.bubble !== undefined) ag.bubble_text = st.bubble;
              if (st.desktop_ready) ag.desktopReady = true;
              ag.current_task = ev.message.slice(0, 28) + "...";
            }
          });
        }
      });
      updateHUD();
    }
  } catch (e) {
    console.error("Poll error:", e);
  }
}

function updateHUD() {
  const container = document.getElementById("agent-info-container");
  container.innerHTML = "";
  let busyCount = 0;

  Object.values(officeState.agents).forEach((ag) => {
    if (ag.state !== "idle") busyCount++;
    const card = document.createElement("div");
    card.className = `agent-card ${ag.state !== "idle" ? "busy" : ""}`;
    card.innerHTML = `
            <div class="agent-card-top">
                <span style="color:${ag.color}">${ag.name}</span>
                <span class="agent-badge ${ag.state !== "idle" ? "busy" : ""}">${ag.state.toUpperCase()}</span>
            </div>
            <div class="agent-role">${ag.role} // ${ag.desktopReady ? "🟢 FILE READY" : ag.current_task}</div>
        `;
    card.addEventListener("click", () => openDesktopModal(ag.id));
    container.appendChild(card);

    const dockBtn = document.getElementById(`dock-btn-${ag.id}`);
    const dot = document.getElementById(`dot-${ag.id}`);
    if (dockBtn && dot) {
      dockBtn.classList.toggle("ready", !!ag.desktopReady);
      dot.classList.toggle("ready", !!ag.desktopReady);
    }
  });

  // Render any dynamically registered plugin agents present in desktops (e.g. summarizer, video_editor)
  Object.values(officeState.desktops || {}).forEach((desk) => {
    if (officeState.agents[desk.agent_id]) return;
    const isBusy = desk.status && desk.status !== "IDLE" && desk.status !== "READY";
    if (isBusy) busyCount++;
    const card = document.createElement("div");
    card.className = `agent-card ${isBusy ? "busy" : ""}`;
    card.innerHTML = `
            <div class="agent-card-top">
                <span style="color:#f472b6">${escapeHtml(desk.owner)}</span>
                <span class="agent-badge ${isBusy ? "busy" : ""}">${escapeHtml(desk.status || "IDLE")}</span>
            </div>
            <div class="agent-role">${escapeHtml(desk.role)} // ${escapeHtml(desk.active_file || "Standby")}</div>
        `;
    card.addEventListener("click", () => openDesktopModal(desk.agent_id));
    container.appendChild(card);
  });

  const printBtn = document.getElementById("dock-btn-printer");
  const printLabel = document.getElementById("printer-dock-label");
  if (printBtn && printLabel) {
    const count = (officeState.printer.queue || []).length;
    printBtn.classList.toggle("glow", !!officeState.printer.has_new);
    printLabel.textContent = officeState.printer.has_new
      ? `🖨️ NEW FILE PRINTED! CLICK TO VIEW (${count})`
      : `🖨️ LASER PRINTER QUEUE (${count} FILES)`;
  }

  const tbody = document.getElementById("log-table-body");
  tbody.innerHTML = "";
  officeState.logs.slice(0, 20).forEach((log, i) => {
    const m = log.match(/\[(.*?)\] (.*)/);
    const tr = document.createElement("tr");
    const senderTxt = escapeHtml(m ? m[1] : "SYS");
    const msgTxt = escapeHtml(m ? m[2] : log);
    tr.innerHTML = `<td>${String(i + 1).padStart(2, "0")}</td><td>${senderTxt}</td><td>${msgTxt}</td>`;
    tbody.appendChild(tr);
  });

  const sprintFill = document.getElementById("sprint-meter-fill");
  const hudLabel = document.getElementById("hud-status-label");
  const logFill = document.getElementById("log-progress-fill");
  if (sprintFill) {
    const pct = busyCount > 0 ? Math.max(pipelineProgress, Math.min(95, busyCount * 30)) : pipelineProgress;
    sprintFill.style.width = `${pct}%`;
  }
  if (hudLabel) {
    hudLabel.textContent = busyCount > 0 ? `${pipelineLabel} (${busyCount} ACTIVE)` : pipelineLabel;
  }
  if (logFill) {
    const logPct = Math.min(100, Math.max(15, officeState.logs.length * 4));
    logFill.style.width = `${logPct}%`;
  }
}

async function openTuningModal() {
  const modal = document.getElementById("agent-tuning-modal");
  const select = document.getElementById("tuning-agent-select");
  const statusEl = document.getElementById("tuning-status");
  if (!modal || !select) return;

  statusEl.textContent = "Loading agent configs...";
  modal.style.display = "flex";

  try {
    const res = await fetch("/api/agents");
    const data = await res.json();
    agentConfigsCache = {};
    select.innerHTML = "";
    (data.agents || []).forEach((ag) => {
      agentConfigsCache[ag.agent_id] = ag;
      const opt = document.createElement("option");
      opt.value = ag.agent_id;
      opt.textContent = `${ag.owner} — ${ag.role}`;
      select.appendChild(opt);
    });
    populateTuningFields(select.value);
    statusEl.textContent = "Ready. Changes apply immediately & persist.";
  } catch (err) {
    statusEl.textContent = `Error loading configs: ${err}`;
  }
}

function populateTuningFields(agentId) {
  const cfg = agentConfigsCache[agentId];
  if (!cfg) return;
  const modelSelect = document.getElementById("tuning-model");
  const models = Array.isArray(cfg.available_models) ? [...cfg.available_models] : [];
  if (cfg.model && !models.includes(cfg.model)) {
    models.unshift(cfg.model);
  }
  modelSelect.innerHTML = "";
  models.forEach((m) => {
    const opt = document.createElement("option");
    opt.value = m;
    opt.textContent = m;
    modelSelect.appendChild(opt);
  });
  modelSelect.value = cfg.model || models[0] || "";
  document.getElementById("tuning-temp").value = cfg.temperature ?? 0.4;
  document.getElementById("tuning-temp-val").textContent = Number(cfg.temperature ?? 0.4).toFixed(2);
  document.getElementById("tuning-prompt").value = cfg.system_prompt || "";
}

async function saveTuningConfig() {
  const agentId = document.getElementById("tuning-agent-select").value;
  const model = document.getElementById("tuning-model").value.trim();
  const temperature = parseFloat(document.getElementById("tuning-temp").value);
  const system_prompt = document.getElementById("tuning-prompt").value.trim();
  const statusEl = document.getElementById("tuning-status");

  const res = await fetch(`/api/agents/${encodeURIComponent(agentId)}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ model, temperature, system_prompt }),
  });
  const data = await res.json();
  if (res.ok && data.agent) {
    agentConfigsCache[agentId] = data.agent;
    statusEl.textContent = `Saved config for ${data.agent.name}!`;
  } else {
    statusEl.textContent = data.error || "Failed to save config.";
  }
}

async function resetTuningConfig() {
  const agentId = document.getElementById("tuning-agent-select").value;
  const statusEl = document.getElementById("tuning-status");
  const res = await fetch(`/api/agents/${encodeURIComponent(agentId)}/reset`, {
    method: "POST",
  });
  const data = await res.json();
  if (res.ok && data.agent) {
    agentConfigsCache[agentId] = data.agent;
    populateTuningFields(agentId);
    statusEl.textContent = `Reset ${data.agent.name} to defaults.`;
  }
}

function setupMentionAutocomplete() {
  const input = document.getElementById("chat-prompt-input");
  const popup = document.getElementById("mention-popup");

  input.addEventListener("input", () => {
    const val = input.value;
    const atIndex = val.lastIndexOf("@");

    if (atIndex !== -1 && (atIndex === 0 || val[atIndex - 1] === " ")) {
      const query = val.slice(atIndex + 1).toLowerCase();
      if (!query.includes(" ")) {
        const matches = MENTION_ROSTER.filter(
          (m) =>
            m.handle.slice(1).startsWith(query) ||
            m.title.toLowerCase().includes(query),
        );
        if (matches.length > 0) {
          popup.innerHTML = "";
          matches.forEach((item) => {
            const row = document.createElement("div");
            row.className = "mention-item";
            row.innerHTML = `<strong>${item.handle}</strong> <span>${item.title}</span>`;
            row.addEventListener("click", () => {
              input.value = val.slice(0, atIndex) + item.handle + " ";
              popup.style.display = "none";
              input.focus();
            });
            popup.appendChild(row);
          });
          popup.style.display = "block";
          return;
        }
      }
    }
    popup.style.display = "none";
  });
}

async function sendChatMessage() {
  const input = document.getElementById("chat-prompt-input");
  const msg = input.value.trim();
  if (!msg) return;

  input.value = "";
  document.getElementById("mention-popup").style.display = "none";

  const res = await fetch("/api/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message: msg }),
  });
  if (!res.ok) {
    const errData = await res.json().catch(() => ({}));
    const chatHist = document.getElementById("chat-history");
    const div = document.createElement("div");
    div.className = "chat-msg system";
    div.textContent = `[SYSTEM] ${errData.error || `Request failed (${res.status})`}`;
    chatHist.appendChild(div);
    chatHist.scrollTop = chatHist.scrollHeight;
  }
  pollServer();
}

window.addEventListener("DOMContentLoaded", () => {
  canvas = document.getElementById("isometric-canvas");
  ctx = canvas.getContext("2d");

  canvas.addEventListener("mousedown", (e) => {
    isDragging = true;
    dragMoved = false;
    dragStartX = e.clientX - camX;
    dragStartY = e.clientY - camY;
  });

  canvas.addEventListener(
    "wheel",
    (e) => {
      e.preventDefault();
      const delta = e.deltaY < 0 ? 0.08 : -0.08;
      camZoom = Math.min(1.6, Math.max(0.7, camZoom + delta));
    },
    { passive: false },
  );

  window.addEventListener("mousemove", (e) => {
    const rect = canvas.getBoundingClientRect();
    const scaleX = canvas.width / rect.width;
    const scaleY = canvas.height / rect.height;
    const mx = (e.clientX - rect.left) * scaleX;
    const my = (e.clientY - rect.top) * scaleY;

    if (isDragging) {
      dragMoved = true;
      camX = e.clientX - dragStartX;
      camY = e.clientY - dragStartY;
      return;
    }

    const hit = clickableRegions.find(
      (r) => mx >= r.x && mx <= r.x + r.w && my >= r.y && my <= r.y + r.h,
    );
    canvas.style.cursor = hit ? "pointer" : "grab";
  });

  window.addEventListener("mouseup", (e) => {
    if (isDragging && !dragMoved) {
      const rect = canvas.getBoundingClientRect();
      const scaleX = canvas.width / rect.width;
      const scaleY = canvas.height / rect.height;
      const mx = (e.clientX - rect.left) * scaleX;
      const my = (e.clientY - rect.top) * scaleY;

      const hit = clickableRegions.find(
        (r) => mx >= r.x && mx <= r.x + r.w && my >= r.y && my <= r.y + r.h,
      );
      if (hit) {
        if (hit.type === "desktop") openDesktopModal(hit.agentId);
        else if (hit.type === "printer") openPrinterModal();
      }
    }
    isDragging = false;
  });

  document
    .getElementById("chat-send-btn")
    .addEventListener("click", sendChatMessage);
  document
    .getElementById("chat-prompt-input")
    .addEventListener("keydown", (e) => {
      if (e.key === "Enter") sendChatMessage();
    });
  setupMentionAutocomplete();

  document.querySelectorAll(".desktop-btn").forEach((btn) => {
    btn.addEventListener("click", () =>
      openDesktopModal(btn.getAttribute("data-agent")),
    );
  });
  document
    .getElementById("dock-btn-printer")
    .addEventListener("click", openPrinterModal);

  document
    .getElementById("close-desktop-modal")
    .addEventListener("click", () => {
      document.getElementById("desktop-modal").style.display = "none";
    });
  document
    .getElementById("close-printer-modal")
    .addEventListener("click", () => {
      document.getElementById("printer-modal").style.display = "none";
    });
  document.getElementById("copy-desktop-code").addEventListener("click", () => {
    navigator.clipboard.writeText(
      document.getElementById("desktop-modal-code").textContent,
    );
  });
  document.getElementById("spool-desktop-btn")?.addEventListener("click", async () => {
    if (!activeDesktopAgentId) return;
    await fetch(`/api/printer/spool/${encodeURIComponent(activeDesktopAgentId)}`, {
      method: "POST",
    });
    pollServer();
  });
  document.getElementById("copy-printer-code").addEventListener("click", () => {
    navigator.clipboard.writeText(
      document.getElementById("printer-file-code").textContent,
    );
  });

  document.getElementById("btn-pan-left").addEventListener("click", () => {
    camX += 50;
  });
  document.getElementById("btn-pan-right").addEventListener("click", () => {
    camX -= 50;
  });
  document.getElementById("btn-zoom-in")?.addEventListener("click", () => {
    camZoom = Math.min(1.6, camZoom + 0.1);
  });
  document.getElementById("btn-zoom-out")?.addEventListener("click", () => {
    camZoom = Math.max(0.7, camZoom - 0.1);
  });
  document.getElementById("btn-min-bubbles").addEventListener("click", () => {
    showBubbles = !showBubbles;
  });
  document.getElementById("btn-center-view").addEventListener("click", () => {
    camX = 0;
    camY = 24;
    camZoom = 1.05;
  });
  document.getElementById("btn-clear-term").addEventListener("click", () => {
    document.getElementById("chat-history").innerHTML =
      '<div class="chat-msg system">&gt;&gt; CHAT CLEARED.</div>';
  });

  document.getElementById("btn-open-tuning")?.addEventListener("click", openTuningModal);
  document.getElementById("close-tuning-modal")?.addEventListener("click", () => {
    document.getElementById("agent-tuning-modal").style.display = "none";
  });
  document.getElementById("tuning-agent-select")?.addEventListener("change", (e) => {
    populateTuningFields(e.target.value);
  });
  document.getElementById("tuning-temp")?.addEventListener("input", (e) => {
    document.getElementById("tuning-temp-val").textContent = Number(e.target.value).toFixed(2);
  });
  document.getElementById("btn-save-agent")?.addEventListener("click", saveTuningConfig);
  document.getElementById("btn-reset-agent")?.addEventListener("click", resetTuningConfig);

  updateHUD();
  setInterval(pollServer, 1000);
  requestAnimationFrame(gameLoop);
});
