import gradio as gr

from rag import DigitalTwin

twin = DigitalTwin()


def chat(message, history):
    answer, sources = "", []
    for answer, sources in twin.answer_stream(message, history):
        yield answer
    if sources:
        yield answer + "\n\n<sub>Sources: " + " · ".join(sources) + "</sub>"


demo = gr.ChatInterface(
    chat,
    title="Pallika 2.0",
    description="I'm Pallika Malhotra's digital twin. Ask me about my projects, experience, skills or education.",
    examples=[
        "Tell me about yourself",
        "Which college and branch are you in?",
        "When do you graduate?",
        "What did you do at Jio?",
        "Walk me through RetailAI",
        "What accuracy did PlantPulse get?",
        "What programming languages do you know?",
        "Which cloud platforms have you used?",
        "Were you part of any clubs?",
        "How was this chatbot built?",
        "How can I contact you?",
    ],
)

if __name__ == "__main__":
    import os
    # Render (and most hosts) give the port in $PORT and need 0.0.0.0
    demo.launch(server_name="0.0.0.0" if "PORT" in os.environ else None,
                server_port=int(os.environ.get("PORT", 7860)))
