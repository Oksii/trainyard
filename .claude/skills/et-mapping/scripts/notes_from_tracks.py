"""Take the chat notes out of a UDT_tracks file, in the form tools/demo_views.py reads.

    python3 notes_from_tracks.py <demo>.tracks.json chat.json

For a.dm_84 recording UDT_tracks writes the chat beside the player's samples, so UDT_json is
not needed. Colour codes and the speaker's name are cut off.
"""
import json
import re
import sys


def main():
    source, target = sys.argv[1:3]
    with open(source) as f:
        client = json.load(f)["client_v1"]
    notes = [{"serverTime": time, "cleanMessage": re.sub(r"\^.", "", text).split(": ", 1)[-1]}
             for time, text, *_ in client["chat"]]
    with open(target, "w") as f:
        json.dump({"chat": notes}, f)
    print(f"{len(notes)} notes, {len(client['samples'])} samples")


if __name__ == "__main__":
    main()
