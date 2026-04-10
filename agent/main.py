import argparse
import json
from pathlib import Path

from dotenv import load_dotenv

from agent.graph import run_agent


def read_text_from_file(path: str) -> str:
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"File not found: {path}")
    return p.read_text(encoding="utf-8")


def main():
    load_dotenv()  # loads .env if present

    parser = argparse.ArgumentParser(description="LangGraph Deployment Agent (MVP)")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--file", help="Path to request text file (email-like format)")
    group.add_argument("--text", help="Request text passed inline (quote it)")
    args = parser.parse_args()

    raw_text = read_text_from_file(args.file) if args.file else args.text

    result = run_agent(raw_text)

    # Print UX-friendly output
    print("\n=== Deployment Agent Result ===")
    if result.ok:
        print("Status: OK (workflow dispatched)")
    else:
        print("Status: NOT OK")

    if result.plan:
        print("\n--- Plan ---")
        print(json.dumps(result.plan.model_dump(), indent=2))

    if result.clarification_needed:
        print("\n--- Clarification needed ---")
        print(result.clarification_question)

    if result.dispatch_status_code is not None:
        print(f"\nDispatch HTTP status: {result.dispatch_status_code}")
    if result.dispatch_error:
        print("\nDispatch error:")
        print(result.dispatch_error)

    # Helpful next step
    if result.ok and result.plan and result.plan.requires_approval:
        print("\nNext step: This targets PROD and may require manual approval.")
        print("Go to GitHub repo → Actions → open the workflow run and approve the Environment gate (prod).")


if __name__ == "__main__":
    main()