import pytest

from jarvis import discord, main
from jarvis.commands import strip_wake_word


@pytest.mark.parametrize(
    "title, place",
    [
        ("(3) Discord | #general | Zorchard", "You're in the general channel, in the server Zorchard."),
        ("\u2022 Discord | #general | Zorchard", "You're in the general channel, in the server Zorchard."),
        ("Discord | @radslime", "You're in a DM with radslime."),
        ("Discord | New Purple Penguin Unlocked", "You're in the group chat New Purple Penguin Unlocked."),
        ("#general | Zorchard - Discord", "You're in the general channel, in the server Zorchard."),
        ("Discord | Friends", "You're on Discord's Friends page, not in a chat."),
        ("Discord", "Discord is open, but it doesn't say which chat."),
        ("Discord tutorial - YouTube", None),
    ],
)
def test_reads_the_window_title(title, place):
    assert discord.describe(title) == place


@pytest.mark.parametrize(
    "text",
    [
        "Jarvis, what channel am I in?", "Jarvis, what Discord server am I in?", "Jarvis, which group chat is this?", "Jarvis, where am I in Discord?",
        "Jarvis, who am I talking to?", "Jarvis, what DM am I in right now?", "Jarvis, what server and channel am I in?", "Hey Jarvis, who am I DMing?",
    ],
)
def test_answers_where_you_are(monkeypatch, text):
    monkeypatch.setattr(discord, "window_titles", lambda: ["Kate", "Discord | @bo"])
    reply = main.respond(text, None)
    assert reply.text == "You're in a DM with bo." and reply.chat


@pytest.mark.parametrize("text", ["Jarvis, what is a server?", "Jarvis, open Discord", "Jarvis, who made Discord?", "Jarvis, where am I?"])
def test_other_questions_are_left_alone(text):
    assert not discord.is_where_question(strip_wake_word(text))
