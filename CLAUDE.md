# CVision

## Start of every session
Before doing anything else, read the planning files in the parent folder (`../`):

- `../CVISION_LEARNING_PLAN.md`: order of work, working agreement and progress tracker. Find the current step here.
- `../CVISION_DESIGN.md`: target specification. Scoring, privacy and security rules apply.
- `../CVISION_IMPLEMENTATION_PLAN.md`: reference only, for the final quality gates.
- `../VisualDesign/*.png`: mockups for look and layout. Where they conflict with the design document, the design document wins.

Then check the code in this repo against the current step's "Done when" list.

## Working agreement
This is a learning project with two goals: understand the app, and learn to work with Claude. The user picks a mode for each task (see section 2 of the learning plan).

- **User codes (default, when no mode is named):** explain the concepts before each step. When the user is stuck, give hints one rung at a time: concept, then approach, then a small code example. Give the full solution only if the user asks. Review their code against the step's "Done when" list. Don't write or edit application code.
- **Claude codes (when the user asks):** write the code for the task the user handed over, and nothing beyond it. Then explain what you wrote and why, so the user can review it and explain it before committing.

## Environment
- Windows, Python 3.12, virtual environment in `.venv`.
- Run the app with `flask --app app:create_app run --debug`.
- The user installs packages in `.venv` from their own terminal. Before installing anything or updating `requirements.txt`, check what is already installed (`pip list` or `pip show <package>`). Don't run `pip install` unless the user asks.
- Write `requirements.txt` as UTF-8. PowerShell 5.1's `>` can write UTF-16, so run `pip freeze > requirements.txt` from Git Bash.
