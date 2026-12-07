"""Client in the game 'Headbands'.

Clients take turns guessing what they are,
in a certain time limit.

Client with most correct guesses wins.
"""

import json
import socket
import sys
import threading
import time

help_script = """Input format: 'python client.py -i <host name>
-p <port num> -t <token path>'

-i <host name>: name of host for server (e.g. server.smith.edu)

-p <port num>: number of port server is hosted on (e.g. 8080)

-t <token path>: where token is stored for reconnection (e.g. player1.token)
"""

instructions = """Instructions:
1. The game consists of 5 rounds.
2. In each round, one player is the Guesser and the other is the Informer.
3. The Guesser will be assigned a role (e.g. 'dog')
and must guess what it is by asking the Informer yes or no questions.
4. The Informer will know the role
and must answer the Guesser's questions truthfully.
5. The round ends when the Guesser guesses the role correctly or time runs out.
6. The player with the most correct guesses wins.
7. In the event of a tie, the game will ask both players to
try to guess what role the server has assigned itself.

Commands:
- 'ask <question-id>' to make a guess.
- 'guess <role>' to guess your role.
- 'answer <yes/no>' to answer a guess.
- 'quit' to exit the game.
"""

TOKEN_FILE = ""
socket_lock = threading.Lock()
current_socket = None
session_token = None
game_finished = threading.Event()


class FreshSessionRequiredError(Exception):
    """Indicate new session is needed."""

    pass


def load_token():
    """Load session token from file."""
    try:
        with open(TOKEN_FILE, "r", encoding="utf-8") as f:
            return f.read().strip() or None
    except FileNotFoundError:
        return None


def save_token(token):
    """Save session token to file."""
    with open(TOKEN_FILE, "w", encoding="utf-8") as f:
        f.write(token)


def connection_handshake(server_ip, server_port):
    """Connect and perform welcome handshake."""
    global current_socket, session_token

    client_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)

    try:
        client_socket.connect((server_ip, server_port))
        send_json(client_socket,
                  {"type": "handshake", "token": session_token})

        buffer = b""
        while b"\n" not in buffer:
            data = client_socket.recv(4096)
            if not data:
                raise ConnectionError("[ERROR] Server "
                                      "disconnected during handshake")
            buffer += data

        line, remainder = buffer.split(b"\n", 1)
        response = json.loads(line.decode("utf-8"))

        if response.get("type") == "error":
            if response.get("code") == "invalid_token":
                session_token = None
                try:
                    with open(TOKEN_FILE, "w", encoding="utf-8") as f:
                        f.write("")
                except OSError:
                    pass
                raise FreshSessionRequiredError(response.get("message", ""))
            raise ConnectionError(response.get("message",
                                               "Handshake rejected"))

        if response.get("type") != "welcome" or not response.get("token"):
            raise ValueError("[ERROR] Invalid welcome message from server")

        session_token = response["token"]
        save_token(session_token)

        with socket_lock:
            current_socket = client_socket

        return client_socket, remainder

    except Exception:
        client_socket.close()
        raise


def use_current_socket(data):
    """Make sure current socket is being used."""
    with socket_lock:
        socket = current_socket
        if socket is None:
            raise ConnectionError("[ERROR] No active socket connection")
        send_json(socket, data)


def send_json(client_socket, data):
    """Send NDJSON message to server."""
    message = json.dumps(data).encode("utf-8") + b"\n"
    client_socket.sendall(message)


def receive_json(server_ip, server_port):
    """Parse NDJSON message from server and inform client appropriately."""
    global current_socket

    retry_started = None

    while not game_finished.is_set():
        try:
            sock, buffer = connection_handshake(server_ip, server_port)
            retry_started = None
            print("[CONNECTED] Session joined")

            while not game_finished.is_set():
                while b"\n" in buffer:
                    line, buffer = buffer.split(b"\n", 1)
                    if line.strip():
                        process_message(json.loads(line.decode("utf-8")))

                        if game_finished.is_set():
                            break

                if game_finished.is_set():
                    break

                data = sock.recv(4096)
                if not data:
                    raise ConnectionError("[ERROR] Server disconnected")
                buffer += data

        except FreshSessionRequiredError:
            continue
        except (OSError, ConnectionError, ValueError, json.JSONDecodeError):
            if game_finished.is_set():
                break

            with socket_lock:
                old_socket = current_socket
                current_socket = None

            if old_socket is not None:
                try:
                    old_socket.close()
                except OSError:
                    pass

            if retry_started is None:
                retry_started = time.monotonic()

            if time.monotonic() - retry_started >= 60:
                print("[ERROR] Reconnect window expired. "
                      "Type 'quit' and start the client again.")
                return

            print("[DISCONNECTED] Retrying; "
                  "reconnection window is 60 seconds...")
            time.sleep(1)

    with socket_lock:
        old_socket = current_socket
        current_socket = None

    if old_socket is not None:
        try:
            old_socket.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        old_socket.close()


def process_message(message):
    """Process a message from the server."""
    # Determine correct response to parsed message
    type = message.get("type")

    if type == "player":
        print(f"\n[ASSIGNMENT] You are the {message['player']}")
    elif type == "role":
        print(f"[ROLE] The Guesser is a {message['role']}")
    elif type == "question_options":
        print("\n[QUESTIONS] Choose a question to ask:")
        for option in message["options"]:
            print(f" {option['id']}: {option['text']}")
        print("Type: 'ask <question-id>'")
    elif type == "question":
        print(f"\n[ASK] The Guesser asks: {message['text']}")
        print("Reply with: 'answer yes' or 'answer no'")
    elif type == "answer":
        print(f"[INFORM] The Informer replied: {message['answer']}")
    elif type == "guess_result":
        print(f"[GUESS] {message['result']}")
    elif type == "score_update":
        print(f"[SCORE UPDATE] Your current score "
              f"is: {message['score']}")
    elif type == "round_over":
        print(f"[ROUND OVER] The round is over. "
              f"The Guesser was a {message['role']} "
              f"and the result was {message['result']}.")
    elif type == "tiebreaker_start":
        print("\n[DRAW] Guess the server's role.")
        print("Clues:")
        for clue in message["clues"]:
            print(f" - {clue}")
        print("You have 60 seconds; "
              "if neither player guesses correctly, "
              "the server picks another role.")
    elif type == "game_over":
        print(f"[GAME OVER] {message['message']}.")
        print(f"[FINAL SCORE] Your score: {message['score']}")
        print("Type 'quit' or use CTL+C to exit the game terminal.")
        game_finished.set()
    elif type == "opponent_disconnected":
        seconds = message.get("grace_seconds", 60)
        print(f"\n[DISCONNECTED] The other client disconnected. "
              f"Waiting up to {seconds} seconds for reconnection")
    elif type == "opponent_reconnected":
        print("\n[RECONNECTED] The other client reconnected; game resumed.")
    elif type == "error":
        print(f"[ERROR] {message['message']}")


def set_up_clients(server_ip, server_port):
    """Establish client threads and basic behavior."""
    global session_token
    session_token = load_token()
    print("[LOBBY JOIN] Successfully joined the lobby")

    threading.Thread(
        target=receive_json,
        args=(server_ip, server_port),
        daemon=True
    ).start()

    print(instructions)

    while True:
        # Try to get user input from clients
        try:
            user_input = input("> ").strip()
        except (EOFError, KeyboardInterrupt) as exc:
            if exc == EOFError:
                print("\n[ERROR] EOFError, exiting...")
                break

            print("[DISCONNECT] Disconnected! "
                "Rejoin within 60 seconds to continue the game.")
            break

        if user_input.lower() == "quit":
            print("[DISCONNECT] Exiting the game...")
            break

        # Parse user input; valid types are guess, ask, and answer
        command, _, value = user_input.partition(" ")
        command = command.lower()
        value = value.strip()

        try:
            if command == "ask" and value:
                use_current_socket({"type": "ask", "question": value, })
            elif command == "guess" and value:
                use_current_socket({"type": "guess", "guess": value, })
            elif command == "answer" and value.lower() in ("yes", "no"):
                use_current_socket({"type": "answer",
                                    "answer": value.lower(), })
            else:
                print("[ERROR] Invalid command. "
                    "Please use 'ask <question-id> or "
                    "'guess <role>' if you are Guesser, "
                    "'answer <yes/no>' if you are Informer, "
                    "or 'quit' to exit the game.")
        except (OSError, ConnectionError):
            print("[DISCONNECTED] Attempting to reconnect; "
                "retrying for 60 seconds...")
            time.sleep(1)


def connect_to_server():
    """Print instructions, connect to server."""
    global TOKEN_FILE

    if len(sys.argv) == 2 and sys.argv[1] == "-h":
        print(help_script)
        sys.exit(0)

    if len(sys.argv) != 7:
        print(help_script)
        sys.exit(1)

    if sys.argv[1] != "-i" or sys.argv[3] != "-p" or sys.argv[5] != "-t":
        print(help_script)
        sys.exit(1)

    TOKEN_FILE = sys.argv[6]

    try:
        server_ip = socket.gethostbyname(sys.argv[2])
    except socket.gaierror:
        print(f"[ERROR] Unable to resolve DNS hostname '{sys.argv[2]}'.")
        print("Please check your CISCO router "
              "DNS configuration or spelling")
        sys.exit(1)

    try:
        server_port = int(sys.argv[4])
    except ValueError:
        print("[ERROR] Port must be a number.")
        sys.exit(1)

    if not 1024 <= server_port <= 65535:
        print("[ERROR] Port not in range 1024-65535.")
        sys.exit(1)

    set_up_clients(server_ip, server_port)


if __name__ == "__main__":
    connect_to_server()
