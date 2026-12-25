"""Turn a local ET reviewer's UDT_json chat and UDT_tracks samples into ingame cameras."""
import argparse
import csv
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('chat', type=Path, help='UDT_json output')
    parser.add_argument('tracks', type=Path, help='UDT_tracks client_v1 output')
    parser.add_argument('out', type=Path, help='Directory for notes.tsv and views.json')
    parser.add_argument('--eye', type=float, default=40, help='Eye height above player origin')
    args = parser.parse_args()
    messages = json.loads(args.chat.read_text())['chat']
    samples = json.loads(args.tracks.read_text())['client_v1']['samples']
    # One uninterrupted local recording. Reject repeated server times
    # across map restarts instead of silently assigning the wrong camera.
    by_time = {}
    for sample in samples:
        time = sample[0]
        if time in by_time:
            raise SystemExit(f'Duplicate sample at {time} ms. Split the recording at map restarts.')
        by_time[time] = sample
    notes, views = [], []
    for i, message in enumerate(messages, 1):
        time = message['serverTime']
        if time not in by_time:
            raise SystemExit(f'No exact client sample at {time} ms for note {i}')
        sample = by_time[time]
        x, y, z = sample[1:4]
        pitch, yaw = sample[7:9]
        notes.append([i, time, x, y, z, pitch, yaw, message['cleanMessage']])
        views.append(dict(name=f'd{i:02}', x=round(x), y=round(y), z=round(z+args.eye),
                          yaw=round(yaw, 2), pitch=round(pitch, 2)))
    args.out.mkdir(parents=True, exist_ok=True)
    with (args.out/'notes.tsv').open('w', newline='') as f:
        writer = csv.writer(f, delimiter='\t', lineterminator='\n')
        writer.writerow(['note', 'time_ms', 'x', 'y', 'z', 'pitch', 'yaw', 'message'])
        writer.writerows(notes)
    (args.out/'views.json').write_text(json.dumps({'views': views}, indent=2)+'\n')
    print(f'{len(views)} notes matched to exact client samples in {args.out}')


if __name__ == '__main__':
    main()
