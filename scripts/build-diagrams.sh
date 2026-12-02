#!/usr/bin/env bash
# Render every diagram source in docs/diagrams/ into docs/assets/.
# Needs: java + plantuml.jar (set PLANTUML_JAR), graphviz (dot), python3 + matplotlib.
set -euo pipefail
cd "$(dirname "$0")/.."
JAR="${PLANTUML_JAR:-$HOME/.local/bin/plantuml.jar}"
mkdir -p docs/assets
java -jar "$JAR" -tpng -o ../assets docs/diagrams/*.puml
python3 docs/diagrams/story_map.py docs/assets/01-story-map.png
ls docs/assets
