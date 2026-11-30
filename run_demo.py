import argparse
import json
from dataclasses import asdict

from secure_agent.agent import run_agent


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the local-only secure support agent demo.")
    parser.add_argument("--question", help="Run one question, then exit.")
    args = parser.parse_args()

    if args.question:
        print_result(args.question)
        return

    print("Local-only secure support agent demo. Type 'exit' to quit.")
    while True:
        try:
            question = input("Question> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return
        if question.lower() in {"exit", "quit"}:
            return
        if question:
            print_result(question)


def print_result(question: str) -> None:
    result = run_agent(question)
    print(f"\nAgent: {result.answer}")
    print("Audit events:")
    for event in result.audit_events:
        print(json.dumps(asdict(event), sort_keys=True))
    print()


if __name__ == "__main__":
    main()
