"""Pallika 2.0 — a gamified chat with my digital twin.

Visitors earn XP for every question and unlock a quest each time they discover
a new side of me (experience, education, projects, ...).
"""
import os

import gradio as gr

from rag import DigitalTwin

twin = DigitalTwin()

# Order matters: this is how the quest board is shown. Jio is the main internship.
QUESTS = [
    ("about", "👋", "Meet Pallika", "Tell me about yourself"),
    ("experience", "💼", "The Jio Files", "What is your experience?"),
    ("education", "🎓", "Thapar Days", "Which college and branch are you in?"),
    ("projects", "🚀", "Project Vault", "Walk me through your projects"),
    ("skills", "🛠️", "Skill Tree", "What are your skills?"),
    ("leadership", "🏅", "Leader Board", "Were you part of any clubs?"),
    ("contact", "📬", "Say Hi", "How can I contact you?"),
]
QUEST_NAME = {key: f"{icon} {name}" for key, icon, name, _ in QUESTS}

LEVELS = [(0, "👀 Curious Visitor"), (60, "🤝 Acquaintance"), (160, "📋 Recruiter-Ready"),
          (280, "🌟 Pallika Expert")]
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
        return "🏆 Pallika Master"
    return [name for xp, name in LEVELS if state["xp"] >= xp][-1]


def hud(state):
    found, total = len(state["found"]), len(QUESTS)
    pct = round(100 * found / total)
    done = found == total
    banner = ('<div class="win">🎉 You discovered every side of Pallika! '
              'Like what you see? Email <b>pallikamalhotra@gmail.com</b></div>' if done else "")
    return f"""
<div class="hud">
  <div class="hud-row">
    <span class="level">{level_of(state)}</span>
    <span class="xp">⚡ {state['xp']} XP</span>
  </div>
  <div class="bar"><div class="fill" style="width:{pct}%"></div></div>
  <div class="hud-sub">{found}/{total} quests complete · {state['asked']} questions asked</div>
  {banner}
</div>"""


def quest_labels(state):
    return [gr.Button(value=f"{'✅' if key in state['found'] else icon}  {name}",
                      elem_classes=["quest", "done" if key in state["found"] else "todo"])
            for key, icon, name, _ in QUESTS]


def respond(message, chat, state):
    message = (message or "").strip()
    if not message:
        yield "", chat, state, hud(state), *quest_labels(state)
        return
    history = list(chat)
    chat = chat + [{"role": "user", "content": message}, {"role": "assistant", "content": "…"}]
    yield "", chat, state, hud(state), *quest_labels(state)

    sources = []
    for text, sources in twin.answer_stream(message, history):
        chat[-1]["content"] = text
        yield "", chat, state, hud(state), *quest_labels(state)

    # Score it: XP for asking, bonus + achievement toast for a newly discovered topic
    state = dict(state, found=list(state["found"]))
    state["asked"] += 1
    state["xp"] += XP_PER_QUESTION
    topic = topic_of(sources[0]) if sources else None
    declined = any(w in chat[-1]["content"].lower() for w in ("sorry", "don’t have", "don't have"))
    if topic and not declined and topic not in state["found"]:
        state["found"].append(topic)
        state["xp"] += XP_PER_QUEST
        gr.Info(f"🏆 Quest complete: {QUEST_NAME[topic]}  +{XP_PER_QUEST} XP")
        if len(state["found"]) == len(QUESTS):
            gr.Info("🎉 All quests complete — you're a Pallika Master!")
    yield "", chat, state, hud(state), *quest_labels(state)


def quest_click(question):
    def handler(chat, state):
        yield from respond(question, chat, state)
    return handler


CSS = """
.gradio-container { max-width: 1180px !important; margin: auto; }
#hero { text-align: center; padding: 28px 16px 18px; border-radius: 20px; margin-bottom: 8px;
  background: linear-gradient(135deg, #4f46e5 0%, #9333ea 55%, #db2777 100%); color: #fff; }
#hero h1 { margin: 0; font-size: 2.3rem; letter-spacing: -0.02em; color: #fff; }
#hero p { margin: 6px 0 0; opacity: .92; font-size: 1.02rem; color: #fff; }
.hud { border: 1px solid var(--border-color-primary); border-radius: 16px; padding: 14px 16px;
  background: var(--block-background-fill); }
.hud-row { display: flex; justify-content: space-between; align-items: center; gap: 8px; flex-wrap: wrap; }
.level { font-weight: 700; font-size: 1.05rem; }
.xp { font-weight: 700; color: #9333ea; }
.bar { height: 12px; border-radius: 999px; background: var(--neutral-200); overflow: hidden; margin: 10px 0 6px; }
.dark .bar { background: var(--neutral-700); }
.fill { height: 100%; border-radius: 999px; transition: width .8s cubic-bezier(.2,.9,.3,1.2);
  background: linear-gradient(90deg, #4f46e5, #db2777); }
.hud-sub { font-size: .85rem; opacity: .75; }
.win { margin-top: 10px; padding: 10px 12px; border-radius: 12px; font-weight: 600;
  background: linear-gradient(90deg, #fef3c7, #fce7f3); color: #831843; animation: pop .5s ease; }
@keyframes pop { 0% { transform: scale(.9); opacity: 0 } 100% { transform: scale(1); opacity: 1 } }
.quest { justify-content: flex-start !important; text-align: left !important; font-weight: 600 !important;
  border-radius: 12px !important; transition: transform .15s ease, box-shadow .15s ease !important; }
.quest:hover { transform: translateY(-2px); box-shadow: 0 6px 16px rgba(79,70,229,.18); }
.quest.done { background: linear-gradient(90deg, #dcfce7, #f0fdf4) !important; color: #166534 !important;
  border-color: #86efac !important; }
#board-title { margin: 10px 0 2px; font-weight: 700; }
#board-hint { font-size: .82rem; opacity: .7; margin-bottom: 4px; }
"""

with gr.Blocks(title="Pallika 2.0") as demo:
    state = gr.State({"xp": 0, "found": [], "asked": 0})

    gr.HTML("""<div id="hero"><h1>✨ Pallika 2.0</h1>
      <p>I'm Pallika Malhotra's AI twin. Ask me anything — complete quests to discover every side of me!</p></div>""")

    with gr.Row(equal_height=False):
        with gr.Column(scale=3, min_width=320):
            chatbot = gr.Chatbot(
                height=520, show_label=False, layout="bubble",
                placeholder="### 👋 Hi, I'm Pallika!\nPick a quest on the right or type any question below.\n"
                            "Typos are totally fine — *wich colege?* works too.",
            )
            with gr.Row():
                box = gr.Textbox(placeholder="Ask me anything… e.g. What did you do at Jio?",
                                 show_label=False, scale=5, autofocus=True)
                send = gr.Button("Ask ➤", variant="primary", scale=1, min_width=90)
        with gr.Column(scale=2, min_width=260):
            hud_html = gr.HTML(hud({"xp": 0, "found": [], "asked": 0}))
            gr.HTML('<div id="board-title">🗺️ Quest Board</div>'
                    '<div id="board-hint">Click a quest, or ask your own question to unlock it.</div>')
            quest_btns = [gr.Button(f"{icon}  {name}", elem_classes=["quest", "todo"])
                          for _, icon, name, _ in QUESTS]
            reset = gr.Button("🔄 New game", size="sm", variant="secondary")

    outputs = [box, chatbot, state, hud_html, *quest_btns]
    box.submit(respond, [box, chatbot, state], outputs)
    send.click(respond, [box, chatbot, state], outputs)
    for btn, (_, _, _, question) in zip(quest_btns, QUESTS):
        btn.click(quest_click(question), [chatbot, state], outputs)

    fresh = {"xp": 0, "found": [], "asked": 0}
    reset.click(lambda: ("", [], fresh, hud(fresh), *quest_labels(fresh)), None, outputs)


if __name__ == "__main__":
    # Render (and most hosts) give the port in $PORT and need 0.0.0.0
    demo.launch(server_name="0.0.0.0" if "PORT" in os.environ else None,
                server_port=int(os.environ.get("PORT", 7860)),
                css=CSS, theme=gr.themes.Soft(primary_hue="indigo", secondary_hue="pink"))
