# Numrush Arena

This build includes a self-contained client and a Python WebSocket server. Run one instance of the server to serve the page and match players. Static hosting alone supports only the local games and asynchronous codes.

## Local play

Open index.html in a browser. World Sprint uses UTC dates. Practice and Pattern Lab each run for ten questions. Computer races use simulated scores with three speeds. Pass & play gives two players the same 30-second sequence on one device. Friend challenges share a seed and score and are honour-based.

## Live play

Use Python 3.11 or later. In this directory run

    python -m venv .venv
    .venv/bin/python -m pip install -r requirements.txt
    .venv/bin/python server.py

On Windows use the following in PowerShell

    py -m venv .venv
    .\.venv\Scripts\python.exe -m pip install -r requirements.txt
    .\.venv\Scripts\python.exe server.py

Open http://127.0.0.1:8765 in two different browser profiles. Choose Live match in each or create a private room in one and join by code in the other. Both players tap Ready. The server starts a 30-second match after a three-second countdown. Both players receive the same sequence in independent order of progress. Only answers received by the server before time expires can score. A disconnect ends an unfinished round. Five minutes without sending data may close the connection.

## Hosting and privacy

HOST defaults to 127.0.0.1 and PORT to 8765. For remote hosting use a single Python process with HOST set to 0.0.0.0 behind an HTTPS reverse proxy that preserves Host and forwards WebSocket upgrades on /ws. This version does not work across multiple workers. GitHub can hold the repository. GitHub Pages by itself cannot run server.py.

The server keeps active rooms in memory. It relays messages to the other player and sends an echo to the sender. It does not write messages to disk. Host infrastructure may log requests. Chat is not end-to-end encrypted. Do not share personal information. Messages are limited to 140 characters, five per six seconds, with local mute. Public matchmaking pairs the first two people waiting. No simulated opponent joins the live queue.

## Endless climb
Eight correct answers out of ten unlock the next level. Addition, subtraction, multiplication, division and combined expressions enter in order. Operand ranges grow on each level. There is no designed final level. Offline progress stays separate.

## Rankings
Use a persistent volume for NUMRUSH_DB (default scores.db). The server records levels, public match wins and best public score against a hashed browser identifier. Clear site data and you lose access to that alias. Only completed public games with two distinct active profiles count. The server checks answers, but this is casual play without bot protection, accounts, chat reporting or moderation. Add safeguards before broad public chat rollout.

## Friend links and review rounds

On Vercel and GitHub Pages the home menu shows pass-and-play and asynchronous challenges. Finish a friend round and copy the challenge link. The recipient gets a start screen with the target score. The seed and score travel in the URL fragment and are for friendly, unranked play. On the Python server, use Copy room link to prefill a private lobby code while the host stays connected.

After solo, climb or CPU rounds, retry just the missed questions. Reviews are untimed, intentionally repeat the original questions and never add stats or unlock levels. Daily and friend seeds stay deterministic. Offline climb history is device-specific.
