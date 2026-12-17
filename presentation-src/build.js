const pptxgen = require("pptxgenjs");
const React = require("react");
const ReactDOMServer = require("react-dom/server");
const sharp = require("sharp");
const fa = require("react-icons/fa");
const path = require("path");

const SKILL = "/home/haris/.claude/skills/synced/3f038fb0-cd81-4a6d-a475-fd84beffe9f8_080e5a4f-1ce4-4a6c-9893-5354e4132e9f/pptx";
const { applyTheme } = require(SKILL + "/scripts/apply_theme.js");

const G = "/home/haris/ai-interviewer/smarthire-documentation-ch1-7/graphics/";
const D = __dirname + "/";
const OUT = process.argv[2] || D + "SmartHire_Final_Presentation.pptx";

// NUML navy + gold, white slides like the template
const THEME = {
  name: "SmartHire NUML",
  headFontFace: "Arial",
  bodyFontFace: "Arial",
  colors: {
    dk1: "1A1A1A", lt1: "FFFFFF", dk2: "1F2A6B", lt2: "EEF1F8",
    accent1: "1F2A6B", accent2: "E8B923", accent3: "3D5AA8", accent4: "2E8B57",
    accent5: "C0392B", accent6: "6B7280", hlink: "3D5AA8", folHlink: "6B7280",
  },
};
const HEX = { navy: "1F2A6B", gold: "E8B923", tint: "EEF1F8", grid: "D9DEEA", mid: "3D5AA8", grey: "6B7280", green: "2E8B57" };

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13.33 x 7.5
pres.title = "SmartHire: Intelligent AI Interview Simulator";
pres.author = "Areeba Nasir, Amra Arshad, Imaan Saghir";
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
const C = pres.SchemeColor;
const W = 13.333;

async function icon(Comp, color = "#FFFFFF") {
  const svg = ReactDOMServer.renderToStaticMarkup(React.createElement(Comp, { color, size: 256 }));
  const buf = await sharp(Buffer.from(svg)).resize(256, 256).png().toBuffer();
  return "image/png;base64," + buf.toString("base64");
}

// ---------------- layouts ----------------
// Geometry measured from presentation_template.pdf (960 x 540 pt = 13.33 x 7.5 in):
// white slides, NUML logo 1.65 x 1.63 in (top-left on the title slide, top-right on
// content slides), titles in Arial (60 pt title slide, 44 pt content), body in Arial.
const LOGO_W = 1.65, LOGO_H = 1.63;
pres.defineSlideMaster({
  title: "TITLE",
  background: { color: "FFFFFF" },
  objects: [
    { image: { path: G + "NUMLLogo.png", x: 0.85, y: 0.26, w: LOGO_W, h: LOGO_H } },
    { placeholder: { options: { name: "title", type: "title", x: 0.5, y: 2.72, w: 12.33, h: 1.2, align: "center", valign: "middle", fontSize: 60, fontFace: "Arial", color: "000000", margin: 0 }, text: "" } },
  ],
});
pres.defineSlideMaster({
  title: "CONTENT",
  background: { color: "FFFFFF" },
  objects: [
    { image: { path: G + "NUMLLogo.png", x: 11.1, y: 0.18, w: LOGO_W, h: LOGO_H } },
    { placeholder: { options: { name: "title", type: "title", x: 1.01, y: 0.65, w: 9.9, h: 0.9, align: "left", valign: "middle", fontSize: 44, fontFace: "Arial", color: "000000", margin: 0 }, text: "" } },
  ],
});

// Content-slide bodies below were laid out for a body area starting at y = 1.5 in;
// the template's larger header puts the body at ~1.95 in, so shift every body object down.
const DY = 0.4;
function shifted(s) {
  const sh = (o) => (o && typeof o.y === "number" ? { ...o, y: o.y + DY } : o);
  return {
    addText: (t, o) => s.addText(t, o && o.placeholder ? o : sh(o)),
    addShape: (t, o) => s.addShape(t, sh(o)),
    addImage: (o) => s.addImage(sh(o)),
    addTable: (r, o) => s.addTable(r, sh(o)),
    addChart: (t, d, o) => s.addChart(t, d, sh(o)),
    addNotes: (n) => s.addNotes(n),
  };
}
function content(section, num, title) {
  const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: section });
  s.addText(title, { placeholder: "title" });
  return shifted(s);
}
function card(s, x, y, w, h, name, fill = HEX.tint) {
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.08, fill: { color: fill }, line: { color: fill }, objectName: name });
}
async function iconCircle(s, Comp, x, y, d = 0.62, fill = C.accent1) {
  s.addShape(pres.shapes.OVAL, { x, y, w: d, h: d, fill: { color: fill }, line: { color: fill }, objectName: "Icon circle" });
  s.addImage({ data: await icon(Comp), x: x + d * 0.24, y: y + d * 0.24, w: d * 0.52, h: d * 0.52, altText: "icon" });
}
function fitImage(s, file, pw, ph, bx, by, bw, bh, alt) {
  const r = Math.min(bw / pw, bh / ph);
  const w = pw * r, h = ph * r;
  const x = bx + (bw - w) / 2, y = by + (bh - h) / 2;
  s.addShape(pres.shapes.RECTANGLE, { x: x - 0.04, y: y - 0.04, w: w + 0.08, h: h + 0.08, fill: { color: "FFFFFF" }, line: { color: HEX.grid, width: 1 }, shadow: { type: "outer", color: "000000", opacity: 0.15, blur: 6, offset: 2, angle: 90 }, objectName: "Image frame" });
  s.addImage({ path: file, x, y, w, h, altText: alt });
  return { x, y, w, h };
}
function caption(s, text, x, y, w) {
  s.addText(text, { x, y, w, h: 0.3, fontSize: 12, italic: true, color: "6B7280", align: "center", margin: 0, isTextBox: true });
}
function bullets(items, opts = {}) {
  return items.map((t, i) => {
    const runs = Array.isArray(t) ? t : [{ text: t }];
    return runs.map((r, j) => ({ text: r.text, options: { bullet: j === 0 ? { indent: 18 } : undefined, bold: r.bold, color: r.color, breakLine: j === runs.length - 1 && i < items.length - 1, ...opts } }));
  }).flat();
}

(async () => {
  // ============ 1. Title ============
  pres.addSection({ title: "Title" });
  let s = pres.addSlide({ masterName: "TITLE", sectionTitle: "Title" });
  s.addText("FYP Final Presentation", { placeholder: "title" });
  s.addText("SmartHire: Intelligent AI Interview Simulator", { x: 0.5, y: 4.05, w: 12.33, h: 0.6, fontSize: 28, fontFace: "Arial", align: "center", valign: "middle", color: "000000", margin: 0, isTextBox: true });
  s.addText([
    { text: "Areeba Nasir (RCF-50099)  ·  Amra Arshad (RCF-50062)  ·  Imaan Saghir (RCF-50109)", options: { breakLine: true } },
    { text: "Supervisor: ", options: { bold: true } }, { text: "Sobia Yousuf", options: { breakLine: true } },
    { text: "BS Software Engineering  ·  National University of Modern Languages, Rawalpindi" },
  ], { x: 0.5, y: 5.05, w: 12.33, h: 1.3, fontSize: 18, fontFace: "Arial", align: "center", valign: "top", color: "000000", lineSpacing: 30, margin: 0, isTextBox: true });
  s.addNotes("Introduce the team, the supervisor and the project: SmartHire, an AI interview simulator.");

  // ============ 2. Contents (template wording) ============
  pres.addSection({ title: "Contents" });
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Contents" });
  s.addText("Contents", { placeholder: "title" });
  const toc = [
    ["Introduction", "Background, motivation, objectives"],
    ["Problem Statement", "Defined problem, scope, significance"],
    ["Literature Review", "Existing solutions, identified gaps"],
    ["Requirements Specification", "Functionality and quality attributes of system"],
    ["Modeling", "UML diagrams, ER diagrams, system flowcharts"],
    ["Implementation", "Key modules, screenshots/demos"],
    ["References", "Cited sources"],
  ];
  toc.forEach(([h, d], i) => {
    const y = 1.904 + i * 0.5;
    s.addText(`${i + 1}.`, { x: 0.917, y, w: 0.45, h: 0.5, fontSize: 20, bold: true, fontFace: "Arial", color: "000000", valign: "middle", margin: 0, isTextBox: true });
    s.addText([{ text: h, options: { bold: true } }, { text: " – " + d }], { x: 1.385, y, w: 11.2, h: 0.5, fontSize: 20, fontFace: "Arial", color: "000000", valign: "middle", margin: 0, isTextBox: true });
  });

  // ============ 3. Introduction ============
  const S1 = "Introduction";
  pres.addSection({ title: S1 });
  s = content(S1, 1, "Background: what SmartHire is");
  s.addText("A web-based virtual interviewer that reads the candidate's resume, asks personalised HR, technical and behavioural questions in English or Urdu, listens to spoken answers and reports how the candidate can improve.", { x: 0.75, y: 1.5, w: 11.8, h: 0.95, fontSize: 18, color: C.text1, margin: 0, isTextBox: true });
  const flow = [[fa.FaFileAlt, "Upload resume", "PDF / DOCX parsed into skills, education, projects"], [fa.FaRobot, "AI questions", "LLM writes questions about the candidate's own work"], [fa.FaMicrophone, "Answer by voice", "Whisper transcribes the answer locally"], [fa.FaChartLine, "Analysis", "Answer quality, pace, filler words, pauses"], [fa.FaClipboardCheck, "Feedback", "Results and history to track progress"]];
  for (let i = 0; i < flow.length; i++) {
    const x = 0.75 + i * 2.43;
    card(s, x, 2.9, 2.13, 3.2, "Flow step card");
    await iconCircle(s, flow[i][0], x + 0.7, 3.15, 0.72);
    s.addText(flow[i][1], { x: x + 0.1, y: 4.05, w: 1.93, h: 0.45, fontSize: 16, bold: true, color: C.text2, align: "center", margin: 0, isTextBox: true });
    s.addText(flow[i][2], { x: x + 0.15, y: 4.55, w: 1.83, h: 1.3, fontSize: 14, color: C.text1, align: "center", valign: "top", margin: 0, isTextBox: true });
    if (i < flow.length - 1) s.addShape(pres.shapes.RIGHT_ARROW, { x: x + 2.15, y: 4.3, w: 0.26, h: 0.35, fill: { color: HEX.gold }, line: { color: HEX.gold }, objectName: "Flow arrow" });
  }
  s.addText("Built with React + FastAPI + MongoDB; orchestrates pre-trained models (LLM, Whisper) instead of training new ones.", { x: 0.75, y: 6.4, w: 11.8, h: 0.4, fontSize: 14, italic: true, color: "6B7280", margin: 0, isTextBox: true });

  s = content(S1, 1, "Motivation");
  s.addText("Many students know their subject but under-perform in interviews because of nervousness, limited practice and no objective feedback.", { x: 0.75, y: 1.5, w: 11.8, h: 0.8, fontSize: 18, color: C.text1, margin: 0, isTextBox: true });
  const mot = [[fa.FaClock, "Practice any time", "Realistic, repeatable interview practice at low cost"], [fa.FaUserTie, "Personalised", "Questions built from the candidate's own resume"], [fa.FaWaveSquare, "How, not only what", "Measure filler words, pace and pauses in each answer"], [fa.FaLanguage, "English and Urdu", "Almost every AI interview tool is English only"]];
  for (let i = 0; i < 4; i++) {
    const x = 0.75 + (i % 2) * 5.95, y = 2.55 + Math.floor(i / 2) * 2.0;
    card(s, x, y, 5.65, 1.75, "Motivation card");
    await iconCircle(s, mot[i][0], x + 0.3, y + 0.5, 0.75);
    s.addText(mot[i][1], { x: x + 1.3, y: y + 0.3, w: 4.15, h: 0.45, fontSize: 18, bold: true, color: C.text2, margin: 0, isTextBox: true });
    s.addText(mot[i][2], { x: x + 1.3, y: y + 0.8, w: 4.15, h: 0.75, fontSize: 15, color: C.text1, valign: "top", margin: 0, isTextBox: true });
  }

  s = content(S1, 1, "Objectives");
  const objs = [
    ["Resume analysis", "Extract skills, education, experience and projects from PDF and DOCX resumes with at least 90% accuracy."],
    ["Adaptive AI interview", "Use an LLM for personalised HR, technical and behavioural interviews in English and Urdu, with follow-ups and a fallback question bank."],
    ["Delivery analysis", "Speech-to-text with fluency metrics (filler words, pace, pauses) and webcam measures of eye contact, emotions and stress."],
    ["Scores and feedback", "A confidence scoring engine and report generator that turn the metrics into clear scores and an improvement plan."],
  ];
  objs.forEach(([h, d], i) => {
    const y = 1.6 + i * 1.32;
    s.addText(String(i + 1).padStart(2, "0"), { x: 0.75, y, w: 1.1, h: 1.05, fontSize: 44, bold: true, color: C.accent2, fontFace: "Arial", valign: "middle", margin: 0, isTextBox: true });
    card(s, 1.9, y, 10.65, 1.1, "Objective card");
    s.addText([{ text: h, options: { bold: true, color: C.text2, fontSize: 18, breakLine: true } }, { text: d, options: { fontSize: 15, color: C.text1 } }], { x: 2.15, y, w: 10.2, h: 1.1, valign: "middle", margin: 0, isTextBox: true });
  });

  // ============ 4. Problem statement ============
  const S2 = "Problem Statement";
  pres.addSection({ title: S2 });
  s = content(S2, 2, "Defined problem");
  card(s, 0.75, 1.55, 5.6, 5.2, "Problem statement card", HEX.navy);
  s.addText([{ text: "Problem statement", options: { bold: true, fontSize: 20, color: C.accent2, breakLine: true } }, { text: "Students and fresh graduates struggle in interviews because they lack realistic practice, confidence in communication and meaningful feedback. Existing preparation ignores delivery, is not personalised, does not adapt to answer quality and does not support Urdu, so candidates never learn which weaknesses to fix.", options: { fontSize: 17, color: C.background1 } }], { x: 1.05, y: 1.8, w: 5.0, h: 4.7, valign: "top", margin: 0, paraSpaceAfter: 10, isTextBox: true });
  const gaps = [[fa.FaQuestionCircle, "Static questions", "Fixed lists that ignore the candidate's background"], [fa.FaEyeSlash, "Delivery ignored", "No measure of fluency, filler words, eye contact or stress"], [fa.FaSyncAlt, "No adaptation", "Difficulty does not follow the quality of the answers"], [fa.FaGlobeAsia, "English only", "Urdu-speaking students are left out"]];
  for (let i = 0; i < 4; i++) {
    const y = 1.55 + i * 1.33;
    await iconCircle(s, gaps[i][0], 6.75, y + 0.2, 0.7, C.accent3);
    s.addText([{ text: gaps[i][1], options: { bold: true, fontSize: 18, color: C.text2, breakLine: true } }, { text: gaps[i][2], options: { fontSize: 15, color: C.text1 } }], { x: 7.7, y, w: 4.9, h: 1.1, valign: "middle", margin: 0, isTextBox: true });
  }

  s = content(S2, 2, "Scope");
  const scope = [
    ["In scope", HEX.green, ["Web app: registration, login, profile, resume storage", "Resume analysis from PDF / DOCX", "Adaptive AI interview in English and Urdu", "Voice answers with fluency metrics", "Interview history and results"]],
    ["Out of scope", "C0392B", ["Native Android / iOS or VR interviews", "Real recruiters, job applications, certification", "Other languages, group interviews, coding tests", "Clinical diagnosis of stress or anxiety"]],
    ["Limitations", HEX.grey, ["Personalised questions depend on the kie.ai LLM (question bank as fallback)", "Urdu speech recognition is less accurate on CPU-only machines", "Webcam analysis needs a camera and good light"]],
  ];
  scope.forEach(([h, col, items], i) => {
    const x = 0.75 + i * 4.0;
    card(s, x, 1.55, 3.75, 5.25, "Scope column");
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: x + 0.25, y: 1.8, w: 3.25, h: 0.55, rectRadius: 0.08, fill: { color: col }, line: { color: col }, objectName: "Scope header" });
    s.addText(h, { x: x + 0.25, y: 1.8, w: 3.25, h: 0.55, fontSize: 18, bold: true, color: C.background1, align: "center", valign: "middle", margin: 0, isTextBox: true });
    s.addText(bullets(items), { x: x + 0.25, y: 2.55, w: 3.3, h: 4.05, fontSize: 15, color: C.text1, valign: "top", paraSpaceAfter: 8, margin: 0, isTextBox: true });
  });

  s = content(S2, 2, "Significance and SDG mapping");
  s.addText(bullets([
    [{ text: "Educational: ", bold: true }, { text: "rehearse HR, technical and behavioural interviews as often as needed, with objective feedback." }],
    [{ text: "Language: ", bold: true }, { text: "Urdu interviews build confidence before practising in English." }],
    [{ text: "Industrial: ", bold: true }, { text: "recruitment is moving to AI-assisted interviews; the platform can serve universities and career offices at low cost." }],
    [{ text: "Technological: ", bold: true }, { text: "safe LLM integration, local speech recognition and a layered, testable architecture." }],
  ]), { x: 0.75, y: 1.55, w: 6.3, h: 5.2, fontSize: 16, color: C.text1, valign: "top", paraSpaceAfter: 14, margin: 0, isTextBox: true });
  const sdg = [["4", "QUALITY EDUCATION", "C5192D", "Free, self-paced practice with personalised feedback"], ["8", "DECENT WORK AND ECONOMIC GROWTH", "A21942", "Better interview readiness helps graduates find jobs"], ["9", "INDUSTRY, INNOVATION AND INFRASTRUCTURE", "FD6925", "Speech AI and LLMs applied to career preparation"]];
  sdg.forEach(([n, l, col, d], i) => {
    const y = 1.55 + i * 1.75;
    s.addShape(pres.shapes.RECTANGLE, { x: 7.45, y, w: 1.55, h: 1.55, fill: { color: col }, line: { color: col }, objectName: "SDG tile" });
    s.addText([{ text: n, options: { fontSize: 36, bold: true, breakLine: true } }, { text: "SDG", options: { fontSize: 12, bold: true } }], { x: 7.45, y, w: 1.55, h: 1.55, color: "FFFFFF", align: "center", valign: "middle", margin: 0, isTextBox: true });
    s.addText([{ text: l, options: { bold: true, fontSize: 14, color: col, breakLine: true } }, { text: d, options: { fontSize: 14, color: C.text1 } }], { x: 9.2, y, w: 3.4, h: 1.55, valign: "middle", margin: 0, isTextBox: true });
  });

  // ============ 5. Literature review ============
  const S3 = "Literature Review";
  pres.addSection({ title: S3 });
  s = content(S3, 3, "Background study");
  const lit = [
    [fa.FaUserFriends, "Automated interview assessment", "AI video agents can approximate human raters, but serve recruiters, not candidates [1]"],
    [fa.FaFileAlt, "Resume parsing and NER", "Section detection, spaCy NER, skills taxonomy and pattern rules [2]"],
    [fa.FaBrain, "LLMs and adaptive questioning", "Prompted LLMs write questions and judge answers; JSON schema and injection guards [3]"],
    [fa.FaMicrophone, "Speech recognition", "Whisper: multilingual ASR incl. Urdu; quality measured by WER = (S+D+I)/N [4]"],
    [fa.FaSmile, "Facial expression analysis", "MediaPipe: 478 face landmarks in real time in the browser [5]"],
    [fa.FaLayerGroup, "Multimodal scoring", "Combine text, audio and video signals for a fuller assessment [6]"],
  ];
  for (let i = 0; i < 6; i++) {
    const x = 0.75 + (i % 3) * 3.97, y = 1.55 + Math.floor(i / 3) * 2.65;
    card(s, x, y, 3.72, 2.4, "Concept card");
    await iconCircle(s, lit[i][0], x + 0.25, y + 0.25, 0.62);
    s.addText(lit[i][1], { x: x + 1.0, y: y + 0.2, w: 2.55, h: 0.75, fontSize: 15, bold: true, color: C.text2, valign: "middle", margin: 0, isTextBox: true });
    s.addText(lit[i][2], { x: x + 0.25, y: y + 1.05, w: 3.25, h: 1.2, fontSize: 14, color: C.text1, valign: "top", margin: 0, isTextBox: true });
  }

  s = content(S3, 3, "Existing solutions and gaps");
  const hdr = (t) => ({ text: t, options: { bold: true, color: "FFFFFF", fill: { color: HEX.navy }, fontSize: 15 } });
  const rows = [
    ["Google Interview Warmup [7]", "Fixed questions per job field; no resume personalisation, video analysis or scoring", "Questions generated from the candidate's resume; content and delivery analysed"],
    ["HireVue [8]", "Recruiter-oriented paid hiring tool; little or no feedback to candidates", "Built for learners; every session ends with results and feedback"],
    ["Big Interview [9]", "Paid subscription; questions not based on the resume; English only", "Free, resume-based questions in English and Urdu"],
    ["Yoodli [10]", "Strong delivery analytics, limited resume personalisation, no Urdu", "Delivery analytics plus resume-based adaptive questions and Urdu"],
    ["Video Interview Agent [1]", "Recruiter-oriented; no real-time feedback to the candidate", "Candidate-facing practice with immediate per-answer feedback"],
  ];
  s.addTable([[hdr("System"), hdr("Limitation"), hdr("How SmartHire addresses it")], ...rows.map((r, i) => r.map((c, j) => ({ text: c, options: { bold: j === 0, color: j === 0 ? HEX.navy : "1A1A1A", fill: { color: i % 2 ? "FFFFFF" : HEX.tint } } })))], {
    x: 0.75, y: 1.6, w: 11.85, colW: [2.75, 4.55, 4.55], fontSize: 14, fontFace: "Arial", border: { type: "solid", pt: 0.75, color: HEX.grid }, valign: "middle", rowH: 0.8, margin: [4, 8, 4, 8],
  });

  // ============ 6. Requirements ============
  const S4 = "Requirements Specification";
  pres.addSection({ title: S4 });
  s = content(S4, 4, "Functional requirements");
  const frs = [
    ["FR-01", "User Registration", "H"], ["FR-02", "Sign In", "H"], ["FR-03", "Sign Out", "H"], ["FR-04", "Change Password", "M"], ["FR-05", "Profile Management", "M"],
    ["FR-06", "Resume Upload and Parsing", "H"], ["FR-07", "Review and Edit Extracted Profile", "M"], ["FR-08", "Interview Configuration", "H"], ["FR-09", "Personalised Adaptive Interview", "H"], ["FR-10", "Answer by Voice", "H"],
    ["FR-11", "Facial Expression Analysis", "H"], ["FR-12", "Feedback Report", "H"], ["FR-13", "Interview History", "M"], ["FR-14", "User Management", "M"], ["FR-15", "Question Bank Management", "M"],
  ];
  frs.forEach(([id, t, p], i) => {
    const x = 0.75 + (i % 3) * 3.97, y = 1.55 + Math.floor(i / 3) * 0.98;
    card(s, x, y, 3.72, 0.82, "FR card");
    s.addText(id, { x: x + 0.15, y, w: 0.85, h: 0.82, fontSize: 14, bold: true, color: C.accent3, valign: "middle", margin: 0, isTextBox: true });
    s.addText(t, { x: x + 1.0, y, w: 2.2, h: 0.82, fontSize: 14, color: C.text1, valign: "middle", margin: 0, isTextBox: true });
    const pc = p === "H" ? HEX.navy : HEX.gold;
    s.addShape(pres.shapes.OVAL, { x: x + 3.25, y: y + 0.23, w: 0.36, h: 0.36, fill: { color: pc }, line: { color: pc }, objectName: "Priority dot" });
    s.addText(p, { x: x + 3.25, y: y + 0.23, w: 0.36, h: 0.36, fontSize: 11, bold: true, color: p === "H" ? "FFFFFF" : HEX.navy, align: "center", valign: "middle", margin: 0, isTextBox: true });
  });
  s.addText("H = High priority  ·  M = Medium priority  ·  15 FRs mapped one-to-one to 15 use cases (2 actors: Candidate, Administrator)", { x: 0.75, y: 6.5, w: 11.8, h: 0.35, fontSize: 13, italic: true, color: "6B7280", margin: 0, isTextBox: true });

  s = content(S4, 4, "Non-functional requirements");
  const nfr = [["NFR1", "Usability", "A new user starts an interview within 5 minutes"], ["NFR2", "Availability", "System available at least 95% of the time"], ["NFR3", "Accuracy", "Parsing F1 ≥ 90%; English WER ≤ 10%"], ["NFR4", "Performance", "API responses in 500 ms; reports ready in 30 s"], ["NFR5", "Real-Time", "Face tracking at ≥ 15 fps on a laptop"], ["NFR6", "Security", "bcrypt passwords, short-lived tokens, role-based access"], ["NFR7", "Privacy", "Facial analysis opt-in; no video or images stored"], ["NFR8", "Reliability", "Fallbacks ensure an interview never stalls"], ["NFR9", "Scalability", "Stateless API; all state in MongoDB"], ["NFR10", "Maintainability", "External services behind interfaces with test fakes"]];
  const half = (arr) => [[hdr("ID"), hdr("Quality"), hdr("Requirement")], ...arr.map((r, i) => r.map((c, j) => ({ text: c, options: { bold: j < 2, color: j === 0 ? HEX.mid : "1A1A1A", fill: { color: i % 2 ? "FFFFFF" : HEX.tint } } })))];
  const nopt = (x) => ({ x, y: 1.6, w: 5.8, colW: [0.85, 1.6, 3.35], fontSize: 14, fontFace: "Arial", border: { type: "solid", pt: 0.75, color: HEX.grid }, valign: "middle", rowH: 0.82, margin: [3, 6, 3, 6] });
  s.addTable(half(nfr.slice(0, 5)), nopt(0.75));
  s.addTable(half(nfr.slice(5)), nopt(6.8));

  // ============ 7. Modeling ============
  const S5 = "Modeling";
  pres.addSection({ title: S5 });
  const diag = [
    ["Use case diagram", "d_p44.png", 1145, 999, "Two actors (Candidate, Administrator) and external LLM and TTS services"],
    ["Layered architecture", "d_p64.png", 1246, 819, "Presentation → API → business services → provider interfaces → external services and storage"],
    ["Class diagram", "d_class.png", 1880, 1231, "Domain classes (yellow), services (green) and provider interfaces (blue), each with a real and a fake implementation"],
    ["Entity relationship diagram", "d_p77.png", 1246, 1225, "MongoDB collections and their references"],
    ["System flowchart: process flow", "d_p78.png", 1246, 662, "From resume to questions, answers, assessment and feedback"],
    ["State diagrams", "d_p79.png", 1246, 647, "(a) Interview session lifecycle  (b) adaptive difficulty controller"],
    ["Component and deployment view", null],
  ];
  for (const d of diag) {
    s = content(S5, 5, d[0]);
    if (d[1]) {
      const fr = fitImage(s, D + d[1], d[2], d[3], 0.75, 1.55, 11.85, 4.7, d[0]);
      caption(s, d[4], 0.75, fr.y + fr.h + 0.12, 11.85);
    } else {
      const a = fitImage(s, D + "d_p83.png", 1246, 615, 0.6, 1.7, 6.0, 4.5, "Component diagram");
      caption(s, "Component diagram: frontend and backend packages", 0.6, a.y + a.h + 0.12, 6.0);
      const b = fitImage(s, D + "d_p84.png", 1246, 782, 6.75, 1.7, 6.0, 4.5, "Deployment diagram");
      caption(s, "Deployment diagram: browser, app server, cloud services", 6.75, b.y + b.h + 0.12, 6.0);
    }
  }
  // activity diagram slide (tall) with notes
  s = content(S5, 5, "Activity diagram: interview");
  fitImage(s, D + "d_p80.png", 627, 1258, 0.75, 1.5, 3.4, 5.25, "Activity diagram");
  s.addText(bullets([
    "Candidate configures the interview and gives camera consent",
    "System builds question slots and asks the LLM for a personalised plan; invalid plan → question bank",
    "Each question is answered by voice (Whisper transcript, reviewable) or by typing",
    "LLM rates the answer 1–5; vague answer → follow-up question",
    "Difficulty state updated, next question chosen until all slots are used",
    "Interview completed and results saved",
  ]), { x: 4.7, y: 1.7, w: 7.9, h: 5.0, fontSize: 16, color: C.text1, valign: "top", paraSpaceAfter: 12, margin: 0, isTextBox: true });

  // one sequence diagram per actor (user type): Candidate and Administrator
  const seqs = [
    ["Candidate sequence diagram", "d_seq_candidate.png", 1260, 1983, [
      "Logs in; the server checks the user in MongoDB and issues an access token",
      "Uploads a resume, which is parsed and stored with its profile",
      "Configures and starts an interview; kie.ai generates the questions",
      "Loop for each question: optional camera metrics, spoken answer transcribed by Whisper, answer assessed and next question returned",
      "Ends the interview and receives scores and a feedback report",
    ]],
    ["Administrator sequence diagram", "d_seq_admin.png", 1533, 1983, [
      "Logs in and receives an access token with the admin role",
      "Opens the Users page; non-admin requests are rejected with HTTP 403",
      "Changes a user's status or role; deactivation revokes the user's tokens",
      "Adds or edits a question-bank entry; duplicates are rejected with HTTP 409",
    ]],
  ];
  for (const [title, file, pw, ph, steps] of seqs) {
    s = content(S5, 5, title);
    fitImage(s, D + file, pw, ph, 0.75, 1.5, 4.3, 5.25, title);
    s.addText(bullets(steps), { x: 5.5, y: 1.7, w: 7.1, h: 5.0, fontSize: 16, color: C.text1, valign: "top", paraSpaceAfter: 12, margin: 0, isTextBox: true });
  }

  // ============ 8. Implementation ============
  const S6 = "Implementation";
  pres.addSection({ title: S6 });
  s = content(S6, 6, "Tools and technology");
  const stack = [
    [fa.FaReact, "Frontend", "React 19, Vite, Tailwind CSS, React Router, Axios, MediaRecorder"],
    [fa.FaPython, "Backend", "Python 3.12, FastAPI, Pydantic, Uvicorn, uv"],
    [fa.FaDatabase, "Data and storage", "MongoDB (async PyMongo); files on local disk or Amazon S3"],
    [fa.FaBrain, "AI services", "kie.ai LLM API, spaCy NER, faster-whisper, ElevenLabs TTS"],
    [fa.FaShieldAlt, "Security", "JWT access tokens (15 min), rotating refresh cookie, bcrypt"],
    [fa.FaVial, "Testing", "pytest + HTTPX with a temporary MongoDB and offline fakes"],
  ];
  for (let i = 0; i < 6; i++) {
    const x = 0.75 + (i % 2) * 5.95, y = 1.55 + Math.floor(i / 2) * 1.75;
    card(s, x, y, 5.65, 1.5, "Stack card");
    await iconCircle(s, stack[i][0], x + 0.3, y + 0.38, 0.75);
    s.addText([{ text: stack[i][1], options: { bold: true, fontSize: 18, color: C.text2, breakLine: true } }, { text: stack[i][2], options: { fontSize: 15, color: C.text1 } }], { x: x + 1.3, y: y + 0.1, w: 4.15, h: 1.3, valign: "middle", margin: 0, isTextBox: true });
  }

  s = content(S6, 6, "Key modules");
  const mods = [
    ["Authentication & Authorization", "JWT + refresh rotation, roles"], ["Profile Management", "Details and preferences"], ["Resume Upload", "PDF/DOCX ≤ 5 MB, storage backend"], ["Resume Parsing & Analysis", "Sections, NER, skills taxonomy"],
    ["Interview Engine", "Sessions, slots, answers"], ["LLM Integration", "JSON schema, injection guards"], ["Adaptive Difficulty", "Easy ↔ Medium ↔ Hard controller"], ["Speech Recognition", "faster-whisper, auto CPU/GPU model"],
    ["Speech Analysis", "Filler words, WPM, pauses, fluency"], ["Text-to-Speech", "Browser voice, ElevenLabs fallback"], ["History & Storage", "Continue, view, delete interviews"],
  ];
  mods.forEach(([h, d], i) => {
    const x = 0.75 + (i % 4) * 2.98, y = 1.55 + Math.floor(i / 4) * 1.72;
    card(s, x, y, 2.78, 1.5, "Module card", i >= 4 && i <= 9 ? HEX.navy : HEX.tint);
    const dark = i >= 4 && i <= 9;
    s.addText([{ text: h, options: { bold: true, fontSize: 15, color: dark ? HEX.gold : HEX.navy, breakLine: true } }, { text: d, options: { fontSize: 13, color: dark ? "FFFFFF" : "1A1A1A" } }], { x: x + 0.18, y, w: 2.45, h: 1.5, valign: "middle", margin: 0, isTextBox: true });
  });
  s.addText("Dark cards: the AI core of the interview (engine, LLM, adaptive difficulty, speech in and out)", { x: 9.7 - 0, y: 5.1, w: 2.9, h: 1.5, fontSize: 13, italic: true, color: "6B7280", valign: "middle", margin: 0, isTextBox: true });

  s = content(S6, 6, "Adaptive interview engine");
  // difficulty ladder
  const lv = [["Hard", HEX.navy], ["Medium", HEX.mid], ["Easy", "7F93C9"]];
  lv.forEach(([t, col], i) => {
    const y = 1.75 + i * 1.6;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 1.2, y, w: 2.6, h: 1.0, rectRadius: 0.1, fill: { color: col }, line: { color: col }, objectName: "Level box" });
    s.addText(t, { x: 1.2, y, w: 2.6, h: 1.0, fontSize: 20, bold: true, color: "FFFFFF", align: "center", valign: "middle", margin: 0, isTextBox: true });
  });
  s.addText("▲ 2 strong answers in a row (rating ≥ 4)", { x: 4.0, y: 2.15, w: 3.1, h: 0.6, fontSize: 14, color: HEX.green, bold: true, margin: 0, isTextBox: true });
  s.addText("▼ weak or skipped answer (rating ≤ 2)", { x: 4.0, y: 3.75, w: 3.1, h: 0.6, fontSize: 14, color: "C0392B", bold: true, margin: 0, isTextBox: true });
  card(s, 7.4, 1.55, 5.2, 5.1, "Engine notes card");
  s.addText(bullets([
    [{ text: "Personalised plan: ", bold: true }, { text: "LLM writes questions about the candidate's own skills and projects" }],
    [{ text: "Assessment: ", bold: true }, { text: "every answer rated 1–5 by the LLM; a vague answer triggers a follow-up" }],
    [{ text: "Safe output: ", bold: true }, { text: "strict JSON validated against a schema; resume text fenced against prompt injection" }],
    [{ text: "Never stalls: ", bold: true }, { text: "curated question bank when the LLM fails or replies invalidly" }],
    [{ text: "Fixed mode: ", bold: true }, { text: "candidate can lock the difficulty level" }],
  ]), { x: 7.7, y: 1.8, w: 4.7, h: 4.7, fontSize: 15, color: C.text1, valign: "top", paraSpaceAfter: 10, margin: 0, isTextBox: true });

  const shots = [
    ["Landing page and dashboard", ["ui_landing.png", 2312, 1466, "Landing page"], ["ui_dashboard.png", 2314, 1412, "Candidate dashboard"]],
    ["Resume upload and analysis", ["ui_resume.png", 1610, 892, "Resume upload and management"], ["ui_resume_analysis.png", 1866, 1200, "Resume analysis – editable extracted profile"]],
    ["Interview setup and room", ["ui_interview_setup.png", 1610, 1040, "Interview setup"], ["ui_interview_room.png", 1610, 1024, "Interview room during a voice interview"]],
    ["Interview results and history", ["ui_interview_result.png", 1610, 1040, "Interview results"], ["ui_interviews.png", 1610, 754, "Interview history"]],
  ];
  for (const [t, a, b] of shots) {
    s = content(S6, 6, t);
    [a, b].forEach((im, i) => {
      const bx = 0.75 + i * 6.05;
      const fr = fitImage(s, G + im[0], im[1], im[2], bx, 1.65, 5.8, 4.6, im[3]);
      caption(s, im[3], bx, fr.y + fr.h + 0.15, 5.8);
    });
  }

  // ============ 11. References ============
  const S9 = "References";
  pres.addSection({ title: S9 });
  s = content(S9, 7, "References");
  const refs = [
    "H. Y. Suen, K. E. Hung, C. L. Lin, “Intelligent video interview agent used to predict communication skill and perceived personality traits,” Human-Centric Computing and Information Sciences, vol. 10, no. 1, 2020.",
    "M. Honnibal, I. Montani, S. V. Landeghem, A. Boyd, “spaCy: Industrial-strength natural language processing in Python,” Zenodo, 2020.",
    "T. B. Brown et al., “Language models are few-shot learners,” NeurIPS, vol. 33, pp. 1877–1901, 2020.",
    "A. Radford et al., “Robust speech recognition via large-scale weak supervision,” Proc. ICML, pp. 28492–28518, 2023.",
    "C. Lugaresi et al., “MediaPipe: A framework for building perception pipelines,” arXiv:1906.08172, 2019.",
    "T. Baltrušaitis, C. Ahuja, L. P. Morency, “Multimodal machine learning: A survey and taxonomy,” IEEE TPAMI, vol. 41, no. 2, pp. 423–443, 2019.",
    "Google, “Interview Warmup.” https://grow.google/certificates/interview-warmup/ (accessed Dec. 2026).",
    "HireVue, “HireVue video interviewing and assessment platform.” https://www.hirevue.com (accessed Dec. 2026).",
    "Big Interview, “Big Interview: Interview practice and training.” https://www.biginterview.com (accessed Dec. 2026).",
    "Yoodli, “Yoodli: AI communication and interview coach.” https://yoodli.ai (accessed Dec. 2026).",
  ];
  s.addText(refs.map((r, i) => ({ text: `[${i + 1}]  ${r}`, options: { breakLine: i < refs.length - 1 } })), { x: 0.75, y: 1.5, w: 11.85, h: 5.4, fontSize: 13, color: C.text1, valign: "top", paraSpaceAfter: 7, margin: 0, isTextBox: true });

  // ============ Closing ============
  pres.addSection({ title: "Closing" });
  s = pres.addSlide({ masterName: "TITLE", sectionTitle: "Closing" });
  s.addText("Thank You", { placeholder: "title" });
  s.addText("Questions and live demo", { x: 0.5, y: 4.05, w: 12.33, h: 0.6, fontSize: 28, fontFace: "Arial", align: "center", valign: "middle", color: "000000", margin: 0, isTextBox: true });

  await pres.writeFile({ fileName: OUT });
  await applyTheme(OUT, THEME);
  console.log("wrote", OUT);
})();
