# Houdini Studio Publisher: Data-Driven Microservice Pipeline

A comprehensive, senior-level publishing tool for SideFX Houdini built with Python and PySide2. This tool replaces the standard "Save As" workflow with a rigid, automated pipeline that enforces studio naming conventions, runs pre-flight QA checks, logs data to a local SQLite database, and pings production via REST API webhooks.

## 🚀 Core Features

* **JSON Configuration Driven:** Reads studio rules (FPS, valid departments, naming conventions) from a central `studio_config.json` file, allowing Pipeline Managers to update rules globally without altering Python code.
* **Automated QA & Sanity Checks:** Interrogates the Houdini scene prior to publishing. Validates FPS and scans the node graph for illegal local file dependencies (blocking un-networked textures from reaching the render farm).
* **Database Tracking (SQLite):** Injects publish metadata (Artist, Project, Version, Timestamp, Filepath) into a local SQLite database. Includes a built-in PySide2 Production Tracker tab to query and view this data live inside Houdini.
* **Microservices (REST API):** Utilizes Python's `urllib` to package and send a JSON payload to a Discord Webhook, instantly notifying Production Coordinators of successful publishes.
* **Native Flipbook Generation:** Hooks into Houdini's native `SceneViewer` flipbook API to silently generate and save an OpenGL viewport thumbnail next to the published `.hip` file.
* **Dynamic Environment Injection:** Automatically updates Houdini's `$JOB` environment variable post-publish to lock the artist's session into the correct pipeline directory.

## 🛠️ Tech Stack
* **Language:** Python 3
* **UI Framework:** PySide2 (Qt)
* **APIs:** Houdini Object Model (`hou`), Discord REST API
* **Database:** SQLite3

## 🎥 Demonstration
*(Upload your demo.mp4 or a GIF here!)*

## ⚙️ Installation
1. Clone this repository to your local machine.
2. Place `advanced_publisher.py` in your Houdini `scripts/python` directory.
3. Create a new Shelf Tool in Houdini and add the following Python launch code:
```python
import advanced_publisher
from importlib import reload
reload(advanced_publisher)
advanced_publisher.launch()
