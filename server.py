"""Server in the game 'Headbands'.

Server waits for two clients.

Server assigns roles and sends prompts.
"""

from dataclasses import dataclass, field
import json
import queue
import random
import secrets
import socket
import sys
import threading
import time

help_script = """Input format: 'python server.py -p <port num>'

-p <port num>: number of port server is hosted on (e.g. 8080)
"""

send_locks = {}

ROUND_TIME = 60  # seconds

ROLES = {
    "dog": {"type": "animal",
            "class": "mammal",
            "size": "medium",
            "fuzzy": True,
            "four_legs": True,
            "live_ocean": False},
    "whale": {"type": "animal",
              "class": "mammal",
              "size": "large",
              "fuzzy": False,
              "four_legs": False,
              "live_ocean": True},
    "lizard": {"type": "animal",
               "class": "reptile",
               "size": "small",
               "fuzzy": False,
               "four_legs": True,
               "live_ocean": True},
    "redwood": {"type": "plant",
                "class": "tree",
                "size": "large",
                "leaves": True,
                "cold_climate": False,
                "rarity": True},
    "cactus": {"type": "plant",
               "class": "succulent",
               "size": "small",
               "leaves": False,
               "cold_climate": False,
               "rarity": False},
    "beet": {"type": "plant",
             "class": "crop",
             "size": "medium",
             "leaves": False,
             "cold_climate": True,
             "rarity": False},
    "planet": {"type": "object",
               "class": "space",
               "size": "large",
               "made_wood": False,
               "can_sit": True,
               "man_made": False},
    "chair": {"type": "object",
              "class": "furniture",
              "size": "medium",
              "made_wood": True,
              "can_sit": True,
              "man_made": True},
    "computer": {"type": "object",
                 "class": "technology",
                 "size": "small",
                 "made_wood": False,
                 "can_sit": False,
                 "man_made": True},
}

QUESTIONS = {
    "animal": {
        "text": "Am I an animal?",
        "attribute": "type",
        "expected": "animal",
    },
    "plant": {
        "text": "Am I a plant?",
        "attribute": "type",
        "expected": "plant",
    },
    "object": {
        "text": "Am I an object?",
        "attribute": "type",
        "expected": "object",
    },
    "mammal": {
        "text": "Am I a mammal?",
        "attribute": "class",
        "expected": "mammal",
    },
    "reptile": {
        "text": "Am I a reptile?",
        "attribute": "class",
        "expected": "reptile",
    },
    "tree": {
        "text": "Am I a tree?",
        "attribute": "class",
        "expected": "tree",
    },
    "succulent": {
        "text": "Am I a succulent?",
        "attribute": "class",
        "expected": "succulent",
    },
    "crop": {
        "text": "Am I a crop?",
        "attribute": "class",
        "expected": "crop",
    },
    "space": {
        "text": "Am I in space?",
        "attribute": "class",
        "expected": "space",
    },
    "furniture": {
        "text": "Am I furniture?",
        "attribute": "class",
        "expected": "furniture",
    },
    "technology": {
        "text": "Am I technology?",
        "attribute": "class",
        "expected": "technology",
    },
    "small": {
        "text": "Am I small?",
        "attribute": "size",
        "expected": "small",
    },
    "medium": {
        "text": "Am I medium?",
        "attribute": "size",
        "expected": "medium",
    },
    "large": {
        "text": "Am I large?",
        "attribute": "size",
        "expected": "large",
    },
    "fuzzy": {
        "text": "Am I fuzzy?",
        "attribute": "fuzzy",
        "expected": True,
    },
    "leaves": {
        "text": "Do I have leaves?",
        "attribute": "leaves",
        "expected": True,
    },
    "made_wood": {
        "text": "Am I made of wood?",
        "attribute": "made_wood",
        "expected": True,
    },
    "four_legs": {
        "text": "Do I have four legs?",
        "attribute": "four_legs",
        "expected": True,
    },
    "cold_climate": {
        "text": "Do I live in a cold climate?",
        "attribute": "cold_climate",
        "expected": True,
    },
    "can_sit": {
        "text": "Can I be sat on?",
        "attribute": "can_sit",
        "expected": True,
    },
    "live_ocean": {
        "text": "Do I live in the ocean?",
        "attribute": "live_ocean",
        "expected": True,
    },
    "rarity": {
        "text": "Am I rare?",
        "attribute": "rarity",
        "expected": True,
    },
    "man_made": {
        "text": "Am I man-made?",
        "attribute": "man_made",
        "expected": True,
    },
}

TIE_BREAKER_CLUES = {
    ("type", "animal"): "I am an animal.",
    ("type", "plant"): "I am a plant.",
    ("type", "object"): "I am an object.",
    ("class", "mammal"): "I am a mammal.",
    ("class", "reptile"): "I am a reptile.",
    ("class", "tree"): "I am a tree.",
    ("class", "succulent"): "I am a succulent.",
    ("class", "crop"): "I am a crop.",
    ("class", "space"): "I am connected to space.",
    ("class", "furniture"): "I am furniture.",
    ("class", "technology"): "I am technology.",
    ("size", "small"): "I am small.",
    ("size", "medium"): "I am medium.",
    ("size", "large"): "I am large.",
    ("fuzzy", True): "I am fuzzy.",
    ("leaves", True): "I have leaves.",
    ("made_wood", True): "I am made of wood.",
    ("four_legs", True): "I have four legs.",
    ("cold_climate", True): "I live in a cold climate.",
    ("can_sit", True): "I can be sat on.",
    ("live_ocean", True): "I live in the ocean.",
    ("rarity", True): "I am rare.",
    ("man_made", True): "I am man-made.",
}

active_sessions = {}
active_sessions_lock = threading.Lock()


@dataclass(eq=False)
class ClientSession:
    """Class to represent a current client session."""

    token: str = field(default_factory=lambda: secrets.token_urlsafe(32))
    socket: object = None
    lock: object = field(default_factory=threading.Lock)
    inbox: object = field(default_factory=queue.Queue)
    online: bool = True
    disconnect_time: float = None
    changed: object = field(default_factory=threading.Condition)
    game_active: bool = False
    opponent: object = None


def receive_handshake(socket, max_bytes=8192):
    """Read and validate client's first NDJSON."""
    data = bytearray()

    while len(data) < max_bytes:
        chunk = socket.recv(1)
        if not chunk:
            raise ConnectionError("[ERROR] Client "
                                  "disconnected before handshake.")
        if chunk == b"\n":
            break
        data.extend(chunk)
    else:
        raise ValueError("[ERROR] Handshake too large.")

    try:
        message = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("[ERROR] Invalid JSON handshake.") from exc

    if not isinstance(message, dict) or message.get("type") != "handshake":
        raise ValueError("[ERROR] Expected a handshake.")

    token = message.get("token")
    if token is not None and not isinstance(token, str):
        raise ValueError("[ERROR] Handshake is not str or null.")

    return message


def reconnect_is_allowed(player):
    """Allow reconnect only while session window is open."""
    with player.changed:
        return (
            player.game_active
            and not player.online
            and player.disconnect_time is not None
            and time.monotonic() - player.disconnect_time < 60
        )


def attach_socket(player, new_socket):
    """Replace disconnected socket with new socket."""
    online = False
    opponent = None

    with player.changed:
        if player.online:
            raise ConnectionError("[ERROR] Player has existing connection.")

        player.socket = new_socket
        player.online = True
        online = True
        player.disconnect_time = None
        opponent = player.opponent
        player.changed.notify_all()

        if online:
            print(f"[RECONNECT] Player {player.token[:8]} reconnected.")

            if opponent is not None:
                try:
                    send_json(opponent,
                              {"type": "opponent_reconnected", })
                except (OSError, ConnectionError):
                    pass


def start_player_reader(player, socket):
    """Start current player thread."""
    threading.Thread(
        target=receive_json,
        args=(player, socket),
        daemon=True,
    ).start()


def start_game_for_sessions(players, server_socket):
    """Keep session state for existing players."""
    players[0].opponent = players[1]
    players[1].opponent = players[0]

    for player in players:
        with player.changed:
            player.game_active = True

    threading.Thread(
        target=handle_client,
        args=(players.copy(), server_socket, ),
        daemon=True,
    ).start()


def reject_client(client_socket, code, message):
    """Reject client for various errors."""
    try:
        client_socket.sendall(
            json.dumps({
                "type": "error",
                "code": code,
                "message": message,
            }).encode("utf-8") + b"\n"
        )
    except OSError:
        pass
    finally:
        try:
            client_socket.close()
        except OSError:
            pass


def send_json(player, data):
    """Send NDJSON data to client with locking for multithreads."""
    message = json.dumps(data).encode("utf-8") + b"\n"

    with player.lock:
        if not player.online or player.socket is None:
            raise ConnectionError("[ERROR] Player is offline")
        player.socket.sendall(message)


def receive_json(player, socket):
    """Parse NDJSON from client and monitor disconnections."""
    buffer = b""

    try:
        while True:
            data = socket.recv(4096)
            if not data:
                return

            buffer += data
            while b"\n" in buffer:
                line, buffer = buffer.split(b"\n", 1)
                if line.strip():
                    player.inbox.put(json.loads(line.decode("utf-8")))
    except (OSError, json.JSONDecodeError):
        pass
    finally:
        opponent = None
        disconnected = False

        with player.changed:
            if player.socket is socket:
                player.online = False
                player.disconnect_time = time.monotonic()
                opponent = player.opponent
                disconnected = True
                player.changed.notify_all()

        if disconnected:
            print(f"[DISCONNECT] Player {player.token[:8]} disconnected.")

            if opponent is not None:
                try:
                    send_json(opponent,
                              {"type": "opponent_disconnected",
                               "grace_period": 60, })
                except (OSError, ConnectionError):
                    pass


def wait_for_message(player, deadline, players):
    """Wait for message from client during round, track disconnections."""
    paused_at = None

    while True:
        offline = []

        for participant in players:
            with participant.changed:
                is_online = participant.online
                disconnected_at = participant.disconnect_time

            if not is_online:
                offline.append((participant, disconnected_at))

        for participant, disconnected_at in offline:
            since = (disconnected_at if disconnected_at
                     is not None else time.monotonic())
            if time.monotonic() - since >= 60:
                return "expired", participant

        if offline:
            if paused_at is None:
                paused_at = time.monotonic()

            time.sleep(0.1)
            continue

        if paused_at is not None:
            deadline += time.monotonic() - paused_at
            paused_at = None

        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return "timeout", None

        try:
            return "message", player.inbox.get(timeout=min(remaining, 0.2))
        except queue.Empty:
            pass


def play_tiebreaker(clients):
    """Play tiebreaker round where clients guess server role."""
    while True:
        # Choose random role and pick three random clues
        role = random.choice(list(ROLES.keys()))

        facts = [
            (attribute, value)
            for attribute, value in ROLES[role].items()
            if value is True or attribute in ("type", "class", "size")
        ]

        clues = [
            TIE_BREAKER_CLUES[fact]
            for fact in facts
            if fact in TIE_BREAKER_CLUES
        ]

        if len(clues) < 3:
            raise ValueError(f"[ERROR] Not enough clue text for role {role!r}")

        clues = random.sample(clues, 3)

        for player in clients:
            send_json(player,
                      {"type": "tiebreaker_start",
                       "seconds": 60,
                       "clues": clues, })

        deadline = time.monotonic() + 60
        offline_since = None

        while True:
            # Both players guess simultaneously; hold round if disconnect
            offline_players = [player for player
                               in clients if not player.online]

            if offline_players:
                if offline_since is None:
                    offline_since = time.monotonic()

                if time.monotonic() - offline_since >= 60:
                    disconnected = offline_players[0]
                    return (clients[1] if
                            disconnected == clients[0] else clients[0])

                time.sleep(0.05)
                continue

            if offline_since is not None:
                deadline += time.monotonic() - offline_since
                offline_since = None

            if time.monotonic() >= deadline:
                break

            for player in clients:
                try:
                    message = player.inbox.get_nowait()
                except queue.Empty:
                    continue

                if message.get("type") != "guess":
                    continue

                guess = str(message.get("guess", "")).strip()
                if guess.casefold() == role.casefold():
                    return player

            # Play next round after brief sleep if no correct guess
            time.sleep(0.05)


def play_round(guesser, informer, role, inboxes):
    """Play round.

    Assign roles to players, keep time, determine correctness.
    """
    # Assign player roles
    send_json(guesser, {"type": "player", "player": "Guesser"})
    send_json(informer, {"type": "player", "player": "Informer"})

    # Assign Guesser hidden role
    send_json(informer, {"type": "role", "role": role})

    send_json(guesser, {
        "type": "question_options",
        "options": [
            {"id": question_id, "text": question["text"]}
            for question_id, question in QUESTIONS.items()
        ],
    })

    deadline = time.monotonic() + ROUND_TIME

    while True:
        # Get Guesser's guess
        status, message = wait_for_message(guesser,
                                           deadline,
                                           (guesser, informer))

        if status == "expired":
            return "disconnected", message

        if status == "timeout":
            result = "timeout"
            break

        if message is None:
            result = "timeout"
            break

        if message.get("type") == "guess":
            guess = str(message.get("guess", "")).strip()
            if guess.casefold() == role.casefold():
                result = "correct"
                break

            send_json(guesser, {"type": "guess_result", "result": "incorrect"})
            continue

        # Show Informer Guesser's guess, get Informer's answer
        if message.get("type") != "ask":
            continue

        question_id = message.get("question")
        question = QUESTIONS.get(question_id)
        if question is None:
            send_json(guesser,
                      {"type": "error",
                       "message": "That question is not available.", })
            continue

        send_json(informer,
                  {"type": "question",
                   "question": question_id,
                   "text": question["text"], })

        status, reply = wait_for_message(informer,
                                         deadline,
                                         (guesser, informer))

        if status == "expired":
            return "disconnected", reply

        if status == "timeout":
            result = "timeout"
            break

        if reply is None:
            result = "timeout"
            break

        answer = str(reply.get("answer", "")).strip().lower()
        if reply.get("type") != "answer" or answer not in ("yes", "no"):
            send_json(informer,
                      {"type": "error",
                       "message": "Type 'answer yes/no'"})
            continue

        send_json(guesser,
                  {"type": "answer",
                   "question": question_id,
                   "answer": answer.title()})

    for client in (guesser, informer):
        send_json(client,
                  {"type": "round_over",
                   "role": role,
                   "result": result})

    return result, None


def handle_client(clients, server_socket):
    """Handle client connections.

    Track score, track disconnects,
    track active messages, select
    roles for 5 rounds.
    """
    roles = random.sample(list(ROLES.keys()), k=5)
    inboxes = {player: player.inbox for player in clients}
    scores = {clients[0]: 0, clients[1]: 0}

    for player in clients:
        threading.Thread(
            target=receive_json,
            args=(player, player.socket),
            daemon=True
        ).start()

    try:
        for round_number, role in enumerate(roles):
            guesser = clients[round_number % 2]
            informer = clients[1 - (round_number % 2)]
            result, disconnected_client = play_round(guesser,
                                                     informer,
                                                     role,
                                                     inboxes)

            # Handle win conditions and scoring
            if result == "disconnected":
                winner = (clients[1] if disconnected_client == clients[0]
                          else clients[0])

                try:
                    send_json(winner,
                              {"type": "game_over",
                               "result": "opponent_disconnected",
                               "message": "You win!", })
                except OSError:
                    pass

                return

            if result == "correct":
                scores[guesser] += 1

            for client in clients:
                send_json(client,
                          {"type": "score_update",
                           "score": scores[client]})

        # Determine winner or run tiebreaking round
        score1 = scores[clients[0]]
        score2 = scores[clients[1]]
        if score1 > score2:
            winner = clients[0]
        elif score2 > score1:
            winner = clients[1]
        else:
            winner = play_tiebreaker(clients)

        for client in clients:
            send_json(client,
                      {"type": "game_over",
                       "result": "win" if client == winner else "loss",
                       "score": scores[client],
                       "message": ("You win!"
                                   if client == winner
                                   else "You lose"), })
    except (OSError, ConnectionError):
        pass
    finally:
        for client in clients:
            with client.changed:
                client.game_active = False
                client_socket = client.socket
                client.changed.notify_all()

            if client_socket is not None:
                try:
                    client_socket.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
                try:
                    client_socket.close()
                except OSError:
                    pass

        print("[GAME OVER] The game is over! Sever shutting down...")
        print("Use CTL+C to exit the game terminal.")
        server_socket.close()
        return


def accept_client_connections(server_socket):
    """Set up client connects and threads."""
    lobby = []

    while True:
        try:
            client_socket, client_address = server_socket.accept()

            try:
                handshake = receive_handshake(client_socket)
                token = handshake.get("token")

                if token:
                    with active_sessions_lock:
                        player = active_sessions.get(token)

                    if player is None:
                        reject_client(
                            client_socket,
                            "invalid_token",
                            "[ERROR] Session not found; start a new session"
                        )
                        continue

                    if not reconnect_is_allowed(player):
                        reject_client(
                            client_socket,
                            "reconnect_denied",
                            "[ERROR] This session cannot be reconnected"
                        )
                        continue

                    try:
                        attach_socket(player, client_socket)
                    except ConnectionError:
                        reject_client(
                            client_socket,
                            "reconnect_denied",
                            ("[ERROR] This session already "
                             "has an active connection")
                        )
                        continue

                    send_json(player,
                              {"type": "welcome", "token": player.token})
                    start_player_reader(player, client_socket)
                    continue

                player = ClientSession(socket=client_socket)

                with active_sessions_lock:
                    active_sessions[player.token] = player

                send_json(player,
                          {"type": "welcome", "token": player.token})

                lobby.append(player)
                print(f"[LOBBY JOIN] Client connected from {client_address}")

                if len(lobby) == 2:
                    players = lobby
                    lobby = []
                    start_game_for_sessions(players, server_socket)

            except (OSError, ConnectionError,
                    ValueError, json.JSONDecodeError):
                try:
                    client_socket.close()
                except OSError:
                    pass

        except (OSError, KeyboardInterrupt):
            for player in lobby:
                try:
                    player.socket.close()
                except (AttributeError, OSError):
                    pass

            server_socket.close()
            return


def start_server():
    """Print instructions, bind server, call client conenctions."""
    if (sys.argv[1] == "-h"):
        print(help_script)
        sys.exit(0)

    if (sys.argv[1] == "-p"):
        host_port = int(sys.argv[2])
        if not (host_port > 1023 and host_port < 65536):
            print(f"[ERROR] Port not in range 1024-65535.")
            sys.exit(1)
    else:
        print("Unknown input. Please type 'python server.py -h' for help.")
        sys.exit(1)

    server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server_socket.bind(("0.0.0.0", host_port))
    server_socket.listen()
    print(f"[LOBBY WAIT] Server listening on 0.0.0.0:{host_port}")

    accept_client_connections(server_socket)


if __name__ == "__main__":
    start_server()
