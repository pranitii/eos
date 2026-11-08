"""Command-line entry point.

    python -m astro_copilot.main "What can I see tonight from Flagstaff with binoculars?"
    python -m astro_copilot.main --graph     # print the graph as a Mermaid diagram
"""
import sys

from dotenv import load_dotenv
from langgraph.types import Command

load_dotenv()  # reads your API key and MODEL from .env

from .graph import build_graph  # noqa: E402


def main() -> None:
    app = build_graph()

    if "--graph" in sys.argv:
        print(app.get_graph().draw_mermaid())  # paste into mermaid.live to see it
        return

    query = " ".join(sys.argv[1:]) or "What can I see tonight from Flagstaff with binoculars?"
    print(f"Question: {query}\n")

    # A thread_id names this conversation, so the checkpointer knows which
    # saved notebook to continue when we resume after a question.
    config = {"configurable": {"thread_id": "cli"}}
    plan = None
    graph_input = {"query": query}

    streamed = False  # True once the plan has been printed piece by piece

    while True:
        question = None
        # "updates" yields {node_name: fields_it_changed} after each step, so you can
        # watch the graph run. "custom" yields pieces of the plan while the AI writes it.
        for mode, step in app.stream(graph_input, config, stream_mode=["updates", "custom"]):
            if mode == "custom":
                if not streamed:
                    print()  # blank line before the plan starts
                    streamed = True
                print(step["plan_chunk"], end="", flush=True)
                continue
            for node, update in step.items():
                if node == "__interrupt__":     # the graph paused to ask something
                    question = update[0].value
                    continue
                extra = ""
                if node == "check_weather":
                    haze = update.get("haze") or {}
                    extra = (f"  (cloud cover: {update.get('cloud_cover')}%, "
                             f"haze: {haze.get('rating', 'unknown')})")
                if node == "write_plan":
                    print()  # end the line the streamed plan was printed on
                print(f"  -> {node}{extra}")
                if update and "plan" in update:
                    plan = update["plan"]

        if question is None:
            break  # the graph finished
        # Ask the user, then resume the paused graph with their answer
        graph_input = Command(resume=ask_choice(question["question"], question["options"]))

    if not streamed:  # e.g. an error or "all cloudy" message, which isn't streamed
        print("\n" + (plan or "No plan produced."))


def ask_choice(question: str, options: list[str]) -> int:
    """Show a numbered list and return the index of the user's pick."""
    print(f"\n{question}")
    for number, option in enumerate(options, start=1):
        print(f"  {number}. {option}")
    while True:
        answer = input(f"Type a number 1-{len(options)} (Enter = 1): ").strip()
        if answer == "":
            return 0
        if answer.isdigit() and 1 <= int(answer) <= len(options):
            return int(answer) - 1
        print("That's not one of the options, try again.")


if __name__ == "__main__":
    main()
