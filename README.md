# CS457-FA26-Headbands

This is the final project for CSU CS 457 (FA26): Computer Networks and the Internet. 

This project is a two-player terminal based version of the game Headbands (a.k.a. Hedbanz). Emphasis is placed upon game design, functional client communication, network resilience, and state maintenance. 

For a video walkthrough of this game, download sprint_5_video_walkthrough.mp4 in /docs.

### Requirements

This game requires two clients and one server, as well as access to a command line.

### Game Instructions

One client is the Guesser, the other client is the Informer. There are five rounds and the rounds are 60 seconds. 

The Guesser is assigned a role that the Informer is aware of. The Guesser will receive a list of questions with associated question IDs (e.g. man_made, small, etc.): by typing "ask [question_id]" they send the question to the Informer. T

he Informer will respond with yes or no using "answer [yes/no]". When the Guesser is confident that they know the answer, they can type "guess [question_id]" to make a guess. If it is correct, the Guesser gets a point. If it is incorrect, no points are given. The roles switch at the end of a round. Whoever has the most points at the end of a game wins.

In the event of a tie, the server will be assigned a role (e.g. whale) and provide three clues as to what the role is (e.g. large, live_ocean, rarity). Both players guess at the same time. If sixty seconds passes, the server picks a new role. Whoever guesses the role is the winner of the tiebreaker. 

### Setup Instructions

For detailed help, use:

```shell
python [service].py -h
```

For the server, in the CLI:

```shell
python server.py -p [port-number]
```

For the client, in the CLI:

```shell
python client.py -i [server-name] -p [port-number] -t [token-file-name]
```

**Note that the token file must be unique for each client (e.g. player1.token and player2.token).** The token file for clients will be generated automatically; you do not have to use an existing file. 

Both clients can be quit by typing "quit" or using CTL+C, and the server can be shut down by using CTL+C.

### Repository Guide

Client code can be accessed under "client.py" and server code can be accessed under "server.py". All documentation is under the /docs folder.
