# Inazuma Skill Recolor Forge

## Status: Unfinished Project – Maintainer Wanted

This is an incomplete modding tool for *Inazuma Eleven Victory Road*.

The project is no longer actively developed and is being shared in its current state for someone else to **take over and complete**.

---

# Purpose

The goal of this tool is to create a **non-destructive skill variant (recolor) system**.

Instead of modifying or replacing existing skills, the tool is designed to:

- Use existing skills as a base
- Generate new variants (recolors)
- Preserve all original game data

---

# Intended Features

The completed tool should allow users to:

- Browse all extracted special moves (~5000+)
- Select a base skill
- Create a recolor variant with:
  - Custom name
  - Selected in-game attribute
- Generate a new Skill ID
- Copy the Skill ID for use in Cheat Engine / in-game testing

---

# Current Functionality

## Working
- File scanning (unpacked game files)
- Skill extraction (~5153 resolved skills)
- JSON data generation
- Basic Flask web interface
- Skill listing and basic categorization

## Not working / incomplete
- SQLite database integration (crashes)
- Recolor system (not implemented)
- Skill ID generation/export
- Full UI functionality

---

# Known Issue

The application fails during scan → database stage with:


name 'conn' is not defined


This suggests a broken or incomplete database connection implementation.

---

# Tech Stack

- Python 3
- Flask
- SQLite
- JavaScript frontend
- Custom binary parsing

---

# What Needs To Be Done

This project needs:

- Database layer refactor (SQLite)
- Backend cleanup (Flask structure)
- Stable scan → storage pipeline
- Implementation of recolor/variant system
- Skill ID generation logic
- UI improvements

---

# Included

- Full source code
- Scan logs
- Extracted data (~5000 skills)
- Prototype web interface


---

# Note on Development

Parts of this project were generated or assisted using AI tools.

Because of this:
- Some code may be inconsistent or partially implemented
- Certain systems (especially database handling) may require proper refactoring

The project should be considered a **prototype foundation**, not a finished architecture.

---

# Maintainer / Takeover

I will not continue development.

If you are interested in finishing this tool, feel free to:
- Refactor or restructure as needed
- Reuse any parts of the code
- Take full ownership of the project direction

---

# License

Free for modding and educational use.
