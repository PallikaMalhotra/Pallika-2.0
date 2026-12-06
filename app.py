"""Pallika 2.0 — a gamified chat with my digital twin.

The page sits on a full-screen wall of letters and digits: a liquid glow flows
through it, and the area under the cursor lights up. Visitors earn XP for every
question and clear a quest each time they discover a new side of me.
"""
import os

import gradio as gr

from rag import DigitalTwin

twin = DigitalTwin()

# Order matters: this is how the quest board is shown. Jio is the main internship.
QUESTS = [
    ("about", "Meet Pallika", "Tell me about yourself"),
    ("experience", "The Jio Files", "What is your experience?"),
    ("education", "Thapar Days", "Which college and branch are you in?"),
    ("projects", "Project Vault", "Walk me through your projects"),
    ("skills", "Skill Tree", "What are your skills?"),
    ("leadership", "Leader Board", "Were you part of any clubs?"),
    ("contact", "Say Hi", "How can I contact you?"),
]
QUEST_NAME = {key: name for key, name, _ in QUESTS}

LEVELS = [(0, "LVL 1 · Curious Visitor"), (60, "LVL 2 · Acquaintance"),
          (160, "LVL 3 · Recruiter-Ready"), (280, "LVL 4 · Pallika Expert")]
XP_PER_QUESTION, XP_PER_QUEST = 10, 50

QUICK_FACT_TOPICS = {
    "Name": "about", "Location": "about", "Interests and focus areas": "about",
    "College and university": "education", "Branch and degree": "education",
    "Batch, current year and graduation": "education", "Internships at a glance": "experience",
    "Projects at a glance": "projects", "Clubs and leadership": "leadership",
}


def topic_of(title):
    """Map a knowledge chunk title like 'Work Experience > Jio ...' to a quest key."""
    doc, _, heading = title.partition(" > ")
    if doc == "Quick Facts":
        return QUICK_FACT_TOPICS.get(heading)
    if doc == "Education":
        return "leadership" if heading.startswith("Position") else "education"
    if doc == "About Me":
        return "contact" if heading.startswith("How to reach") else "about"
    return {"Work Experience": "experience", "Projects": "projects",
            "Technical Skills": "skills"}.get(doc)


def level_of(state):
    if len(state["found"]) == len(QUESTS):
        return "LVL 5 · Pallika Master"
    return [name for xp, name in LEVELS if state["xp"] >= xp][-1]


def hud(state):
    found, total = len(state["found"]), len(QUESTS)
    pct = round(100 * found / total)
    banner = ('<div class="win">All quests cleared. You know every side of Pallika.<br>'
              'Like what you see? <b>pallikamalhotra@gmail.com</b></div>'
              if found == total else "")
    return f"""
<div class="hud">
  <div class="hud-row"><span class="level">{level_of(state)}</span><span class="xp">{state['xp']} XP</span></div>
  <div class="bar"><div class="fill" style="width:{pct}%"></div></div>
  <div class="hud-sub">{found}/{total} quests cleared &middot; {state['asked']} questions asked</div>
  {banner}
</div>"""


def quest_labels(state):
    return [gr.Button(value=f"{i:02d}   {name}",
                      elem_classes=["quest", "done" if key in state["found"] else "todo"])
            for i, (key, name, _) in enumerate(QUESTS, 1)]


def respond(message, chat, state):
    message = (message or "").strip()
    if not message:
        yield "", chat, state, hud(state), *quest_labels(state)
        return
    history = list(chat)
    chat = chat + [{"role": "user", "content": message}, {"role": "assistant", "content": "..."}]
    yield "", chat, state, hud(state), *quest_labels(state)

    sources = []
    for text, sources in twin.answer_stream(message, history):
        chat[-1]["content"] = text
        yield "", chat, state, hud(state), *quest_labels(state)

    # Score it: XP for asking, bonus + toast for a newly discovered topic
    state = dict(state, found=list(state["found"]))
    state["asked"] += 1
    state["xp"] += XP_PER_QUESTION
    topic = topic_of(sources[0]) if sources else None
    declined = any(w in chat[-1]["content"].lower() for w in ("sorry", "don’t have", "don't have"))
    if topic and not declined and topic not in state["found"]:
        state["found"].append(topic)
        state["xp"] += XP_PER_QUEST
        gr.Info(f"Quest cleared: {QUEST_NAME[topic]}   +{XP_PER_QUEST} XP")
        if len(state["found"]) == len(QUESTS):
            gr.Info("All quests cleared. You are a Pallika Master.")
    yield "", chat, state, hud(state), *quest_labels(state)


def quest_click(question):
    def handler(chat, state):
        yield from respond(question, chat, state)
    return handler


# Full-screen wall of letters and digits. A liquid glow flows through it, and the
# characters under the cursor light up. Drawn on a canvas behind the app.
HEAD = r"""
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;600;800&display=swap" rel="stylesheet">
<script>
(() => {
  const CHARS = "abcdefghijklmnopqrstuvwxyz0123456789";
  const CELL_W = 16, CELL_H = 20, RADIUS = 170, FPS = 30;
  const rand = () => CHARS[(Math.random() * CHARS.length) | 0];
  let cv, ctx, cols, rows, grid, w, h, dpr;
  const mouse = { x: -9999, y: -9999, on: false };

  function resize() {
    dpr = Math.min(window.devicePixelRatio || 1, 2);
    w = innerWidth; h = innerHeight;
    cv.width = w * dpr; cv.height = h * dpr;
    cv.style.width = w + "px"; cv.style.height = h + "px";
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    cols = Math.ceil(w / CELL_W) + 1; rows = Math.ceil(h / CELL_H) + 1;
    grid = Array.from({ length: cols * rows }, rand);
    ctx.font = "600 13px 'JetBrains Mono', ui-monospace, monospace";
    ctx.textBaseline = "top";
  }

  let last = 0;
  function frame(now) {
    requestAnimationFrame(frame);
    if (now - last < 1000 / FPS) return;
    last = now;
    const t = now / 1000;
    ctx.fillStyle = "#06050d";
    ctx.fillRect(0, 0, w, h);
    for (let r = 0; r < rows; r++) {
      for (let c = 0; c < cols; c++) {
        const x = c * CELL_W, y = r * CELL_H, i = r * cols + c;
        // Liquid: two sine fields warping each other, drifting over time
        const warp = Math.sin(y * 0.012 + t * 0.6) * 2.2 + Math.sin(x * 0.006 - t * 0.4) * 1.4;
        let flow = 0.5 + 0.5 * Math.sin(x * 0.011 + y * 0.004 + t * 0.9 + warp);
        flow = flow ** 6;
        // Spotlight under the cursor
        let spot = 0;
        if (mouse.on) {
          const d = Math.hypot(x - mouse.x, y - mouse.y);
          if (d < RADIUS) spot = (1 - d / RADIUS) ** 2;
        }
        if (Math.random() < 0.002 + spot * 0.08) grid[i] = rand();
        const a = Math.min(1, 0.07 + flow * 0.5 + spot * 1.1);
        // Indigo -> violet -> pink, shifting with position and time
        const m = 0.5 + 0.5 * Math.sin(x * 0.003 - y * 0.002 + t * 0.3);
        const R = (99 + (236 - 99) * m + spot * 60) | 0;
        const G = (102 + (72 - 102) * m + spot * 140) | 0;
        const B = (241 + (153 - 241) * m + spot * 40) | 0;
        ctx.fillStyle = `rgba(${R},${G},${B},${a})`;
        ctx.fillText(grid[i], x, y);
      }
    }
  }

  function init() {
    if (document.getElementById("char-wall")) return;
    cv = document.createElement("canvas");
    cv.id = "char-wall";
    document.body.prepend(cv);
    ctx = cv.getContext("2d");
    resize();
    addEventListener("resize", resize);
    addEventListener("pointermove", e => { mouse.x = e.clientX; mouse.y = e.clientY; mouse.on = true; });
    document.addEventListener("pointerleave", () => { mouse.on = false; });
    addEventListener("blur", () => { mouse.on = false; });
    requestAnimationFrame(frame);
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
</script>
"""

# Always dark, so the glowing wall reads well
JS = """() => { document.body.classList.add('dark'); }"""

CSS = """
#char-wall { position: fixed; inset: 0; z-index: 0; pointer-events: none; }
body, .gradio-container, gradio-app, .main, .wrap, .contain { background: transparent !important; }
.gradio-container { position: relative; z-index: 1; max-width: 100% !important; min-height: 100vh;
  padding: 20px clamp(16px, 3vw, 40px) !important; font-family: 'JetBrains Mono', ui-monospace, monospace !important; }
footer { display: none !important; }

/* Liquid glowing border. A colour wheel spins behind each panel (::before) and a dark
   glass layer (::after) covers all of it except a 3px rim, so the rim looks like liquid
   light flowing around the edge. Uses transform animation only, no @property. */
@keyframes rot { to { transform: translate(-50%, -50%) rotate(360deg); } }
@keyframes breathe { 0%, 100% { box-shadow: 0 0 18px rgba(99,102,241,.30), 0 0 50px rgba(236,72,153,.12); }
                     50% { box-shadow: 0 0 28px rgba(168,85,247,.45), 0 0 80px rgba(34,211,238,.18); } }
.glow { position: relative !important; isolation: isolate; overflow: hidden !important;
  border-radius: 18px !important; border: none !important; background: transparent !important;
  animation: breathe 5s ease-in-out infinite; transition: transform .35s ease; }
.glow::before { content: ""; position: absolute; left: 50%; top: 50%; width: 250vmax; height: 250vmax;
  z-index: -2; pointer-events: none; transform: translate(-50%, -50%);
  background: conic-gradient(#6366f1, #a855f7, #ec4899, #f59e0b, #22d3ee, #6366f1);
  animation: rot 7s linear infinite; opacity: .75; transition: opacity .35s ease; }
.glow::after { content: ""; position: absolute; inset: 3px; border-radius: 15px; z-index: -1; pointer-events: none;
  background: rgba(9, 7, 20, .94); backdrop-filter: blur(8px); -webkit-backdrop-filter: blur(8px); }
.glow:hover { animation: breathe 1.6s ease-in-out infinite; transform: translateY(-2px); }
.glow:hover::before { opacity: 1; animation-duration: 2.2s; }

/* Make Gradio's inner blocks see-through so the glass panel shows */
#chat-panel, #side-panel {
  --block-background-fill: transparent; --background-fill-primary: transparent;
  --background-fill-secondary: rgba(255,255,255,.03); --block-border-color: transparent;
  --border-color-primary: rgba(129,140,248,.22); --input-background-fill: rgba(15,12,35,.85);
  --input-border-color: rgba(129,140,248,.35); --body-text-color: #e2e8f0; }
#chat-panel .block, #side-panel .block, #chat-panel .form { background: transparent !important; border: none !important; box-shadow: none !important; }
#chatbot { background: rgba(6,5,13,.45) !important; border: 1px solid rgba(129,140,248,.18) !important; border-radius: 14px !important; }
#chatbot .placeholder { text-align: center; margin: auto; color: #cbd5e1; }
#chatbot .message.bot, #chatbot .bot .message { background: rgba(30,27,75,.65) !important; border: 1px solid rgba(129,140,248,.25) !important; }
#chatbot .message.user, #chatbot .user .message { background: linear-gradient(90deg, rgba(79,70,229,.55), rgba(192,38,211,.45)) !important; border: none !important; }
#chat-panel textarea { background: rgba(15,12,35,.85) !important; color: #e2e8f0 !important;
  border: 1px solid rgba(129,140,248,.35) !important; transition: border-color .2s ease, box-shadow .2s ease; }
#chat-panel textarea:focus { border-color: #c084fc !important; box-shadow: 0 0 14px rgba(192,132,252,.45) !important; }

#hero { text-align: center; padding: 26px 16px 22px; margin-bottom: 14px; }
#hero h1 { margin: 0; font-size: clamp(2rem, 5vw, 3.4rem); font-weight: 800; letter-spacing: .04em;
  background: linear-gradient(90deg, #818cf8, #c084fc, #f472b6, #67e8f9, #818cf8); background-size: 300% 100%;
  -webkit-background-clip: text; background-clip: text; color: transparent; animation: liquid 8s linear infinite; }
@keyframes liquid { to { background-position: 300% 0; } }
#hero p { margin: 8px 0 0; color: #cbd5e1; font-size: .95rem; }

#chat-panel, #side-panel { padding: 14px !important; }
#chat-panel .bubble-wrap, #chat-panel [role="log"] { background: transparent !important; }

.hud { padding: 4px 2px 8px; color: #e2e8f0; }
.hud-row { display: flex; justify-content: space-between; align-items: center; gap: 8px; flex-wrap: wrap; }
.level { font-weight: 800; letter-spacing: .03em; }
.xp { font-weight: 800; color: #f472b6; }
.bar { height: 10px; border-radius: 999px; background: rgba(148, 163, 184, .18); overflow: hidden; margin: 10px 0 6px; }
.fill { height: 100%; border-radius: 999px; transition: width .9s cubic-bezier(.2, .9, .3, 1.2);
  background: linear-gradient(90deg, #4f46e5, #c026d3, #db2777, #4f46e5); background-size: 300% 100%;
  animation: liquid 3s linear infinite; box-shadow: 0 0 12px rgba(219, 39, 119, .6); }
.hud-sub { font-size: .78rem; color: #94a3b8; }
.win { margin-top: 12px; padding: 10px 12px; border-radius: 12px; font-size: .85rem; color: #fdf2f8;
  background: linear-gradient(90deg, rgba(79,70,229,.35), rgba(219,39,119,.35)); border: 1px solid rgba(244,114,182,.5); }

#board-title { margin: 14px 0 2px; font-weight: 800; letter-spacing: .12em; font-size: .8rem; color: #c4b5fd; }
#board-hint { font-size: .75rem; color: #94a3b8; margin-bottom: 6px; }
.quest { justify-content: flex-start !important; text-align: left !important; font-weight: 600 !important;
  font-family: 'JetBrains Mono', ui-monospace, monospace !important; letter-spacing: .02em;
  background: rgba(30, 27, 75, .45) !important; color: #e0e7ff !important;
  border: 1px solid rgba(129, 140, 248, .25) !important; border-radius: 12px !important;
  transition: transform .18s ease, box-shadow .18s ease, border-color .18s ease, background .18s ease !important; }
.quest:hover { transform: translateX(4px); border-color: #c084fc !important; background: rgba(76, 29, 149, .55) !important;
  box-shadow: 0 0 18px rgba(192, 132, 252, .45), inset 0 0 12px rgba(192, 132, 252, .15); }
.quest.done { color: #bbf7d0 !important; border-color: rgba(74, 222, 128, .55) !important;
  background: rgba(20, 83, 45, .45) !important; box-shadow: 0 0 12px rgba(74, 222, 128, .25); }
.quest.done::after { content: "CLEARED"; margin-left: auto; font-size: .68rem; letter-spacing: .14em; color: #4ade80; }
#reset { margin-top: 6px; font-family: 'JetBrains Mono', ui-monospace, monospace !important; letter-spacing: .14em;
  background: transparent !important; color: #a5b4fc !important; border: 1px dashed rgba(129,140,248,.45) !important; }
#reset:hover { color: #f9a8d4 !important; border-color: #f472b6 !important; box-shadow: 0 0 14px rgba(244,114,182,.35); }
#ask { font-family: 'JetBrains Mono', ui-monospace, monospace !important; font-weight: 800 !important; letter-spacing: .06em;
  background: linear-gradient(90deg, #4f46e5, #c026d3, #db2777) !important; border: none !important; }
#ask:hover { box-shadow: 0 0 22px rgba(219, 39, 119, .55); }
"""

with gr.Blocks(title="Pallika 2.0", fill_width=True) as demo:
    state = gr.State({"xp": 0, "found": [], "asked": 0})

    gr.HTML("""<div id="hero"><h1>PALLIKA 2.0</h1>
      <p>I'm Pallika Malhotra's AI twin. Ask me anything and clear quests to discover every side of me.</p></div>""")

    with gr.Row(equal_height=False):
        with gr.Column(scale=3, min_width=320, elem_id="chat-panel", elem_classes=["glow"]):
            chatbot = gr.Chatbot(
                height="62vh", show_label=False, layout="bubble", elem_id="chatbot",
                placeholder="**Hi, I'm Pallika.**\n\nPick a quest on the right or type any question below. "
                            "Typos are fine: *wich colege?* works too.",
            )
            with gr.Row():
                box = gr.Textbox(placeholder="Ask me anything, e.g. What did you do at Jio?",
                                 show_label=False, scale=5, autofocus=True)
                send = gr.Button("ASK", variant="primary", scale=1, min_width=90, elem_id="ask")
        with gr.Column(scale=2, min_width=260, elem_id="side-panel", elem_classes=["glow"]):
            hud_html = gr.HTML(hud({"xp": 0, "found": [], "asked": 0}))
            gr.HTML('<div id="board-title">QUEST BOARD</div>'
                    '<div id="board-hint">Click a quest, or ask your own question to clear it.</div>')
            quest_btns = [gr.Button(f"{i:02d}   {name}", elem_classes=["quest", "todo"])
                          for i, (_, name, _) in enumerate(QUESTS, 1)]
            reset = gr.Button("NEW GAME", size="sm", variant="secondary", elem_id="reset")

    outputs = [box, chatbot, state, hud_html, *quest_btns]
    box.submit(respond, [box, chatbot, state], outputs)
    send.click(respond, [box, chatbot, state], outputs)
    for btn, (_, _, question) in zip(quest_btns, QUESTS):
        btn.click(quest_click(question), [chatbot, state], outputs)

    fresh = {"xp": 0, "found": [], "asked": 0}
    reset.click(lambda: ("", [], fresh, hud(fresh), *quest_labels(fresh)), None, outputs)


if __name__ == "__main__":
    # Render (and most hosts) give the port in $PORT and need 0.0.0.0
    demo.launch(server_name="0.0.0.0" if "PORT" in os.environ else None,
                server_port=int(os.environ.get("PORT", 7860)),
                css=CSS, head=HEAD, js=JS,
                theme=gr.themes.Base(primary_hue="indigo", secondary_hue="pink", neutral_hue="slate"))
